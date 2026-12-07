"""One stock pickup request; mark only the matching item in the local backpack."""
from dataclasses import dataclass
from time import monotonic

from mods_base import ObjectFlags, get_ordered_mod_list, get_pc, hook
import unrealsdk
from unrealsdk import construct_object, find_enum, find_object, logging, make_struct
from unrealsdk.hooks import Block, Type
from unrealsdk.unreal import WeakPointer

from . import bulk, i18n
from .shop_logic import GEAR

RECEIPT_SECONDS = 2.5
# The stock reticle must already target the pickup. This additional cap is
# never based on the configurable (much larger) solo batch radius.
MAX_SEEN_DISTANCE = 400
ICON_PACKAGE = 'GD_InteractionIcons.Default'
HINT_ICON = 'Icon_ShopAndLootTrashPickup'


@dataclass(frozen=True)
class Request:
    anchor: tuple
    uid: int
    kind: str
    deadline: float


_pending: Request | None = None
_hint_icon = None
_hint_warned = False


def reset():
    global _pending
    _pending = None


def _session(pc):
    if not pc or not pc.IsLocalPlayerController():
        return None
    pawn, world = pc.Pawn, pc.WorldInfo
    if not pawn or pawn.Class.Name != 'WillowPlayerPawn' or not world:
        return None
    mode = int(world.NetMode)
    if (mode, int(pc.Role)) not in ((0, 3), (2, 3), (3, 2)):
        return None
    inv = pc.GetPawnInventoryManager()
    if not inv:
        return None
    gri = world.GRI
    roster = tuple(gri.PRIArray) if gri else ()
    pri = pc.PlayerReplicationInfo
    if mode and (not gri or not pri or pri not in roster or not all(roster) or (mode == 3 and len(roster) < 2)):
        return None
    anchor = (mode, pc._get_address(), pawn._get_address(), world._get_address(), inv._get_address(),
              gri._get_address() if gri else None, tuple(sorted(p._get_address() for p in roster if p)))
    return inv, anchor


def _gear_kind(item):
    if not item or getattr(item, 'bDeleteMe', False) or item.Class.Name not in GEAR:
        return None
    kind = str(item.Class.Name)
    if int(item.GetMark()) == 2 or (kind == 'WillowWeapon' and item.IsMissionWeapon()):
        return None
    return kind


def _legacy_enabled():
    return any(m.name == 'PickupAsTrash' and m.is_enabled for m in get_ordered_mod_list())


def _seen_drop(pc):
    seen = pc.CurrentSeenPickupable
    return getattr(seen, 'ObjectPointer', seen)


def _offer(pc, inv, drop):
    if (not drop or getattr(drop, 'bDeleteMe', False) or drop.WorldInfo != pc.WorldInfo
            or not drop.bPickupable or drop.bIsMissionItem or drop.bIsMissionDirector
            or bulk.dist_sq(pc.Pawn.Location, drop.Location) > MAX_SEEN_DISTANCE**2):
        return None
    item = drop.Inventory
    kind = _gear_kind(item)
    if not kind:
        return None
    ident = bulk.uid(item)
    if not ident or ident in bulk.occupied(pc, inv) or not inv.HasRoomInInventoryFor(drop):
        return None
    return ident, kind


def _icon(pc):
    global _hint_icon
    icon = _hint_icon() if _hint_icon else None
    if not icon:
        try:
            icon = find_object('InteractionIconDefinition', f'{ICON_PACKAGE}.{HINT_ICON}')
        except ValueError:
            base = find_object('InteractionIconDefinition', f'{ICON_PACKAGE}.Icon_DefaultUse')
            icon = construct_object(cls=base.Class, outer=base.Outer, name=HINT_ICON,
                                    flags=ObjectFlags.KEEP_ALIVE, template_obj=base)
        icon.Icon = find_enum('EInteractionIcons').INTERACTION_ICON_PickUp
        icon.Action = 'UseSecondary'
        _hint_icon = WeakPointer(icon)
    code = i18n.engine_language(unrealsdk, pc)
    text = i18n.flash(i18n.text('pickup.hint', code), code)
    if icon.Text != text:
        icon.Text = text
    return make_struct('InteractionIconWithOverrides', IconDef=icon)


@hook('WillowGame.WillowPlayerController:SawPickupable', Type.POST)
def pickup_hint(pc, _args, _ret, _func):
    global _hint_warned
    try:
        if pc != get_pc(possibly_loading=True) or not bulk.gameplay(pc, chest_only=True) or _legacy_enabled():
            return
        session = _session(pc)
        if session and bulk.secondary_key(pc) and _offer(pc, session[0], _seen_drop(pc)):
            # Use the stock secondary slot so the game supplies the actual binding.
            secondary = find_enum('EUsabilityType').UT_Secondary
            pc.GetHUDMovie().ShowToolTip(_icon(pc), secondary)
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        if not _hint_warned:
            _hint_warned = True
            logging.warning(f'[PickupAsTrash] Pickup tooltip unavailable: {exc}')


def _settle(pc, now):
    if _pending is None:
        return
    request = _pending
    if now >= request.deadline:
        reset()
        return
    session = _session(pc)
    if not session or session[1] != request.anchor:
        reset()
        return
    inv = session[0]
    received = [obj for obj in bulk.backpack(inv) if bulk.uid(obj) == request.uid]
    if not received:
        return
    reset()
    if len(received) != 1:
        return
    item = received[0]
    if not item.bReadied and item != pc.Pawn.Weapon and _gear_kind(item) == request.kind:
        item.SetMark(bulk.TRASH)


@hook('WillowGame.WillowPlayerController:PerformedSecondaryUseAction', Type.PRE)
def pickup_one(pc, _args, _ret, _func):
    global _pending
    if pc != get_pc(possibly_loading=True) or not bulk.gameplay(pc, chest_only=True):
        return
    # Do not let two mods send requests for the same key. The standalone mod
    # does not require the legacy one; disable the legacy one to use this path.
    if _legacy_enabled():
        reset()
        return
    try:
        now = monotonic()
        _settle(pc, now)
        session = _session(pc)
        if not session:
            return
        inv, anchor = session
        drop = _seen_drop(pc)
        offer = _offer(pc, inv, drop)
        if not offer:
            return
        ident, kind = offer
        if _pending is not None:
            if _pending.uid == ident:
                return Block
            return
        _pending = Request(anchor, ident, kind, now + RECEIPT_SECONDS)
        if anchor[0] == 3:
            pc.ServerPickupSpecific(drop)
        else:
            pc.PickupPickupable(drop, False)
        _settle(pc, monotonic())
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        reset()
        logging.warning(f'[PickupAsTrash] Single pickup did not finish: {type(exc).__name__}')
        return
    return Block


@hook('WillowGame.WillowGameViewportClient:Tick', Type.POST)
def pickup_tick(_viewport, _args, _ret, _func):
    if _pending is None:
        return
    try:
        _settle(get_pc(possibly_loading=True), monotonic())
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        reset()
        logging.warning(f'[PickupAsTrash] Single pickup was not confirmed: {type(exc).__name__}')
