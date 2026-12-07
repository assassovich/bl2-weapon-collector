"""Keyboard Secondary Use: process bounded waves while held."""
from collections import Counter
from types import SimpleNamespace
from time import monotonic
import ctypes
import os
import sys

import unrealsdk
from mods_base import BoolOption, SliderOption, get_pc, hook
from ui_utils import show_hud_message
from unrealsdk import find_all, logging
from unrealsdk.hooks import Type
from unrealsdk.unreal import WeakPointer
from . import i18n
from .shop_logic import GEAR


TRASH = 0
HOLD_SECONDS = 0.40
WAVE_SECONDS = 0.30
WAVE_LIMIT = 8
CHEST_REACH = 400
RADIUS = SliderOption('Trash pickup radius', 1600, 350, 3500, 50)
SALVAGE = BoolOption('Salvage new pickups', False)


def notify(pc, key, **values):
    code = i18n.engine_language(unrealsdk, pc)
    title = i18n.flash(i18n.text('hud.title', code), code)
    message = i18n.flash(i18n.text(key, code, **values), code)
    show_hud_message(title, message, 3.0)


def secondary_key(pc):
    key = str(pc.PlayerInput.GetKeyForAction('UseSecondary', True, False)) if pc.PlayerInput else ''
    return '' if key.casefold() in ('', 'none') else key


def solo(pc):
    if not pc or not pc.Pawn or pc.Pawn.Class.Name != 'WillowPlayerPawn':
        return False
    world = pc.WorldInfo
    return (bool(world) and not pc.IsInPublicOnlineGame() and
            (int(world.NetMode) == 0 or (int(world.NetMode) == 2 and bool(world.GRI) and len(world.GRI.PRIArray) == 1)))


def lan_chest_session(pc):
    if not (pc and pc.Pawn and pc.Pawn.Class.Name == 'WillowPlayerPawn' and pc.WorldInfo
            and (int(pc.WorldInfo.NetMode), int(pc.Role)) == (2, 3) and pc.IsLocalPlayerController()
            and not pc.IsInPublicOnlineGame() and pc.WorldInfo.GRI):
        return None
    gri = pc.WorldInfo.GRI
    roster = tuple(gri.PRIArray)
    if len(roster) < 2 or not all(roster) or pc.PlayerReplicationInfo not in roster:
        return None
    try:
        subsystem, = (o for o in find_all('OnlineSubsystemSteamworks', exact=True)
                      if not o.Name.startswith('Default__'))
        settings = subsystem.GameInterfaceImpl.GetGameSettings('Game')
        if settings and settings.bIsLanMatch and int(pc.GetRestoreNetworkType(settings)) == 1:
            return gri._get_address(), tuple(sorted(p._get_address() for p in roster))
    except (AttributeError, RuntimeError, ValueError, TypeError):
        pass
    return None


def gameplay(pc, *, chest_only=False):
    if not (bool(pc and pc.Pawn and pc.Pawn.Class.Name == 'WillowPlayerPawn') if chest_only else solo(pc)):
        return False
    if not pc.GFxUIManager or not pc.GetHUDMovie() or pc.IsPaused():
        return False
    manager = pc.GFxUIManager
    focus, playing = manager.FindFocusMovie(), manager.GetPlayingMovie()
    return (not focus or focus.Class.Name == 'WillowHUDGFxMovie') and (
        not playing or playing.Class.Name in ('WillowHUDGFxMovie', 'EchoVersionGFxMovie'))


def foreground():
    if os.name != 'nt':
        return True
    user = ctypes.windll.user32
    pid = ctypes.c_ulong()
    window = user.GetForegroundWindow()
    return bool(window and not user.IsIconic(window) and
                user.GetWindowThreadProcessId(window, ctypes.byref(pid)) and pid.value == os.getpid())


class Hold:
    def __init__(self):
        self.reset()

    def reset(self):
        self.key = self.context = None
        self.next_wave = 0.0
        self.fired = False
        self.picked = set()
        self.removed = self.unlocked = 0
        self.chest = self.seen = self.lan = None

    def press(self, key, now, context):
        if not self.key:
            self.key, self.next_wave, self.context = key, now + HOLD_SECONDS, context
            return True
        return False

    def release(self, key):
        if key == self.key:
            self.reset()
            return True
        return False

    def poll(self, now, context):
        if not self.key or self.context != context:
            self.reset()
            return False
        if now >= self.next_wave:
            self.next_wave = now + WAVE_SECONDS
            self.fired = True
            return True
        return False


def uid(obj):
    data = getattr(obj, 'DefinitionData', None)
    return int(data.UniqueId) if data and hasattr(data, 'UniqueId') else None


def backpack(inv):
    return tuple(x for x in inv.Backpack if x)


def occupied(pc, inv):
    ids = {uid(x) for x in backpack(inv)}
    ids.add(uid(pc.Pawn.Weapon))
    observed = set()
    for item in (inv.InventoryChain, inv.ItemChain):
        while item and item._get_address() not in observed:
            observed.add(item._get_address())
            ids.add(uid(item))
            item = item.Inventory
    return ids


def attached_container(drop):
    if not drop or not getattr(drop, 'bIsPickupAttachedToSomething', False):
        return None
    base = drop.Base
    if base and base.Class.Name == 'WillowInteractiveObject' and base.bInitialized and not base.bDeleteMe:
        return base
    return None


def trash_kind(item):
    if not item or getattr(item, 'bDeleteMe', False):
        return None
    kind = str(item.Class.Name)
    if kind not in GEAR:
        # A non-gear item must be kept in the backpack and have a native cash
        # value. Do not route ammo, health or currency through trash pickup.
        definition = getattr(getattr(item, 'DefinitionData', None), 'ItemDefinition', None)
        if (not definition or getattr(definition, 'bPlayerUseItemOnPickup', True) or getattr(definition, 'bMissionItem', False)
                or not item.CanInventoryBeDroppedByOwner() or int(item.GetMonetaryValueInCurrency(0)) <= 0):
            return None
    if int(item.GetMark()) == 2 or (kind == 'WillowWeapon' and item.IsMissionWeapon()):
        return None
    return kind


def eligible(drop, chest=None):
    if not drop or not drop.bPickupable or drop.bIsMissionItem or drop.bIsMissionDirector:
        return None
    if chest is not None:
        if attached_container(drop) != chest:
            return None
    elif drop.Base or not (drop.bPickupAtRest or drop.ImpactEffectPlayCount >= 1):
        return None
    obj = drop.Inventory
    if not trash_kind(obj):
        return None
    ident = uid(obj)
    return ident if ident else None


def dist_sq(a, b):
    return (a.X - b.X) ** 2 + (a.Y - b.Y) ** 2 + (a.Z - b.Z) ** 2


def chest_target(pc, radius, seen):
    origin = pc.Pawn.Location
    aimed = attached_container(seen)
    if aimed and dist_sq(origin, seen.Location) <= radius ** 2:
        return aimed
    nearest = None
    limit = min(radius, CHEST_REACH) ** 2
    for drop in pc.GetWillowGlobals().PickupList:
        chest = attached_container(drop)
        if chest and eligible(drop, chest) is not None:
            distance = dist_sq(origin, chest.Location)
            if distance < limit and dist_sq(origin, drop.Location) <= radius ** 2:
                nearest, limit = chest, distance
    return nearest


def collect(pc, inv, radius, skip=(), *, chest=None):
    p = pc.Pawn.Location
    previous = occupied(pc, inv)
    previous.update(skip)
    candidates, observed = [], set()
    for drop in tuple(pc.GetWillowGlobals().PickupList):
        if not drop or (address := drop._get_address()) in observed:
            continue
        observed.add(address)
        distance = dist_sq(p, drop.Location)
        if distance <= radius ** 2 and (ident := eligible(drop, chest)) is not None and ident not in previous:
            candidates.append((distance, ident, WeakPointer(drop)))
    counts = Counter(ident for _, ident, _ in candidates)
    picked = []
    attempts = 0
    for _, ident, ref in sorted(candidates, key=lambda row: row[0]):
        drop = ref()
        if counts[ident] != 1 or not drop or eligible(drop, chest) != ident:
            continue
        if not inv.HasRoomInInventoryFor(drop):
            continue
        if attempts == WAVE_LIMIT:
            break
        attempts += 1
        kind = str(drop.Inventory.Class.Name)
        pc.PickupPickupable(drop, False)
        new = [obj for obj in backpack(inv) if uid(obj) == ident]
        if len(new) == 1 and not new[0].bReadied and trash_kind(new[0]) == kind:
            new[0].SetMark(TRASH)
            if int(new[0].GetMark()) == TRASH:
                picked.append(ident)
    return tuple(picked)


def salvage_new(pc, inv, picked, runtime, catalog, *, session=None):
    known = frozenset(catalog.read())

    class CatalogView:
        key = staticmethod(catalog.key)

        def read(self):
            return known

    view = CatalogView()
    rows = backpack(inv)
    ids = Counter(uid(obj) for obj in rows)
    selected = set(picked)
    donors = {}
    discoveries = set()
    for obj in rows:
        ident = uid(obj)
        if (ident not in selected or ids[ident] != 1 or obj.Class.Name not in GEAR or obj.bReadied or obj == pc.Pawn.Weapon
                or int(obj.GetMark()) != TRASH or not obj.CanInventoryBeDroppedByOwner()):
            continue
        key = runtime.inspect_weapon(obj)
        if not key or key[0] != ident:
            continue
        donors[ident] = obj
        discoveries.update(catalog.key(key[3], slot, part) for slot, part in runtime.new_parts(obj, view))
    if not donors:
        return 0, 0
    if session is not None:
        # Weapon Collector's tested co-op transaction revalidates the session and
        # can restore the inventory definitions on a local failure.
        plan = SimpleNamespace(known=known, discoveries=frozenset(discoveries))
        return runtime._commit_coop_trash(session, inv, plan, tuple(donors.values()), catalog)

    def remove():
        for obj in donors.values():
            inv.RemoveInventoryFromBackpack(obj)
        inv.UpdateBackpackInventoryCount()
        if donors.keys() & occupied(pc, inv):
            raise RuntimeError('The game did not remove every salvage donor')

    def restore():
        existing = occupied(pc, inv)
        for ident, obj in donors.items():
            if ident not in existing:
                inv.AddBackpackInventory(obj)
                obj.SetMark(TRASH)
        inv.UpdateBackpackInventoryCount()
        restored = {uid(obj) for obj in backpack(inv) if not obj.bReadied and int(obj.GetMark()) == TRASH}
        if donors.keys() - restored:
            raise RuntimeError('The game did not restore every salvage donor')

    return len(donors), catalog.salvage_batch(known, discoveries, remove, restore)


hold = Hold()
_started_drop = None
_last_tick = 0.0


def reset():
    global _started_drop
    hold.reset()
    _started_drop = None


def context(pc):
    inv = pc.GetPawnInventoryManager()
    return pc._get_address(), pc.Pawn._get_address(), pc.WorldInfo._get_address(), inv._get_address() if inv else None


@hook('WillowGame.WillowUIInteraction:InputKey', Type.PRE)
def hold_key(_ui, args, _ret, _func):
    global _started_drop, _last_tick
    key, event = str(args.Key).casefold(), int(args.Event)
    if event == 1:
        if hold.release(key):
            _started_drop = None
        return
    if event != 0 or bool(args.bGamepad):
        return
    pc = get_pc(possibly_loading=True)
    if not pc or not foreground() or key != secondary_key(pc).casefold():
        return
    lan = None if solo(pc) else lan_chest_session(pc)
    if not gameplay(pc, chest_only=bool(lan)):
        return
    now = monotonic()
    if hold.press(key, now, context(pc)):
        _last_tick = now
        inv = pc.GetPawnInventoryManager()
        seen = pc.CurrentSeenPickupable
        target = getattr(seen, 'ObjectPointer', seen)
        hold.lan = lan
        hold.seen = WeakPointer(target) if target else None
        chest = chest_target(pc, float(RADIUS.value), target)
        hold.chest = WeakPointer(chest) if chest else None
        ident = eligible(target, chest) if target and (not chest or attached_container(target) == chest) else None
        _started_drop = ident if ident and inv and ident not in occupied(pc, inv) else None


@hook('WillowGame.WillowGameViewportClient:Tick', Type.POST)
def hold_tick(_viewport, _args, _ret, _func):
    global _last_tick, _started_drop
    if not hold.key:
        return
    pc = get_pc(possibly_loading=True)
    now = monotonic()
    if now - _last_tick > 0.75 or not foreground() or not gameplay(pc, chest_only=bool(hold.lan)):
        reset()
        return
    _last_tick = now
    if now < hold.next_wave:
        return
    if hold.lan and hold.lan != lan_chest_session(pc):
        reset()
        return
    if hold.key != secondary_key(pc).casefold():
        reset()
        return
    starting = not hold.fired
    if not hold.poll(now, context(pc)):
        return
    inv = pc.GetPawnInventoryManager()
    if not inv:
        return
    radius = float(RADIUS.value)
    if not hold.picked and hold.chest is None:
        chest = chest_target(pc, radius, hold.seen() if hold.seen else None)
        if chest:
            hold.chest = WeakPointer(chest)
            if not starting or not hold.seen or attached_container(hold.seen()) != chest:
                _started_drop = None  # Do not salvage an unrelated tap before the lid finished opening.
    chest = hold.chest() if hold.chest else None
    if hold.chest and not chest:
        reset()
        return
    if hold.lan and not chest:
        return
    first = tuple(uid(x) for x in backpack(inv) if uid(x) == _started_drop and not x.bReadied and int(x.GetMark()) == TRASH) if starting and _started_drop else ()
    picked = (*first, *collect(pc, inv, radius, hold.picked, chest=chest))
    if not picked:
        return
    hold.picked.update(picked)
    removed = unlocked = 0
    if SALVAGE.value:
        workshop = sys.modules.get('weapon_collector')
        if workshop and workshop._mod.is_enabled:
            try:
                removed, unlocked = salvage_new(pc, inv, picked, workshop._runtime, workshop.CATALOG)
            except Exception as exc:
                logging.warning(f'[PickupAsTrash] Auto salvage stopped: {exc!r}')
                reset()
                notify(pc, 'hud.unconfirmed')
                return
    hold.removed += removed
    hold.unlocked += unlocked
    remaining = len(hold.picked) - hold.removed
    notify(pc, 'hud.totals', kept=remaining, dismantled=hold.removed, parts=hold.unlocked)
