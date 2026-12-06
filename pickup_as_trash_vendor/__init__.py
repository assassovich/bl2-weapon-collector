"""Store and batch add-on for Tominator's original PickupAsTrash."""
from mods_base import Game, ModType, build_mod, get_ordered_mod_list, get_pc, hook
import unrealsdk
from unrealsdk import logging
from unrealsdk.hooks import Block, Type, prevent_hooking_direct_calls

from . import bulk, i18n
from .shop_logic import GEAR, Item, Purchase, can_route, with_purchase_hint

TAG = "[PickupAsTrash Vendor]"
_current = None


def _enabled():
    return any(m.name == "PickupAsTrash" and m.is_enabled for m in get_ordered_mod_list())


def _snapshot(inv):
    return [(Item(int(x.DefinitionData.UniqueId), str(x.Class.Name), bool(x.bReadied)), x)
            for x in inv.Backpack if x and x.Class.Name in GEAR]


def _equipped_ids(inv):
    found = set()
    item = inv.InventoryChain
    while item:
        if item.Class.Name in GEAR:
            found.add(int(item.DefinitionData.UniqueId))
        item = item.Inventory
    return found


@hook("WillowGame.WillowVendingMachine:PlayerBuyItem", Type.PRE)
def native_buy(_vendor, args, _ret, _func):
    active = _current
    if active is None:
        return
    tx, selection, _ = active
    if args.WPC == tx.owner and args.Item == selection and int(args.Quantity) == 1:
        _current_window[0] += 1
    else:
        _current_window[0] = -100


@hook("WillowGame.WillowPlayerController:PurchaseWasMade", Type.PRE)
def receipt(controller, args, _ret, _func):
    active = _current
    if active is not None and _current_window[0] == 1:
        active[0].receipt(controller, int(args.CurrencyType), int(args.Price))


_current_window = [0]


def _offer(movie, owner):
    if not bulk.solo(owner) or movie.OwnerInventoryPawn != owner.Pawn or not _enabled():
        return None
    shop_mode = movie.GetCurrentShopMode(0, 0)[1]
    selected = movie.GetSelectedThing()
    if selected and can_route(int(shop_mode), int(movie.ShopType), str(selected.Class.Name), movie.IsCurrentSelectionBuyBack()):
        return selected
    return None


def _route(movie, controller_id, owner):
    global _current
    selected = _offer(movie, owner)
    if not selected or controller_id != int(owner.GetMyControllerId()):
        return False
    inv = owner.GetPawnInventoryManager()
    pri = owner.PlayerReplicationInfo
    if inv is None or pri is None:
        return False
    item = Item(int(selected.DefinitionData.UniqueId), str(selected.Class.Name), False)
    currency = int(movie.GetCurrencyTypeForInventory(selected))
    old = {ident.uid for ident, _ in _snapshot(inv)} | _equipped_ids(inv)
    tx = Purchase(owner, item, currency, int(pri.GetCurrencyOnHand(currency)), old)
    _current = tx, selected, movie
    _current_window[0] = 0
    try:
        # Same input/transaction as the stock keyboard purchase, including all native checks.
        movie.MainInputKey(controller_id, "Enter", 0)
        rows = _snapshot(inv)
        hit = tx.match(int(pri.GetCurrencyOnHand(currency)), [i for i, _ in rows])
        if _current_window[0] == 1 and hit is not None and hit.uid not in _equipped_ids(inv):
            bought = next(x for i, x in rows if i == hit)
            bought.SetMark(0)  # PM_Trash
            if int(bought.GetMark()) != 0:
                logging.warning(f"{TAG} Item {hit.uid} was bought, but its trash mark was not set")
        elif tx.price:
            logging.warning(f"{TAG} Purchase received without a unique new backpack item: {item.uid}")
    finally:
        _current = None
        _current_window[0] = 0
    return True


@hook("WillowGame.VendingMachineExGFxMovie:MainInputKey", Type.PRE)
def input_key(movie, args, _ret, _func):
    if int(args.uevent) != 0 or _current is not None:
        return
    owner = get_pc(possibly_loading=True)
    if (owner and str(args.ukey).casefold() == bulk.secondary_key(owner).casefold()
            and _route(movie, int(args.ControllerId), owner)):
        return Block, True


@hook('WillowGame.TwoPanelInterfaceGFxObject:SetTooltipText', Type.PRE)
def purchase_hint(panel, args, _ret, _func):
    movie = panel.ParentMovie
    if not movie or movie.Class.Name != 'VendingMachineExGFxMovie':
        return
    owner = get_pc(possibly_loading=True)
    if not _offer(movie, owner) or owner.PlayerInput.bUsingGamepad:
        return
    key = bulk.secondary_key(owner)
    text = str(args.TooltipsText)
    if not key or not text:
        return
    code = i18n.engine_language(unrealsdk, owner)
    label = i18n.flash(i18n.text('buy.hint', code), code)
    enhanced = with_purchase_hint(text, key, label)
    if enhanced != text:
        with prevent_hooking_direct_calls():
            panel.SetTooltipText(enhanced)
        return Block


def apply_locale(code):
    mod.name = i18n.text('mod.name', code)
    mod.description = i18n.text('mod.description', code)
    for option, prefix in ((bulk.RADIUS, 'radius'), (bulk.SALVAGE, 'salvage')):
        option.display_name = option.description_title = i18n.text(prefix+'.name', code)
        option.description = i18n.text(prefix+'.tip', code)
    bulk.SALVAGE.true_text = i18n.text('on', code)
    bulk.SALVAGE.false_text = i18n.text('off', code)


@hook('WillowGame.FrontendGFxMovie:Start', Type.POST_UNCONDITIONAL, immediately_enable=True)
def refresh_locale(_movie, _args, _ret, _func):
    apply_locale(i18n.engine_language(unrealsdk, get_pc(possibly_loading=True)))


_initial = i18n.engine_language(unrealsdk)
mod = build_mod(
    name=i18n.text('mod.name', _initial),
    author="Hermes",
    description=i18n.text('mod.description', _initial),
    supported_games=Game.BL2,
    mod_type=ModType.Standard,
    auto_enable=True,
    options=[bulk.RADIUS, bulk.SALVAGE],
    hooks=[input_key, native_buy, receipt, purchase_hint, bulk.hold_key, bulk.hold_tick],
    on_disable=bulk.reset,
)
apply_locale(_initial)
