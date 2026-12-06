"""Weapon Collector: native inventory inspection and per-model unlocks."""
from argparse import Namespace
import atexit
import os
from pathlib import Path
import sys
from copy import copy
from datetime import datetime
from functools import partial, wraps
import mods_base
from mods_base import ButtonOption, build_mod, command, get_pc, hook, keybind
from mods_base.settings import SETTINGS_DIR
from ui_utils import OptionBox, OptionBoxButton, show_hud_message
import unrealsdk
from unrealsdk import logging
from unrealsdk.hooks import Block, Type, prevent_hooking_direct_calls
from unrealsdk.unreal import WeakPointer
from .catalog import Catalog
from . import runtime as _runtime
from . import lan_workshop as _lan
from . import public_preview as _public
from . import equipped_workshop as _equipped
from .loot_alerts import LootAlerts
from .loot_wishlist import Wishlist, WishlistChanged
from .comparison import show_native_comparison
from .visual_ui import Editor
from .rules import ACCESSORY_SLOTS, SLOTS, workshop_part_state
from .i18n import language, set_language, tr, ue_language
from .safety_text import safety_tr
from .diagnostic_text import diagnostic_tr
from .crash_diagnostics import Journal, version_number, windows_game_version
from .part_names import label
from .runtime import (active_parts, in_backpack, inspect_weapon, install, inventory, new_parts,
                      options_for, plan_trash, preview, salvage, salvage_trash, selected, slots_for)

_native_language = ue_language(unrealsdk,get_pc)
set_language(_native_language)


def safety_toggle(identifier, default, prefix):
    # Older SDK adapters without BoolOption still support the collection buttons.
    option = getattr(mods_base, 'BoolOption', None)
    if option is None:
        return None
    return option(identifier, default, safety_tr('on'), safety_tr('off'),
                  display_name=safety_tr(prefix + '.button'), description=safety_tr(prefix + '.tip'))


safe_f8_option = safety_toggle('Safe F8 Salvage', False, 'safe')
auto_backup_option = safety_toggle('Automatic Catalog Backups', True, 'auto')
loot_sound_option = (getattr(mods_base,'BoolOption',lambda *a,**k:None))(
    'Wanted Loot Sound',True,safety_tr('on'),safety_tr('off'),
    display_name=tr('wish.sound'),description=tr('wish.sound_tip'))


_diagnostic_root=Path(SETTINGS_DIR).resolve().parent.parent
DIAGNOSTICS=Journal(SETTINGS_DIR/'weapon_collector_diagnostics',crash_dirs=(
    _diagnostic_root/'Binaries'/'Win32',_diagnostic_root/'WillowGame'/'Logs'))
atexit.register(DIAGNOSTICS.close)


def diagnostics_changed(option, enabled):
    if not enabled:
        return DIAGNOSTICS.configure(False)
    sdk=version_number(getattr(unrealsdk,'__version__',None)) or version_number(getattr(mods_base,'__version__',None))
    DIAGNOSTICS.configure(enabled,{'mod':str(getattr(globals().get('_mod'),'version','0.8.9')),
                                   'game':'BL2','sdk':sdk,'python':'.'.join(map(str,sys.version_info[:3])),
                                   'game_build':windows_game_version(_diagnostic_root/'Binaries'/'Win32'/'Borderlands2.exe')})


diagnostic_option=(getattr(mods_base,'BoolOption',lambda *a,**k:None))(
    'Local Crash Diagnostics',False,safety_tr('on'),safety_tr('off'),
    display_name=diagnostic_tr('option'),description=diagnostic_tr('tip'),on_change_anytime=diagnostics_changed)


def diagnostic_mode(pc):
    if DIAGNOSTICS.state is None:return
    try:
        w=pc.WorldInfo if pc else None
        mode=int(w.NetMode) if w else -1
        role='guest' if mode==3 else 'host' if mode==2 and (pc.IsInPublicOnlineGame() or (w.GRI and len(w.GRI.PRIArray)>1)) else 'solo' if mode in (0,2) else 'unknown'
    except (AttributeError,RuntimeError,ValueError,TypeError,ReferenceError):
        role='unknown'
    DIAGNOSTICS.environment(role)


def audit(event):
    def decorate(fn):
        @wraps(fn)
        def audited(*args,**kwargs):
            if DIAGNOSTICS.state is None:return fn(*args,**kwargs)
            with DIAGNOSTICS.operation(event):return fn(*args,**kwargs)
        return audited
    return decorate


def on_enable():
    refresh_language()
    if diagnostic_option is not None:
        diagnostics_changed(diagnostic_option,diagnostic_option.value)


def refresh_language():
    global _native_language
    if code:=ue_language(unrealsdk,get_pc):
        if code!=_native_language:
            _native_language=code
            set_language(code)
            workshop_key.display_name=workshop_key.description_title=tr('mod.bind')
            reset_option.display_name=reset_option.description_title=tr('reset.button')
            reset_option.description=tr('reset.tip')
            wishlist_reset_option.display_name=wishlist_reset_option.description_title=tr('wish.reset.button')
            wishlist_reset_option.description=tr('wish.reset.tip')
            for option, prefix in ((safe_f8_option, 'safe'), (auto_backup_option, 'auto'),
                                   (restore_option, 'restore')):
                if option is not None:
                    option.display_name = option.description_title = safety_tr(prefix + '.button')
                    option.description = safety_tr(prefix + '.tip')
                    if prefix != 'restore':
                        option.true_text, option.false_text = safety_tr('on'), safety_tr('off')
            if _mod is not None:
                _mod.description=tr('mod.description')
            if loot_sound_option is not None:
                loot_sound_option.display_name=loot_sound_option.description_title=tr('wish.sound')
                loot_sound_option.description=tr('wish.sound_tip')
                loot_sound_option.true_text,loot_sound_option.false_text=safety_tr('on'),safety_tr('off')
            if diagnostic_option is not None:
                diagnostic_option.display_name=diagnostic_option.description_title=diagnostic_tr('option')
                diagnostic_option.description=diagnostic_tr('tip')
                diagnostic_option.true_text,diagnostic_option.false_text=safety_tr('on'),safety_tr('off')
            diagnostic_report_option.display_name=diagnostic_report_option.description_title=diagnostic_tr('report')
            diagnostic_report_option.description=diagnostic_tr('report_tip')
    return language()

CATALOG = Catalog(SETTINGS_DIR / "weapon_collector_catalog.json")
LAN_SETTINGS = SETTINGS_DIR / "weapon_collector_lan.json"
WISHLIST = Wishlist(SETTINGS_DIR / "weapon_collector_wishlist.json")
LOOT_ALERTS = LootAlerts(unrealsdk, WeakPointer, _runtime, CATALOG, WISHLIST, show_hud_message)
LOOT_ALERTS.audio.cue_path = SETTINGS_DIR / "weapon_collector_wanted_chime.wav"
LOOT_ALERTS.sound_enabled=lambda:loot_sound_option is None or loot_sound_option.value
_box = None
_inspect = None
_preview = None
_editor = None
_retired = []


def notify(message):
    return choose(tr("title"),message,[(tr("back"),"",open_main)])


def guarded(action):
    try:
        return action()
    except Exception as e:
        logging.warning(f"[Weapon Collector] {e!r}")
        return notify(str(e) if isinstance(e,ValueError) else tr("err.operation"))


def choose(title,message,actions):
    global _box
    buttons=[OptionBoxButton(text,tip) for text,tip,_ in actions]
    def chosen(box,button):
        del box
        callback=next(action for b,(_,_,action) in zip(buttons,actions) if b is button)
        if callback:
            guarded(callback)
    _box=OptionBox(title=title,message=message,buttons=buttons,on_select=chosen)
    _box.show()
    return _box


def actor(key):
    pc=get_pc(possibly_loading=True)
    return pc,selected(inventory(pc),key)


def inspection_movie():
    return _inspect[0]() if _inspect else None


def fit_editor_mesh(movie):
    if _editor is not None and movie.MyInspectionMesh:
        # The inspection model renders in front of the movie's 2D sprites.
        movie.ScaleMesh(-2.0 if _editor.aspect<1.55 else -1.0)


_ROTATION_FIELDS=('MeshRotation','MeshRotationQuat','MeshRotationPitchQuat','MeshRotationYawQuat')


def render_inspection(w, *, baseline=None, pc=None, keep_rotation=False):
    if movie:=inspection_movie():
        old=movie.MyInspectionMesh
        rotation=None
        if keep_rotation and old:
            try:
                # Struct reads are live views. InspectItem resets the input
                # quaternions and replaces the rendered mesh synchronously.
                rotation=(tuple(copy(getattr(movie,name)) for name in _ROTATION_FIELDS),
                          copy(old.Rotation))
            except (AttributeError,RuntimeError,ValueError,TypeError) as exc:
                logging.warning(f'[Weapon Collector] Read inspection rotation: {exc!r}')
        with prevent_hooking_direct_calls():
            DIAGNOSTICS.mark('movie.inspect')
            movie.InspectItem(w)
        if baseline is not None:
            try:
                DIAGNOSTICS.mark('movie.compare')
                show_native_comparison(movie,pc,w,baseline)
            except (AttributeError,RuntimeError,ValueError,TypeError) as exc:
                logging.warning(f'[Weapon Collector] Native card comparison: {exc!r}')
        new=movie.MyInspectionMesh
        if old and (not new or old._get_address()!=new._get_address()):
            old.SetHidden(True)
            old.DetachFromAny()
        fit_editor_mesh(movie)
        DIAGNOSTICS.mark('movie.complete')
        if rotation is not None and new:
            try:
                values,visible=rotation
                for name,value in zip(_ROTATION_FIELDS,values):
                    setattr(movie,name,value)
                # Place the new mesh immediately, before the next inspector tick.
                new.SetRotation(visible)
            except (AttributeError,RuntimeError,ValueError,TypeError) as exc:
                logging.warning(f'[Weapon Collector] Restore inspection rotation: {exc!r}')


def replace_preview(new=None):
    global _preview
    old,_preview=_preview,new
    if old and old!=new:
        old.Destroy()


def retire(old):
    _retired.append(WeakPointer(old))


def open_item(key,native=False):
    pc,w=actor(key)
    rows=[]
    current=active_parts(w)
    for slot,title in slots_for(w).items():
        choices=options_for(w,slot)
        if len(choices)>1:
            rows.append((f"{title}: {label(current[slot])}",tr("choices.tip"),partial(open_target,key,slot,native)))
    additions=new_parts(w,CATALOG)
    if additions:
        rows.append((tr("salvage.item"), tr("salvage.tip"),partial(confirm_salvage,key,additions,native)))
    rows.append((tr("back.inspect") if native else tr("back.pack"),"",None if native else open_workshop))
    return choose(tr("title"),w.GetShortHumanReadableName(),rows)


def open_target(key,slot,native=False):
    pc,w=actor(key)
    current=active_parts(w)[slot]
    slot_title=slots_for(w)[slot]
    rows=CATALOG.rows(key[3],slot,current,options_for(w,slot))
    choices=[]
    for part,state in rows:
        status=workshop_part_state(slot,part,state)
        tag='['+tr('state.'+status)+']'
        info=tr('state.'+status+'.tip')
        action=partial(confirm_install,key,slot,part,current,native) if status=="unlocked" else partial(open_target,key,slot,native)
        choices.append((f"{tag} {label(part)}",info,action))
    choices.append((tr("back"),"",partial(open_item,key,native)))
    return choose(f"{w.GetShortHumanReadableName()} — {slot_title}",tr("choices.summary"),choices)


def confirm_install(key,slot,part,current,native):
    pc,w=actor(key)
    slot_title=slots_for(w)[slot]
    @audit('inspect.install')
    def apply():
        global _inspect, _preview
        pc,w=actor(key)
        diagnostic_mode(pc)
        DIAGNOSTICS.mark('install.commit')
        fresh=install(pc,key,part,CATALOG,slot,expected=current)
        if not fresh:
            raise ValueError(tr("err.replace"))
        DIAGNOSTICS.mark('install.committed')
        retire(w)
        if native and inspection_movie():
            try:
                render_inspection(fresh)
                _inspect=(_inspect[0],inspect_weapon(fresh))
                replace_preview()
            except Exception as e:
                logging.warning(f"[Weapon Collector] Installed, but inspection refresh failed: {e!r}")
        show_hud_message(tr("title"),tr("install.done",slot=slot_title,part=label(part)))
    @audit('inspect.preview')
    def try_part():
        global _preview
        pc,_=actor(key)
        diagnostic_mode(pc)
        clone=preview(pc,key,slot,part,current,CATALOG)
        render_inspection(clone)
        replace_preview(clone)
    actions=[(tr("back"),"",partial(open_target,key,slot,native)),(tr("install"),"",apply)]
    if native and inspection_movie():
        actions.append((tr("preview"),tr("preview.hint",key=workshop_key.key or "F8"),try_part))
    return choose(tr("install.ask"),f"{slot_title}: {label(current)} → {label(part)}",actions)


def confirm_salvage(key,parts,native=False):
    _,obj=actor(key)
    names_for=slots_for(obj)
    @audit('salvage.single')
    def apply():
        global _preview
        changed=salvage(get_pc(possibly_loading=True),key,parts,CATALOG)
        if not changed:
            raise ValueError(tr("err.salvage"))
        if native and (movie:=inspection_movie()):
            try:
                movie.Close(False)
            except (TypeError,AttributeError):
                movie.OnClose()
        _preview=None
        show_hud_message(tr("title"),tr("salvage.unlocked",parts=", ".join(names_for[s]+": "+label(p) for s,p in changed)))
    names=", ".join(names_for[s]+": "+label(p) for s,p in parts)
    return choose(tr("salvage.ask"),tr("salvage.confirm",parts=names),
                  [(tr("cancel"),"",partial(open_item,key,native)),(tr("salvage"),"",apply)])


def open_workshop(donor=False):
    pc=get_pc(possibly_loading=True)
    if not donor and pc and pc.Pawn and _runtime.network_workshop(pc):
        return notify(tr("open.hint",key=workshop_key.key or "F8"))
    inv=inventory(pc)
    rows=[]
    for num,w in enumerate(inv.Backpack,1):
        key=inspect_weapon(w)
        if not key or not any(len(options_for(w,s))>1 for s in slots_for(w)):
            continue
        parts=new_parts(w,CATALOG) if donor else []
        if donor and not parts:
            continue
        action=partial(confirm_salvage,key,parts) if donor else partial(open_item,key)
        tip=tr("salvage.parts",count=len(parts)) if donor else tr("item.slot")
        rows.append((tr("item.entry",number=num,item=w.GetShortHumanReadableName(),level=key[2]),tip,action))
    if not rows:
        return notify(tr("salvage.none") if donor else tr("item.none"))
    rows.append((tr("back.action"),"",open_main))
    return choose(tr("salvage.list") if donor else tr("item.list"), tr("item.summary"),rows)


def _commit_salvage(pc,plan,**kwargs):
    with DIAGNOSTICS.operation('salvage.bulk'):
        diagnostic_mode(pc)
        DIAGNOSTICS.mark('salvage.commit')
        result=salvage_trash(pc,plan,CATALOG,**kwargs)
        DIAGNOSTICS.mark('salvage.committed')
        return result


def quick_salvage(pc):
    try:
        safe = safe_f8_option is not None and safe_f8_option.value
        plan = plan_trash(pc, CATALOG, only_new=True) if safe else plan_trash(pc, CATALOG)
        removed,unlocked=_commit_salvage(pc,plan) if plan.entries else (0,0)
        message = tr("salvage.count", items=removed, parts=unlocked)
        if safe and plan.no_new:
            message += ' ' + safety_tr('safe.kept', count=plan.no_new)
        show_hud_message(tr("title"),message,4.0)
    except Exception as e:
        logging.warning(f"[Weapon Collector] Quick salvage: {e!r}")
        show_hud_message(tr("title"),str(e) if isinstance(e,ValueError) else tr("err.quick_salvage"),4.0)


def coop_salvage(pc):
    session=_public.open_coop_session(pc,lambda:get_pc(possibly_loading=True))
    if session is None:
        raise ValueError(tr('public.changed'))
    safe=safe_f8_option is not None and safe_f8_option.value
    plan=plan_trash(pc,CATALOG,only_new=True,session=session) if safe else plan_trash(pc,CATALOG,session=session)

    def report(removed, unlocked):
        message=tr('salvage.count',items=removed,parts=unlocked)
        if safe and plan.no_new:
            message += ' ' + safety_tr('safe.kept',count=plan.no_new)
        show_hud_message(tr('title'),message,4.0)

    if not plan.entries:
        return report(0,0)

    def apply():
        report(*_commit_salvage(pc,plan,session=session))

    return choose(tr('salvage.ask'),safety_tr('coop.confirm',count=len(plan.entries),parts=len(plan.discoveries)),
                  [(tr('cancel'),'',None),(tr('salvage'),'',apply)])


def open_main():
    pc=get_pc(possibly_loading=True)
    if pc and pc.Pawn and _runtime.network_workshop(pc):
        return choose(tr("title"),tr("open.hint",key=workshop_key.key or "F8"),
                      [(tr('salvage.list'),'',lambda:coop_salvage(get_pc(possibly_loading=True))),(tr('close'),'',None)])
    return choose(tr("title"),tr("open.hint",key=workshop_key.key or "F8"),
                  [(tr("fit"),"",open_workshop),(tr("salvage.donor"),"",partial(open_workshop,True)),
                   (tr("close"),"",None)])


def close_editor(restore=False):
    global _editor,_preview
    editor,_editor=_editor,None
    if editor is not None:
        editor.dispose()
        if restore and inspection_movie():
            try:
                _,w=getattr(editor,'resolve_item',actor)(editor.key)
                render_inspection(w,keep_rotation=True)
            finally:
                replace_preview()
            return
    replace_preview()


def open_editor(movie,key):
    def current_pc():
        return get_pc(possibly_loading=True)
    session=_lan.open_session(current_pc(),current_pc,lambda: _lan.read_endpoint(LAN_SETTINGS))
    online=None if session else _public.open_coop_session(current_pc(),current_pc)
    selected_session=session or online
    pc=current_pc()
    inv=selected_session.get()[1] if selected_session else inventory(pc)
    worn=_equipped.capture(pc,inv,key)
    get_equipped=(selected_session.get if selected_session else _equipped.solo_get(pc,current_pc)) if worn else None
    resolve=partial(worn.actor,get_equipped) if worn else selected_session.actor if selected_session else actor
    _,w=resolve(key)
    titles=slots_for(w)
    order=_lan.slot_order(w) if selected_session else (("Barrel","Grip","Sight","Stock",*ACCESSORY_SLOTS) if w.Class.Name=="WillowWeapon" else titles)
    slots=[(s,titles[s]) for s in order if len(options_for(w,s))>1]
    if not slots:
        raise ValueError(tr("err.no_slots"))
    def rows(k,slot):
        _,obj=resolve(k)
        active=active_parts(obj)[slot]
        entries=CATALOG.rows(k[3],slot,active,options_for(obj,slot))
        return [(p,workshop_part_state(slot,p,s)) for p,s in entries],active
    @audit('inspect.preview')
    def show_preview(k,slot,part,current):
        global _preview
        pc,w=resolve(k)
        diagnostic_mode(pc)
        if part is None:
            if _preview is not None: render_inspection(w,keep_rotation=True)
            replace_preview()
            return
        DIAGNOSTICS.mark('preview.build')
        clone=(worn.preview(get_equipped,k,slot,part,current,CATALOG) if worn else
               online.preview(k,slot,part,current,CATALOG) if online else
               _lan.preview(session,k,slot,part,current,CATALOG) if session else
               preview(pc,k,slot,part,current,CATALOG,allow_locked=True))
        DIAGNOSTICS.mark('preview.ready')
        try:
            render_inspection(clone,baseline=w,pc=pc,keep_rotation=True)
        except BaseException:
            clone.Destroy()
            raise
        replace_preview(clone)
    @audit('inspect.install')
    def apply(k,slot,part,current):
        global _inspect,_preview
        pc,w=resolve(k)
        diagnostic_mode(pc)
        DIAGNOSTICS.mark('install.commit')
        fresh=(worn.install(get_equipped,k,part,CATALOG,slot,current) if worn else
               online.install(k,part,CATALOG,slot,current) if online else
               _lan.install(session,k,part,CATALOG,slot,current) if session else
               install(pc,k,part,CATALOG,slot,expected=current))
        if not fresh:
            raise ValueError(tr("err.replace"))
        DIAGNOSTICS.mark('install.committed')
        new_key=inspect_weapon(fresh)
        _inspect=(_inspect[0],new_key)
        if not worn:
            retire(w)
        render_inspection(fresh,keep_rotation=True)
        replace_preview()
        return new_key
    model,rarity=_runtime.scope(w).casefold(),int(w.GetRarityLevel())
    def wished_rows(slot):
        try:
            return WISHLIST.parts_for(model,rarity,slot)
        except (ValueError,OSError) as exc:
            LOOT_ALERTS.warn('wishlist',exc)
            return set()
    editor=Editor(movie,key,slots,rows,label,show_preview,apply,movie_ref=WeakPointer(movie),
                  shortcut=workshop_key.key or "F8",wished_rows=wished_rows)
    if selected_session or worn:
        editor.resolve_item=resolve
    return editor


@audit('inspect.open')
def toggle_native_editor():
    global _editor
    if _editor is not None:
        return close_editor(restore=True)
    if _inspect and (movie:=inspection_movie()):
        _editor=open_editor(movie,_inspect[1])
        fit_editor_mesh(movie)


def toggle_wish(editor):
    if getattr(editor,'read_only',False) or not getattr(editor,'wishlist_allowed',True):
        return
    index = editor.choice.index
    if index is None:
        editor.status = tr('wish.select')
    else:
        part, state = editor.rows[index]
        if state != 'locked':
            editor.status = tr('wish.already')
        else:
            _, item = getattr(editor,'resolve_item',actor)(editor.key)
            model, rarity = _runtime.scope(item), int(item.GetRarityLevel())
            added = WISHLIST.toggle(model,rarity,editor.slot,part)
            editor.status = tr('wish.added' if added else 'wish.removed',part=label(part))
    editor.cancel_input()
    editor.render()


@hook("WillowGame.ItemInspectionGFxMovie:InspectItem", Type.POST)
def record_inspection(movie,args,ret,fn):
    global _inspect,_preview
    close_editor()
    key=inspect_weapon(args.Thing)
    _inspect=(WeakPointer(movie),key) if key else None


@hook("WillowGame.ItemInspectionGFxMovie:HandleInputKey")
def inspection_key(movie,args,ret,fn):
    if not (_inspect and inspection_movie() and inspection_movie()._get_address()==movie._get_address()):
        return None
    key,event=str(args.ukey),int(args.uevent)
    if (_editor is not None and not _editor.sync_focus()
            and key.casefold() in (str(workshop_key.key).casefold(),"escape","leftmousebutton","up","down","left","right","enter","return","backspace","f7")):
        return Block, True
    if key.casefold()==str(workshop_key.key).casefold() and event==0:
        guarded(toggle_native_editor)
        return Block, True
    if _editor is None:
        return None
    if key.casefold()=="escape" and event==0:
        guarded(lambda:close_editor(restore=True))
        return Block, True
    try:
        if key.casefold() == 'f7':
            if event == 0 and not _editor.redraw_pending:
                toggle_wish(_editor)
            return Block, True
        if _editor.key_event(key,event):
            return Block, True
    except Exception as e:
        logging.warning(f"[Weapon Collector] Visual editor input: {e!r}")
        _editor.status=str(e) if isinstance(e,ValueError) else tr("err.editor")
        try: _editor.render()
        except Exception:
            close_editor(restore=True)
        return Block, True
    return None


@hook("WillowGame.WillowGameViewportClient:Tick",Type.POST_UNCONDITIONAL)
def finish_native_branding(*_):
    if _native_language is None:
        refresh_language()
    if _editor is not None:
        active=_editor
        # Query native input focus again only when Windows foreground has
        # returned and the editor needs to rebind its movie.
        def movie_ready():
            pc=get_pc(possibly_loading=True)
            manager=pc.GFxUIManager if pc else None
            if not manager:
                return False
            focused=manager.FindFocusMovie() or manager.GetPlayingMovie()
            return bool(focused and focused==inspection_movie())
        if not active.sync_focus(frame=True,movie_ready=movie_ready):
            return
        active.retry_render()
        active.finish_branding()
    if _retired and not inspection_movie():
        pc=get_pc(possibly_loading=True)
        manager=pc.GFxUIManager if pc else None
        if manager and not manager.FindFocusMovie() and not manager.IsBlockingMoviePlaying():
            for ref in _retired:
                if old:=ref():
                    old.Destroy()
            _retired.clear()


@hook('WillowGame.WillowGameViewportClient:Tick',Type.POST_UNCONDITIONAL)
def wanted_tick(*_):
    try:
        LOOT_ALERTS.scan(get_pc(possibly_loading=True))
    except (OSError,ValueError,TypeError,RuntimeError,AttributeError) as exc:
        LOOT_ALERTS.warn('scan',exc)


def draw_wanted_badge(hud,pickup):
    try:
        LOOT_ALERTS.annotate(get_pc(possibly_loading=True),hud,pickup)
    except (OSError,ValueError,TypeError,RuntimeError,AttributeError) as exc:
        LOOT_ALERTS.warn('loot card',exc)


@hook('WillowGame.WillowHUD:SetCanPickupItem',Type.POST)
def wanted_card(hud,args,*_):
    draw_wanted_badge(hud,args.Pickup)


@hook('WillowGame.WillowHUD:ShowPickupCard',Type.POST)
def wanted_card_visibility(hud,args,*_):
    draw_wanted_badge(hud,(hud.CachedHoverPickup or hud.CachedBestPickup) if args.bShow else None)


@hook('WillowGame.WillowPickup:PickedUpBy',Type.POST)
def wanted_picked_up(pickup,*_):
    LOOT_ALERTS.remove(pickup)


@hook('WillowGame.WillowPlayerController:WillowClientShowLoadingMovie')
def wanted_clear(*_):
    LOOT_ALERTS.clear()


@hook('WillowGame.StatusMenuMapGFxObject:FindObjects',Type.POST)
def wanted_map(map_obj,*_):
    try:
        LOOT_ALERTS.filter_map(map_obj)
    except (OSError,ValueError,TypeError,RuntimeError,AttributeError) as exc:
        LOOT_ALERTS.warn('filter map',exc)


WANTED_HOOKS = [wanted_tick,wanted_card,wanted_card_visibility,wanted_picked_up,wanted_clear,wanted_map]


@hook("WillowGame.ItemInspectionGFxMovie:OnClose")
def inspection_closed(movie,args,ret,fn):
    global _inspect,_preview
    if inspection_movie() and inspection_movie()._get_address()==movie._get_address():
        close_editor()
        _inspect=None


def quick_salvage_key():
    pc=get_pc(possibly_loading=True)
    if not pc or not pc.Pawn or pc.Pawn.Class.Name!="WillowPlayerPawn" or not pc.GFxUIManager:
        return
    if inspection_movie() or (_box is not None and _box.is_showing()):
        return  # The inspection movie handles the same key itself.
    manager=pc.GFxUIManager
    focus, playing=manager.FindFocusMovie(),manager.GetPlayingMovie()
    if focus and focus.Class.Name!="WillowHUDGFxMovie":
        return
    if playing and playing.Class.Name not in ("WillowHUDGFxMovie","EchoVersionGFxMovie"):
        return
    if pc.GetHUDMovie():
        if _runtime.network_workshop(pc):
            guarded(lambda:coop_salvage(pc))
        else:
            quick_salvage(pc)


workshop_key=keybind("Open weapon workshop","F8",quick_salvage_key,
                     display_name=tr("mod.bind"))


@command("collector",description=tr("mod.command"))
def console_workshop(_:Namespace):
    pc=get_pc(possibly_loading=True)
    if pc and pc.Pawn and pc.Pawn.Class.Name=="WillowPlayerPawn":
        guarded(toggle_native_editor if inspection_movie() else open_main)


def cleanup():
    global _box,_inspect,_preview
    LOOT_ALERTS.clear()
    if _box is not None and _box.is_showing():
        _box.hide()
    close_editor(restore=True)
    _box=_inspect=_preview=None
    DIAGNOSTICS.close()


def at_main_menu():
    pc=get_pc(possibly_loading=True)
    if not pc or (pc.Pawn and pc.Pawn.Class.Name == "WillowPlayerPawn"):
        return False
    frontend=pc.GetFrontendMovie()
    return bool(frontend and frontend.Class.Name == "FrontendGFxMovie")


def reset_message(message):
    return choose(tr("collection"),message,[(tr("close"),"",None)])


def reset_guard(action):
    try:
        if not at_main_menu():
            return reset_message(tr("reset.menu_only"))
        return action()
    except Exception as e:
        logging.warning(f"[Weapon Collector] Catalog reset: {e!r}")
        return reset_message(str(e) if isinstance(e,ValueError) else tr("err.reset"))


def ask_reset(_option):
    def offer():
        known=CATALOG.read()
        if not known:
            return reset_message(tr("reset.empty"))
        def confirm():
            def apply():
                n,backup=CATALOG.reset(known)
                logging.info(f"[Weapon Collector] Catalog reset: {n} entries; backup={backup}")
                return reset_message(tr("reset.done",count=n))
            return reset_guard(apply)
        return choose(tr("reset.ask"),
                      tr("reset.warning",count=len(known)),
                      [(tr("cancel"),tr("reset.keep"),None),(tr("reset.button"),tr("reset.clear"),confirm)])
    return reset_guard(offer)


reset_option=ButtonOption("Reset Part Catalog", display_name=tr("reset.button"),
    description=tr("reset.tip"), on_press=ask_reset)


def ask_wishlist_reset(_option):
    def message(text):
        return choose(tr('wish.reset.button'),text,[(tr('close'),'',None)])
    def guarded_reset(action):
        try:
            if not at_main_menu():
                return message(tr('wish.reset.menu_only'))
            return action()
        except WishlistChanged:
            return message(tr('wish.reset.changed'))
        except (OSError,ValueError,RuntimeError) as exc:
            logging.warning(f'[Weapon Collector] Wishlist reset: {exc!r}')
            return message(tr('err.operation'))
    def offer():
        wishlist = WISHLIST
        expected, count = wishlist.reset_plan()
        if not count:
            return message(tr('wish.reset.empty'))
        def apply():
            if wishlist is not WISHLIST:
                return message(tr('wish.reset.changed'))
            n = wishlist.reset(expected)
            return message(tr('wish.reset.done',count=n))
        return choose(tr('wish.reset.ask'),tr('wish.reset.warning',count=count),
                      [(tr('cancel'),'',None),(tr('wish.reset.button'),'',partial(guarded_reset,apply))])
    return guarded_reset(offer)


wishlist_reset_option = ButtonOption('Stop Tracking All Wanted Parts', display_name=tr('wish.reset.button'),
                                     description=tr('wish.reset.tip'), on_press=ask_wishlist_reset)


def restore_guard(action):
    try:
        if not at_main_menu():
            return reset_message(safety_tr('restore.menu_only'))
        return action()
    except Exception as e:
        logging.warning(f"[Weapon Collector] Catalog restore: {e!r}")
        return reset_message(str(e) if isinstance(e, ValueError) else safety_tr('restore.error'))


def confirm_restore(backup):
    def offer():
        expected = CATALOG.snapshot()
        def apply():
            n, previous = CATALOG.restore(backup, expected)
            logging.info(f"[Weapon Collector] Catalog restored: {n} entries; source={backup.path}; previous={previous}")
            return reset_message(safety_tr('restore.done', count=n))
        return choose(safety_tr('restore.ask'), safety_tr('restore.warning', count=len(backup.rows)),
                      [(tr('cancel'), '', None), (safety_tr('restore.button'), backup.path.name,
                                                 partial(restore_guard, apply))])
    return restore_guard(offer)


def ask_restore(_option):
    def offer():
        backups = CATALOG.list_backups()
        if not backups:
            return reset_message(safety_tr('restore.none'))
        options = []
        for backup in backups:
            name = backup.path.name
            kind = ('restore.auto' if name.startswith('auto-') else
                    'restore.reset' if name.startswith('before-reset-') else 'restore.previous')
            date = datetime.fromtimestamp(backup.modified_ns // 1_000_000_000).isoformat(sep=' ')
            text = safety_tr('restore.entry', kind=safety_tr(kind), date=date, count=len(backup.rows))
            options.append((text, name, partial(confirm_restore, backup)))
        options.append((tr('cancel'), '', None))
        return choose(safety_tr('restore.button'), safety_tr('restore.choose'), options)
    return restore_guard(offer)


restore_option = ButtonOption('Restore Part Catalog', display_name=safety_tr('restore.button'),
                              description=safety_tr('restore.tip'), on_press=ask_restore)
def show_diagnostic_report():
    say=diagnostic_tr
    def message(text,actions=()):
        return choose(say('title'),text,[*actions,(tr('close'),'',None)])
    def export():
        try:
            path=DIAGNOSTICS.export()
            if path is None:return message(say('none'))
        except OSError:
            return message(say('fail'))
        def open_text():
            try:os.startfile(str(path))
            except (OSError,AttributeError):return message(say('fail'))
        return message(say('saved'),[(say('saved_open'),'',open_text)])
    def confirm_delete():
        def delete():
            try:DIAGNOSTICS.delete()
            except OSError:return message(say('fail'))
            return message(say('deleted'))
        return message(say('sure'),[(tr('cancel'),'',None),(say('delete'),'',delete)])
    report=DIAGNOSTICS.report()
    if report is None:return message(say('none'))
    heading=say(report['classification'])
    if code:=report.get('exception_code'):heading+=' '+code
    last='\n'.join(f"+{e['t']}s  {e['event']} / {e['phase']}" for e in report['events'][-5:])
    return message(heading+'\n\n'+last+'\n\n'+say('manual'),[(say('save'),'',export),(say('delete'),'',confirm_delete)])


diagnostic_report_option=ButtonOption('View Local Crash Report',display_name=diagnostic_tr('report'),
                                     description=diagnostic_tr('report_tip'),on_press=show_diagnostic_report)
# Read the live option value; this also follows values loaded from saved mod settings.
CATALOG.auto_backup = lambda: auto_backup_option is None or auto_backup_option.value

_mod = None
_mod = build_mod(description=tr("mod.description"),
                 options=[o for o in (safe_f8_option, auto_backup_option, loot_sound_option, wishlist_reset_option, restore_option, reset_option, diagnostic_option, diagnostic_report_option) if o is not None],
                 keybinds=[workshop_key], commands=[console_workshop],
                 hooks=[record_inspection, inspection_key, inspection_closed, finish_native_branding, *WANTED_HOOKS],
                 on_enable=on_enable, on_disable=cleanup)
