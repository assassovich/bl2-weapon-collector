"""Per-map native loot feedback for wished-for components; never changes the drop."""
from dataclasses import dataclass
from html import escape
from time import monotonic

from .i18n import tr, ui_font
from .loot_audio import LootAudio
from .loot_wishlist import LootSignature, classify, visible_rarity
from .part_names import label
from .rules import is_solo, salvageable


INTERVAL = .35
MAX_MARKS = 32
BEAM_HEIGHT_MULTIPLIER = 2.0
ERRORS = (AttributeError, RuntimeError, TypeError, ValueError, OSError)
BADGE = 'wcLootHint'


def xyz(v):
    return (v.X, v.Y, v.Z)


@dataclass
class Signal:
    pickup: object
    marker: object = None
    beam: object = None
    original_scale: tuple = ()


class LootAlerts:
    def __init__(self, sdk, weak, runtime, catalog, wishlist, notify):
        self.sdk, self.weak, self.rt = sdk, weak, runtime
        self.catalog, self.wishlist, self.notify = catalog, wishlist, notify
        self.signals = {}
        self._world = None
        self._next_tick = 0.
        self._next_sound = 0.
        self._pending_alerts = {}
        self._warned = set()
        self._last_scan = frozenset()
        self._matches = {}
        self._cached_wishes = None
        self._cached_known = None
        self._empty_scan = False
        self._markers = {}
        self._free_markers = []
        self.sound_enabled = lambda: True
        self.audio = LootAudio(self.warn)

    def warn(self, subsystem, err):
        if subsystem not in self._warned:
            self._warned.add(subsystem)
            self.sdk.logging.warning(f'[Weapon Collector: loot] {subsystem}: {err!r}')

    def vector(self, data):
        return self.sdk.make_struct('Vector', X=data[0], Y=data[1], Z=data[2])

    def signature(self, item, wishes=None):
        if not item or not self.rt.slots_for(item):
            return None
        model = self.rt.scope(item)
        if not model or (wishes is not None and model.casefold() not in wishes) or self.rt.protected(item):
            return None
        rarity = int(item.GetRarityLevel())
        tier = visible_rarity(rarity)
        if wishes is not None and tier not in wishes[model.casefold()]:
            return None
        installed = self.rt.active_parts(item)
        if wishes is not None:
            keys = wishes[model.casefold()][tier]
            if not any((slot, part.casefold()) in keys for slot, part in installed.items() if part):
                return None
        if int(item.GetMark()) == 2 or not item.CanInventoryBeDroppedByOwner():
            return None
        native = {s: self.rt.options_for(item,s) for s in installed if installed[s]}
        return LootSignature(model, rarity, tuple(salvageable(installed,native)))

    def _index(self, wishes):
        index = {}
        for model, rarity, slot, part in wishes:
            index.setdefault(model,{}).setdefault(rarity,set()).add((slot,part))
        return index

    def _restore_beam(self, sig):
        if sig.beam is None:
            return
        particle = sig.beam()
        # A pickup can be destroyed, or replace its own native beam after landing.
        # Do not touch the previous component unless it's still the pickup's live one.
        pickup = sig.pickup()
        if pickup and particle and not pickup.bDeleteMe and pickup.PickupParticleComponent == particle:
            particle.SetScale3D(self.vector(sig.original_scale))

        sig.beam = None

    def _apply_beam(self, pickup, sig):
        ps = pickup.PickupParticleComponent
        if not ps or (sig.beam is not None and sig.beam() == ps):
            return
        sig.original_scale = x, y, z = xyz(ps.Scale3D)
        sig.beam = self.weak(ps)
        ps.SetScale3D(self.vector((x, y, z * BEAM_HEIGHT_MULTIPLIER)))

    def _marker(self, pc, pickup, match):
        world = pc.WorldInfo
        marker, definition = None,None
        while self._free_markers and marker is None:
            spawned, defptr = self._free_markers.pop()
            marker,definition = spawned(),defptr()
            if not marker or marker.bDeleteMe or not definition:
                marker,definition=None,None
        if marker is None:
            pop = next((x for x in self.sdk.find_all('WillowPopulationMaster',False) if x.GetWorldInfo() == world),None)
            if pop is None:
                return None
            definition = self.sdk.construct_object('InteractiveObjectDefinition',world)
            marker = pop.SpawnPopulationControlledActor(definition.InteractiveObjectClass,None,'',pickup.Location,
                                                         pickup.Rotation,None,True,False)
            if marker is None:
                return None
            marker.SetGameStage(1)
            marker.SetExpLevel(1)
            marker.InitializeFromDefinition(definition,False)
            self._markers[marker._get_address()] = (self.weak(marker), self.weak(definition))
        definition.StatusMenuMapInfoBoxHeader = tr('wish.title')
        definition.StatusMenuMapInfoBoxDescription = str(pickup.Inventory.GetShortHumanReadableName()) + '\\n' + ', '.join(label(part) for _,part in match.wanted)
        marker.SetLocation(pickup.Location)
        marker.SetCollision(False,False,False)
        marker.SetCompassIcon(15)
        return self.weak(marker)

    def filter_map(self, map_object):
        # UE3 may retain an inactive interactive actor until its streamed level
        # unloads. Filter only our own hidden markers, never player waypoints.
        if not self._free_markers:
            return
        hidden={obj._get_address() for ref,_ in self._free_markers if (obj:=ref()) is not None}
        if not hidden:
            return
        kept=[]
        rows=map_object.MapObjects
        for row in rows:
            actor=row.ClientInteractiveObject
            if actor is None or actor._get_address() not in hidden:
                kept.append(row)
        if len(kept)!=len(rows):
            map_object.MapObjects=kept

    def _drop_signal(self,address):
        self._pending_alerts.pop(address, None)
        sig = self.signals.pop(address,None)
        if sig is None:return
        try:self._restore_beam(sig)
        except ERRORS as exc:self.warn('restore beam',exc)
        try:
            if sig.marker is not None and (marker:=sig.marker()) is not None and not marker.bDeleteMe:
                marker.SetCompassIcon(0)
                marker.SetCollision(False,False,False)
                if marker_row:=self._markers.get(marker._get_address()):
                    self._free_markers.append(marker_row)
                for ui in self.sdk.find_all('StatusMenuMapGFxObject',False):
                    if ui._path_name().startswith('Transient.'):
                        self.filter_map(ui)
        except ERRORS as exc:self.warn('remove marker',exc)

    def remove(self,pickup):
        addr=pickup._get_address()
        self._drop_signal(addr)
        self._matches.pop(addr,None)

    def clear(self):
        for address in tuple(self.signals):self._drop_signal(address)
        self._world = None
        self._next_sound = 0.
        self._last_scan = frozenset()
        self._matches.clear()
        self._empty_scan = False

    @staticmethod
    def solo_player(pc):
        if not pc or not pc.Pawn or pc.Pawn.Class.Name!='WillowPlayerPawn':return False
        w = pc.WorldInfo
        public = getattr(pc,'IsInPublicOnlineGame',None)
        return bool(w and w.GRI and is_solo(int(w.NetMode),len(w.GRI.PRIArray)) and not (public and public()))

    @staticmethod
    def network_player(pc):
        if not pc or not pc.Pawn or pc.Pawn.Class.Name!='WillowPlayerPawn':return False
        w = pc.WorldInfo
        return bool(w and w.GRI and int(w.NetMode) in (2,3) and pc.IsLocalPlayerController())

    def scan(self, pc, now=None):
        now = monotonic() if now is None else now
        if now < self._next_tick:return
        self._next_tick = now + INTERVAL
        self.audio.poll()
        solo = self.solo_player(pc)
        if not solo and not self.network_player(pc):
            if self._world is not None:self.clear()
            return
        world = pc.WorldInfo
        world_id = (world._get_address(),str(world.GetStreamingPersistentMapName()),solo)
        if self._world != world_id:
            self.clear()
            self._free_markers=[row for row in self._free_markers if row[0]() is not None and row[1]() is not None]
            self._markers={o._get_address():row for row in self._free_markers if (o:=row[0]()) is not None}
            self._world = world_id
        wishes, known = self.wishlist.read(), self.catalog.read()
        changed = wishes != self._cached_wishes or known != self._cached_known
        if changed:
            self._matches.clear()
            self._cached_wishes,self._cached_known = wishes,known
        if not wishes:
            if not self._empty_scan:
                for address in tuple(self.signals):self._drop_signal(address)
                self._empty_scan = True
            return
        self._empty_scan = False
        index = self._index(wishes)
        live = set()
        for pickup in pc.GetWillowGlobals().PickupList:
            if not pickup or pickup.bDeleteMe or not pickup.Inventory:continue
            addr = pickup._get_address()
            item = pickup.Inventory
            uid = item._get_address()
            live.add(addr)
            if (previous:=self._matches.get(addr)) is None or previous[0] != uid:
                if previous is not None:self._drop_signal(addr)
                try:
                    sig = self.signature(item,index)
                    match = classify(sig,wishes,known) if sig is not None else None
                except ERRORS as exc:
                    self.warn('match',exc)
                    continue
                self._matches[addr] = (uid,match)
            else:match = previous[1]
            if match is None or not match.wanted:
                self._drop_signal(addr)
                continue
            if (active:=self.signals.get(addr)) is None:
                if len(self.signals)>=MAX_MARKS:continue
                active = self.signals[addr] = Signal(self.weak(pickup))
                self._pending_alerts[addr] = match.wanted[0][1]
                # Spawning a map actor on a listen server is not local feedback.
                if solo:
                    try:active.marker = self._marker(pc,pickup,match)
                    except ERRORS as exc:self.warn('map marker',exc)
            elif addr in self._pending_alerts:
                self._pending_alerts[addr] = match.wanted[0][1]
            try:
                self._apply_beam(pickup,active)
                if active.marker is not None and (marker:=active.marker()) is not None:
                    if xyz(marker.Location)!=xyz(pickup.Location):marker.SetLocation(pickup.Location)
            except ERRORS as exc:self.warn('update signal',exc)
        for addr in self._last_scan - live:
            self._drop_signal(addr)
            self._matches.pop(addr,None)
        self._last_scan=frozenset(live)
        if self._pending_alerts and now >= self._next_sound:
            part = self._pending_alerts.pop(next(iter(self._pending_alerts)))
            self._next_sound = now + 1.8
            try:
                if self.sound_enabled():
                    if solo:self.audio.play(pc)
                    else:self.audio.play_coin()
            except ERRORS as exc:self.warn('audio',exc)
            try:
                self.notify(tr('wish.title'),tr('wish.found',part=label(part)),3.0)
            except ERRORS as exc:self.warn('notification',exc)

    def annotate(self, pc, hud, pickup):
        # Ground pickups use a separate rendered movie, not the inventory's
        # ItemCardGFxObject. Never touch its original name or stats fields.
        solo = self.solo_player(pc)
        if (not solo and not self.network_player(pc)) or hud!=pc.myHUD:return
        movie=hud.PickupItemCard
        if not movie or movie.Class.Name!='ItemPickupGFxMovie':return
        root=movie.GetVariableObject('_root')
        if not root:return
        badge=root.GetObject(BADGE)
        sig=self.signature(pickup.Inventory) if pickup and not pickup.bDeleteMe else None
        match=classify(sig,self.wishlist.read(),self.catalog.read()) if sig else None
        if not match or not match.new or (not solo and not match.wanted):
            if badge:badge.SetVisible(False)
            return
        if not badge:
            from .visual_ui import as_call
            width=movie.GetVariableNumber('Stage.width')
            height=movie.GetVariableNumber('Stage.height')
            if width<80 or height<40:return
            as_call(root,'createTextField',BADGE,42773,8,height-24,width-16,22)
            badge=root.GetObject(BADGE)
            if not badge:return
            badge.SetBool('selectable',False)
            badge.SetBool('html',True)
            badge.SetBool('background',True)
            badge.SetFloat('backgroundColor',0x1B263B)
        text=tr('wish.new',count=len(match.new))
        if match.wanted:
            text=tr('wish.found',part=label(match.wanted[0][1]))+' · '+text
        face=ui_font()
        badge.SetBool('embedFonts',face!='_sans')
        color='#ff78cf' if match.wanted else '#8fddea'
        badge.SetString('htmlText',f'<font face="{escape(face,quote=True)}" size="14" color="{color}">{escape(text)}</font>')
        badge.SetVisible(True)
