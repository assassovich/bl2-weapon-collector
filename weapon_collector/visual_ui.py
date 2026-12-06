"""Right-hand native Scaleform workshop. No external window or SWF files."""
from html import escape
from time import monotonic
from unrealsdk import make_struct
from .visual_model import Choice, layout
from .i18n import tr, ui_font
from .part_names import BRAND_NAMES,brand_name, element_badge, element_color, icon_caption

PANEL_DEPTH = 42771
PANEL_NAME = "weaponCollectorEditor"
FOCUS_SETTLE = .16
FRAME_GAP = .75
EDITOR_KEYS = frozenset(("leftmousebutton","up","down","left","right","enter","return","backspace"))
DOUBLE_CLICK_SECONDS = .50
SURFACE = 0x101922
CYAN = 0x8FE5F8
WHITE = 0xF0F7FA
MUTED = 0xA6BAC6
STATUS = {"installed":0x9DDFF6, "unlocked":0xACEDAF, "locked":0xA5ACB7, "stock":0xBBC6CE}


def as_call(obj, method, *args):
    vals = [make_struct("ASValue", Type=3, S=v) if isinstance(v,str)
            else make_struct("ASValue",Type=2,N=float(v)) for v in args]
    return obj.Invoke(method,vals)


def rectangle(clip,x,y,w,h,color,alpha=100):
    def move(method,xx,yy): as_call(clip,method,xx,yy)
    as_call(clip,"beginFill",color,alpha)
    move("moveTo",x,y)
    for xx,yy in ((x+w,y),(x+w,y+h),(x,y+h),(x,y)):
        move("lineTo",xx,yy)
    as_call(clip,"endFill")


# Real AS2 linkage and children of the game's inspection item card.
STOCK_CARD = "item card"
CARRIER_X = -2048
BRANDS = {name: name for name in (
    "bandit", "tediore", "vladof", "dahl", "torgue", "maliwan", "jakobs", "hyperion", "anshin", "pangolin"
)}
BRANDS["tedior"] = "tediore"


def brand_for(part):
    # Never use the parent weapon's maker or search the package name. Some
    # neutral parts have no brand and should keep their localized text label.
    if not part:
        return None
    name=part.rsplit(".",1)[-1]
    if "_" not in name:
        return None
    return BRANDS.get(name.rsplit("_",1)[-1].casefold())


def logo_region(row,status_w):
    return row.x+9,row.y+3,min(123,row.w-status_w-19),max(1,row.h-6)


def bevel(clip,x,y,w,h,fill,border,cut=3):
    def outline(xx,yy,ww,hh,col,cc):
        points=((xx,yy+cc),(xx+cc,yy),(xx+ww,yy),(xx+ww,yy+hh-cc),
                (xx+ww-cc,yy+hh),(xx,yy+hh),(xx,yy+cc))
        as_call(clip,"beginFill",col,100)
        as_call(clip,"moveTo",*points[0])
        for point in points[1:]: as_call(clip,"lineTo",*point)
        as_call(clip,"endFill")
    outline(x,y,w,h,border,cut)
    outline(x+1,y+1,w-2,h-2,fill,max(0,cut-1))


def stock_piece(layer,name,depth,child):
    try:
        as_call(layer,"attachMovie",STOCK_CARD,name,depth)
        card=layer.GetObject(name)
        if card is None:
            return None
        # Put all other native card decorations offscreen. Move only the
        # requested child back across the carrier's registration offset.
        card.SetPosition(CARRIER_X,0)
        return card.GetObject(child)
    except (AttributeError,ValueError,RuntimeError,TypeError):
        return None


def set_stock_element(icon,frame,region):
    x,y,w,h=region
    try:
        icon.SetFloat('_xscale',100)
        icon.SetFloat('_yscale',100)
        as_call(icon,'gotoAndStop',frame)
        iw,ih=icon.GetFloat('_width'),icon.GetFloat('_height')
        if icon.GetFloat('_currentframe') != frame or min(iw,ih)<=0:
            return False
        scale=min(w/iw,h/ih)
        icon.SetFloat('_xscale',100*scale)
        icon.SetFloat('_yscale',100*scale)
        icon.SetPosition(-CARRIER_X+x+w/2,y+h/2)
        return True
    except (AttributeError,RuntimeError,TypeError,ValueError):
        return False


def stock_frame(layer,lay):
    bg=stock_piece(layer,"nativeFrame",1,"bkgd")
    if bg is None:
        return False
    try:
        # The stock symbol starts 16 stage units left of its registration at 100%.
        w,h=bg.GetFloat("_width"),bg.GetFloat("_height")
        if w<=0 or h<=0:
            return False
        sx=bg.GetFloat("_xscale")*lay.w/w
        sy=bg.GetFloat("_yscale")*lay.h/h
        bg.SetFloat("_xscale",sx)
        bg.SetFloat("_yscale",sy)
        bg.SetPosition(-CARRIER_X+16*sx/100,0)
        return True
    except (AttributeError,ValueError,RuntimeError,TypeError):
        return False


def set_stock_logo(logo,name,region,tint):
    x,y,w,h=region
    if w<18:
        return False
    try:
        # SetManufacturer updates the nested timeline; the outer clip's
        # bounds distinguish its real emblems from the blank/default state.
        logo.SetFloat("_xscale",100)
        logo.SetFloat("_yscale",100)
        as_call(logo,"SetManufacturer","none",tint)
        blank=(logo.GetFloat("_width"),logo.GetFloat("_height"))
        if any(blank):
            return None  # The newly attached clip has not initialized yet.
        as_call(logo,"SetManufacturer",name,tint)
        lw,lh=logo.GetFloat("_width"),logo.GetFloat("_height")
        if not (lw>0 and lh>0):
            return False
        s=min(w/lw,h/lh,1.0)
        logo.SetFloat("_xscale",100*s)
        logo.SetFloat("_yscale",100*s)
        # Center relative to the native logo's midpoint; allow 2 px for
        # the slightly asymmetrical registration of some manufacturers.
        logo.SetPosition(-CARRIER_X+x+lw*s/2+2,y+h/2)
        return True
    except (AttributeError,ValueError,RuntimeError,TypeError):
        return False


def game_window():
    try:
        import ctypes as c
        import os
        from ctypes import wintypes as w
        u=c.windll.user32
        matches=[]
        @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        def check(hwnd,_):
            pid=w.DWORD(); u.GetWindowThreadProcessId(hwnd,c.byref(pid))
            title=c.create_unicode_buffer(80); u.GetWindowTextW(hwnd,title,80)
            if pid.value==os.getpid() and title.value.startswith("Borderlands 2") and u.IsWindowVisible(hwnd):
                matches.append(hwnd)
            return True
        u.EnumWindows(check,0)
        return matches[0] if matches else None
    except (OSError,AttributeError):
        return None


def game_window_foreground(hwnd):
    if not hwnd:
        return True  # Non-Windows/fallback mode.
    import ctypes as c
    from ctypes import wintypes as w
    u=c.windll.user32
    u.GetForegroundWindow.restype=w.HWND
    return bool(u.IsWindow(hwnd) and not u.IsIconic(hwnd) and u.GetForegroundWindow()==hwnd)


def client_cursor(hwnd):
    import ctypes as c
    from ctypes import wintypes as w
    u=c.windll.user32
    p,r=w.POINT(),w.RECT()
    if u.GetCursorPos(c.byref(p)) and u.ScreenToClient(hwnd,c.byref(p)) and u.GetClientRect(hwnd,c.byref(r)):
        return p.x,p.y,r.right,r.bottom
    return None


def viewport_aspect(movie, fallback, hwnd=None):
    try:
        result=movie.GetViewport().GetViewportSize(make_struct("Vector2D"))
        vals=result if isinstance(result,tuple) else (result,)
        for v in vals:
            if hasattr(v,"X") and v.X>0 and v.Y>0:
                return float(v.X/v.Y)
    except (AttributeError,ValueError,RuntimeError,TypeError):
        pass
    if hwnd and (sample:=client_cursor(hwnd)) and sample[2]>0 and sample[3]>0:
        return sample[2]/sample[3]
    return fallback


class Editor:
    def __init__(self,movie,key,slots,rows,part_label,preview,apply,*,movie_ref=None,shortcut="F8",wished_rows=None,read_only=False):
        self.read_only=read_only
        self.wished_rows=wished_rows
        self.shortcut=shortcut
        self._movie_ref=movie_ref if movie_ref is not None else lambda:movie
        self.key=key
        self.slots=tuple(slots)
        self.slot_idx=0
        self.rows_for=rows
        self.label=part_label
        self.preview=preview
        self.apply=apply
        self.choice=Choice()
        self.rows=()
        # Store only names across callbacks, not Unreal's GFxObject wrappers.
        self._view_name=None
        self._view_seq=0
        self._retry_after=None
        self.brand_jobs=[]
        self.sw=movie.GetVariableNumber("Stage.width") or 1280
        self.sh=movie.GetVariableNumber("Stage.height") or 720
        self.hwnd=game_window()
        self.focus_state='active'
        self.focus_since=self.last_focus_tick=None
        self.focus_frames=0
        self.aspect=viewport_aspect(movie,self.sw/self.sh,self.hwnd)
        self.status=""
        self.left_pressed=False
        self.row_press=None
        self.last_row_click=None
        self.reload()
        # The vanilla inspection locks the pointer for model rotation. Keep the
        # native Scaleform mouse updated only while our interactive panel is open.
        self.previous_flash_mouse=movie.bIsUsingFlashMouse
        movie.bIsUsingFlashMouse=True
        # Windows uses client_cursor() for hit testing; don't push a synthetic
        # native Flash move into a window that may be losing capture.
        if not self.hwnd:
            movie.SendMousePos()

    @property
    def movie(self):
        return self._movie_ref()

    @property
    def root(self):
        movie=self.movie
        return movie.GetVariableObject("_root") if movie is not None else None

    @property
    def clip(self):
        if self._view_name is None:
            return None
        root=self.root
        panel=root.GetObject(PANEL_NAME) if root is not None else None
        return panel.GetObject(self._view_name) if panel is not None else None

    def cancel_input(self):
        self.left_pressed=False
        self.row_press=self.last_row_click=None

    def suspend(self):
        self.cancel_input()
        self.focus_state='away'
        self.focus_since=None
        self.focus_frames=0
        self.brand_jobs=[]
        self._retry_after=None

    def sync_focus(self,now=None,*,frame=False,movie_ready=True):
        if not self.hwnd:
            return True
        now=monotonic() if now is None else now
        last=getattr(self,'last_focus_tick',None)
        if frame:
            self.last_focus_tick=now
        if not game_window_foreground(self.hwnd):
            self.suspend()
            return False
        if last is not None and now-last>FRAME_GAP:
            self.suspend()
        if self.focus_state=='active':
            return True
        if not frame:
            return False
        if self.focus_state=='away':
            self.focus_state='settling'
            self.focus_since=now
        self.focus_frames+=1
        if self.focus_frames<2 or now-self.focus_since<FOCUS_SETTLE:
            return False
        if not (movie_ready() if callable(movie_ready) else movie_ready):
            return False
        try:
            movie=self.movie
            if movie is None:
                return False
            sw=movie.GetVariableNumber("Stage.width") or self.sw
            sh=movie.GetVariableNumber("Stage.height") or self.sh
            self.sw,self.sh=sw,sh
            self.aspect=viewport_aspect(movie,sw/sh,self.hwnd)
            if not self.render():
                self.focus_since=now
                return False
            movie.bIsUsingFlashMouse=True
        except (AttributeError,RuntimeError,ValueError,TypeError):
            self.focus_since=now
            return False
        self.cancel_input()
        self.focus_state='active'
        return True

    def dispose(self):
        try:
            if self.hwnd and (self.focus_state!='active' or not game_window_foreground(self.hwnd)):
                # Native OnClose disposes the timeline; stale clips aren't safe.
                self.suspend()
                self._view_name=None
            else:
                self.hide()
        finally:
            if (movie:=self.movie) is not None:
                movie.bIsUsingFlashMouse=self.previous_flash_mouse

    @property
    def slot(self): return self.slots[self.slot_idx][0]

    def reload(self):
        self.row_press=self.last_row_click=None
        self._comparison=None
        self.rows,self.current=self.rows_for(self.key,self.slot)
        self.choice.index=None
        self.status=""
        self.render()

    @staticmethod
    def remove_clip(clip):
        if clip is not None:
            try:
                clip.SetVisible(False)
                as_call(clip,"removeMovieClip")
            except (AttributeError,RuntimeError,ValueError,TypeError):
                pass  # The native movie may already be closing.

    def hide(self):
        self.brand_jobs=[]
        self._retry_after=None
        if self._view_name is not None:
            root=self.root
            if root is not None:
                self.remove_clip(root.GetObject(PANEL_NAME))
        self._view_name=None

    @property
    def redraw_pending(self):
        return getattr(self,'_retry_after',None) is not None

    def retry_render(self,now=None):
        if self.redraw_pending and (monotonic() if now is None else now)>=self._retry_after:
            self.render()

    def finish_branding(self, now=None):
        if not self.brand_jobs:
            return
        if now is None:
            now=monotonic()
        view=self.clip
        surface=view.GetObject("controls") if view is not None else None
        retry=[]
        if surface is not None:
            for job in self.brand_jobs:
                carrier_name,label_name,name,region,tint=job
                carrier=surface.GetObject(carrier_name)
                logo=carrier.GetObject("manufacturer") if carrier is not None else None
                label=surface.GetObject(label_name)
                if logo is None or label is None:
                    continue
                result=set_stock_logo(logo,name,region,tint)
                if result is True:
                    label.SetVisible(False)
                elif result is None and now<self.brand_deadline:
                    retry.append(job)
        self.brand_jobs=retry

    def render(self):
        # InspectItem and the game can invalidate GFx wrappers without a focus
        # event. Resolve the timeline after preview and never reuse a wrapper
        # from a previous redraw or tick. Build the new view before removing old.
        lay=layout(self.sw,self.sh,self.aspect,len(self.rows),len(self.slots))
        c=panel=None
        created=False
        try:
            root=self.root
            if root is None:
                raise RuntimeError("Inspection timeline not ready")
            panel=root.GetObject(PANEL_NAME)
            if panel is None:
                panel=root.CreateEmptyMovieClip(PANEL_NAME,PANEL_DEPTH)
                if panel is None:
                    raise RuntimeError("Could not create the weapon editor panel")
                created=True
            self._view_seq+=1
            name=f"view{self._view_seq}"
            c=panel.CreateEmptyMovieClip(name,self._view_seq)
            if c is None:
                raise RuntimeError("Could not draw the current workshop tab")
            c.SetVisible(False)
            c.SetPosition(lay.x,lay.y)
            jobs=self._draw_contents(c,lay)
            c.SetVisible(True)
        except (AttributeError,RuntimeError,ValueError,TypeError):
            self.remove_clip(c)
            if self._view_name is None:
                if created:
                    self.remove_clip(panel)
                raise
            self.brand_jobs=[]
            self._retry_after=monotonic()+.10
            return False
        old_name=self._view_name
        self._view_name,self.layout=name,lay
        self.brand_jobs=jobs
        self.brand_deadline=monotonic()+.4
        self._retry_after=None
        if old_name is not None:
            self.remove_clip(panel.GetObject(old_name))
        return True

    def _draw_contents(self,c,lay):
        background=c.CreateEmptyMovieClip("background",1)
        if not stock_frame(background,lay):
            bevel(background,0,0,lay.w,lay.h,0x202F46,0x80B4CD,16)
        # A native frame is a child clip: draw controls above it, not on the parent timeline.
        surface=c.CreateEmptyMovieClip("controls",2)
        graphics=surface.CreateEmptyMovieClip("graphics",1)
        jobs=[]
        depth=2
        def txt(text,x,y,w,size,color=WHITE):
            nonlocal depth
            depth+=1
            n=f"l{depth}"
            as_call(surface,"createTextField",n,depth,x,y,w,size+11)
            o=surface.GetObject(n)
            if o is None:
                raise RuntimeError("Could not draw weapon editor text")
            o.SetBool("selectable",False); o.SetBool("html",True)
            face=ui_font()
            if face=='_sans':
                o.SetBool("embedFonts",False)
            def set_text(px):
                o.SetString("htmlText",f'<font face="{escape(face,quote=True)}" size="{px}" color="#{color:06x}">{escape(text)}</font>')
            set_text(size)
            real=o.GetFloat("textWidth")
            if real > w-6:
                set_text(max(11,int(size*(w-6)/real)))
            return n
        def tile(b,fill,stroke): bevel(graphics,b.x,b.y,b.w,b.h,fill,stroke)
        txt(tr("title").upper(),22,15,lay.w-71,22,CYAN)
        txt(str(self.shortcut),lay.w-55,17,30,17,MUTED)
        for i,(b,(_,name)) in enumerate(zip(lay.tabs,self.slots)):
            active=i==self.slot_idx
            tile(b,0x365E77 if active else 0x22374C,0x96DAEA if active else 0x567D95)
            txt(name,b.x+6,b.y+4,b.w-10,18,CYAN if active else MUTED)
        wishes=self.wished_rows(self.slot) if getattr(self,'wished_rows',None) else ()
        for i,(b,(part,state)) in enumerate(zip(lay.rows,self.rows)):
            active=i==self.choice.index
            tile(b,0x345B73 if active else 0x1C2F46 if i%2==0 else 0x1A2B41,
                 0x9BDEE9 if active else 0x456782)
            tag,tint=tr("state."+state).upper(),STATUS[state]
            if state == 'locked' and part.casefold() in wishes:
                tag,tint='* '+tag,0xFF78CF
            tw=min(110,b.w*.44)
            base=b.y+max(0,(b.h-22)/2)
            maker=brand_for(part)
            caption=self.label(part)
            shift=0
            frame, short=element_badge(part)
            if frame:
                depth+=1
                icon=stock_piece(surface,f"nativeElement{i}",depth,"elementalIcon")
                extent=min(20,b.h-3)
                if icon and set_stock_element(icon,frame,(b.x+8,b.y+(b.h-extent)/2,extent,extent)):
                    caption,shift=icon_caption(part,short),extent+4
                elif tint_element:=element_color(part):
                    bevel(graphics,b.x+9,base+7,9,10,tint_element,tint_element,2)
                    shift=14
            label=txt(caption,b.x+9+shift,base,b.w-tw-12-shift,18,WHITE if active or state!="locked" else MUTED)
            if maker and not frame and caption==brand_name(maker):
                depth+=1
                carrier=f"nativeBrand{depth}"
                if stock_piece(surface,carrier,depth,"manufacturer") is not None:
                    jobs.append((carrier,label,maker,logo_region(b,tw),
                                           0xA4E8F3 if active or state!="locked" else 0x8BADC1))
            txt(tag,b.x+b.w-tw-2,base+1,tw,15,tint)
        rectangle(graphics,18,lay.footer_y,lay.w-36,1,0x62849C)
        read_only=getattr(self,'read_only',False)
        status=self.status or (tr('public.notice') if read_only else '')
        if status:
            txt(status,19,lay.footer_y+8,lay.w-38,17,MUTED)
        on=self.installable() is not None
        b=lay.install
        tile(b,0x2B5069 if on else 0x24374D,0x86BCCE if on else 0x526F84)
        txt(tr('public.preview' if read_only else 'install'),b.x+8,b.y+4,b.w-12,19,CYAN if on else MUTED)
        if getattr(self,'wished_rows',None):
            x=b.x+b.w+8
            txt(tr('wish.shortcut'),x,b.y+4,lay.w-x-18,15,MUTED)
        txt(tr('public.hint' if read_only else 'hint'),21,lay.h-38,lay.w-42,14,MUTED)
        return jobs

    def pick(self,index):
        part=self.choice.choose(self.rows,index)
        self.preview(self.key,self.slot,part,self.current)
        self.status=""
        self.render()

    def installable(self):
        return None if getattr(self,'read_only',False) else self.choice.installable(self.rows)

    def apply_choice(self):
        part=self.installable()
        if part is not None:
            self.key=self.apply(self.key,self.slot,part,self.current)
            self.reload()

    def switch(self,index):
        if index==self.slot_idx: return
        self.preview(self.key,self.slot,None,self.current)
        self.slot_idx=index
        self.reload()

    def pointer(self):
        if self.hwnd:
            sample=client_cursor(self.hwnd)
            if sample is None:
                return None
            x,y,w,h=sample
            if not (0<=x<w and 0<=y<h):
                return None
            # This native inspection movie uses Stage.scaleMode == "exactFit".
            # Do not include the title bar or window borders in the conversion.
            return x*self.sw/w,y*self.sh/h
        root=self.root
        return tuple(root.GetFloat(f"_{axis}mouse") for axis in ('x','y')) if root is not None else None

    def mouse_event(self, event):
        if event not in (0,1,3):
            return self.left_pressed
        if event==1 and not self.left_pressed:
            return False
        point=self.pointer()
        hit=None if point is None else self.layout.hit(*point)
        if event==1:
            self.left_pressed=False
            press,self.row_press=self.row_press,None
            if press is None:
                return True
            action,index,key,slot,row=press
            if (hit!=(action,index) or self.key!=key or self.slot!=slot or
                    (action=="row" and (index>=len(self.rows) or self.rows[index]!=row))):
                self.last_row_click=None
                return True
            if action=="slot":
                self.switch(index)
            elif action=="install":
                self.apply_choice()
            else:
                now=monotonic()
                previous=self.last_row_click
                if (previous is not None and previous[0]==press and
                        0<=now-previous[1]<=DOUBLE_CLICK_SECONDS and self.choice.index==index and
                        self.installable() is not None):
                    self.last_row_click=None
                    self.apply_choice()
                else:
                    self.last_row_click=None
                    self.pick(index)
                    if self.installable() is not None:
                        self.last_row_click=(press,now)
            return True
        # A fresh press (including IE_DoubleClick) supersedes a capture whose
        # release was lost to the viewport. Never promote it to a double click.
        if self.left_pressed:
            self.last_row_click=None
        self.row_press=None
        self.left_pressed=point is not None and self.layout.contains(*point)
        if not self.left_pressed:
            self.last_row_click=None
            return False
        if hit:
            action,index=hit
            row=self.rows[index] if action=="row" else None
            self.row_press=(action,index,self.key,self.slot,row)
        if not hit or hit[0]!="row":
            self.last_row_click=None
        # Commit tabs/buttons only on release: replacing a captured native
        # clip on mouse-down can strand the sequence before its mouse-up.
        return True

    def key_event(self, name, event):
        name=name.casefold()
        if name in EDITOR_KEYS and (not self.sync_focus() or self.redraw_pending):
            # layout still belongs to the old visible tab; never execute its
            # coordinates using pending rows from the new tab.
            self.cancel_input()
            return True
        if name=="leftmousebutton":
            return self.mouse_event(event)
        if event not in (0,2): return False
        if name in ("up","down","left","right","enter","return","backspace"):
            self.row_press=self.last_row_click=None
        if name in ("up","down") and self.rows:
            idx=self.choice.index; d=1 if name=="down" else -1
            nxt=0 if idx is None else max(0,min(len(self.rows)-1,idx+d))
            if idx!=nxt: self.pick(nxt)
        elif name in ("left","right"):
            self.switch(max(0,min(len(self.slots)-1,self.slot_idx+(1 if name=="right" else -1))))
        elif name in ("enter","return"):
            if event==0: self.apply_choice()
        elif name=="backspace":
            self.preview(self.key,self.slot,None,self.current)
            self.reload()
        else: return False
        return True
