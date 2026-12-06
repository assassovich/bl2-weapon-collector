"""Opt-in weapon editing in a two-player, direct private BL2 LAN session."""
from ipaddress import IPv4Address, IPv4Network
import json
import re

from . import runtime as rt
from .i18n import language, tr
from .rules import ACCESSORY_SLOTS, factory_sight

ENABLED_SLOTS = ('Barrel', 'Grip', 'Sight', 'Stock', *ACCESSORY_SLOTS)
_PRIVATE_NETWORKS = tuple(map(IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))


def read_endpoint(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            return None
        conf = json.loads(raw)
        if not isinstance(conf, dict) or conf.get('enabled') is not True:
            return None
        host = conf.get('host')
        match = re.fullmatch(r'([0-9.]{7,15}):([1-9][0-9]{0,4})', host) if isinstance(host, str) else None
        if match is None:
            return None
        addr, port = match[1], int(match[2])
        ip = IPv4Address(addr)
        if port <= 65535 and any(ip in network for network in _PRIVATE_NETWORKS):
            return f'{ip}:{port}'
    except (OSError, ValueError):
        pass
    return None


def is_system_link(pc):
    try:
        from unrealsdk import find_all
        sub, = (x for x in find_all('OnlineSubsystemSteamworks', exact=True)
                if not x.Name.startswith('Default__'))
        settings = sub.GameInterfaceImpl.GetGameSettings('Game')
        return bool(settings and settings.bIsLanMatch and int(pc.GetRestoreNetworkType(settings)) == 1)
    except (ImportError, AttributeError, RuntimeError, ValueError, TypeError):
        return False


def addr(obj):
    return obj._get_address() if hasattr(obj, '_get_address') else id(obj)


def link_error():
    return ValueError('LAN-сессия изменилась. Откройте мастерскую заново.' if language() == 'ru'
                      else 'LAN session changed. Reopen the workshop.')


def objects(pc):
    if not pc or not pc.Pawn or not pc.WorldInfo or pc.Pawn.Class.Name != 'WillowPlayerPawn':
        return None
    inv = pc.GetPawnInventoryManager()
    if not inv or not pc.IsLocalPlayerController():
        return None
    return inv, tuple(addr(x) for x in (pc, pc.WorldInfo, pc.Pawn, inv))


def link(pc, endpoint):
    w = pc.WorldInfo
    if (not endpoint or int(w.NetMode) != 3 or int(pc.Role) != 2 or not w.GRI
            or pc.IsInPublicOnlineGame()):
        return None
    server = str(pc.GetServerNetworkAddress())
    if ':' not in server:
        server += ':7777'
    peers = list(w.GRI.PRIArray)
    if server != endpoint or len(peers) != 2 or not is_system_link(pc):
        return None
    if not all(peers) or pc.PlayerReplicationInfo not in peers:
        return None
    return server, tuple(sorted(addr(x) for x in peers))


class Session:
    def __init__(self, current, endpoint_reader, endpoint, addresses, connection):
        self.current, self.endpoint = current, endpoint
        self.endpoint_reader = endpoint_reader
        self.addresses, self.connection = addresses, connection

    def get(self, *, connected=True):
        pc = self.current()
        found = objects(pc)
        if found is None or found[1] != self.addresses:
            raise link_error()
        if connected and (self.endpoint_reader() != self.endpoint or link(pc, self.endpoint) != self.connection):
            raise link_error()
        return pc, found[0]

    def actor(self, key):
        pc, inv = self.get()
        w = rt.selected(inv, key)
        if not eligible(pc, w):
            raise ValueError(tr('err.protected'))
        return pc, w


def open_session(pc, current, endpoint_reader):
    endpoint = endpoint_reader()
    if not endpoint:
        return None
    found = objects(pc)
    connection = link(pc, endpoint) if found else None
    return Session(current, endpoint_reader, endpoint, found[1], connection) if connection else None


def eligible(pc, w):
    return (bool(slot_order(w)) and not rt.protected(w)
            and not rt.field(w, 'bReadied', False) and rt.field(pc.Pawn, 'Weapon') != w)


def slot_order(w):
    return ENABLED_SLOTS if w.Class.Name == 'WillowWeapon' else rt.slots_for(w)


def preview(session, key, slot, part, expected, catalog):
    pc, inv = session.get()
    w = rt.selected(inv, key)
    if slot not in slot_order(w) or not eligible(pc, w):
        raise ValueError(tr('err.protected'))
    return rt.preview_in_inventory(pc, inv, key, slot, part, expected, catalog,
                                   allow_locked=True, reselect_names=True)


def install(session, key, part, catalog, slot, expected, *, local_preview=False):
    pc, inv = session.get()
    w = rt.selected(inv, key)
    if slot not in slot_order(w) or not eligible(pc, w) or rt.active_parts(w).get(slot) != expected:
        return False
    if int(inv.GetEmptyBackpackSlots()) < 1:
        raise ValueError('Для замены нужна одна свободная ячейка рюкзака.' if language() == 'ru'
                         else 'Leave one backpack slot free to swap a part.')
    old = rt.copy_fields(w.DefinitionData)
    candidate = rt.replacement(w, slot, part, catalog)
    if not candidate:
        return False
    item_class = w.Class.Name
    weapon = item_class == 'WillowWeapon'
    quantity = int(rt.field(w, 'Quantity', 1))
    if weapon:
        # Native client insertion may derive names even after a grip swap.
        candidate = (rt.derive_weapon_names(pc, w, candidate, local_only=True) if local_preview
                     else rt.derive_weapon_names(pc, w, candidate))
    else:
        # Validate a non-replicating instance before touching the local bag.
        clone = rt.fresh_item(pc, w, candidate, True, local_only=True)
        try:
            candidate = rt.copy_fields(clone.DefinitionData)
        finally:
            clone.Destroy()
    old_sig, new_sig = rt.signature(old), rt.signature(candidate)
    mark = int(w.GetMark())
    uid, source = int(old['UniqueId']), addr(w)
    struct = w.DefinitionData._type
    old_data, new_data = (rt.WrappedStruct(struct, **x) for x in (old, candidate))
    if weapon:
        rt.require_valid_weapon(pc, old_data)
        rt.require_valid_weapon(pc, new_data)
    others = None
    touched = False
    added_address = None
    fresh = None

    def item_id(obj):
        data = rt.field(obj, 'DefinitionData')
        n = rt.field(data, 'UniqueId')
        return int(n) if n is not None else None

    def classify(backpack):
        remaining, originals, staged = set(), [], []
        for item in backpack:
            if not item:
                continue
            if item_id(item) != uid:
                remaining.add(addr(item))
                continue
            if (item.Class.Name != item_class or int(item.GetMark()) != mark
                    or (not weapon and int(rt.field(item, 'Quantity', 0)) != quantity)):
                raise RuntimeError('Unexpected item or mark on the target ID')
            sig = rt.signature(rt.copy_fields(item.DefinitionData))
            if sig == old_sig:
                originals.append(item)
            elif sig == new_sig:
                staged.append(item)
            else:
                raise RuntimeError('Unexpected assembly on the target ID')
        return remaining, originals, staged

    def scan(bag):
        remaining, originals, staged = classify(bag.Backpack)
        if remaining != others or len(originals) > 1 or len(staged) > 1:
            raise RuntimeError('Inventory changed or target identity is ambiguous')
        return originals, staged

    def add(bag, data):
        if weapon:
            bag.ClientAddWeaponToBackpack(data, mark, False, 14)
        else:
            bag.ClientAddItemToBackpack(data, quantity, mark, False, 14)
        bag.UpdateBackpackInventoryCount()

    def remove(bag, item):
        bag.RemoveInventoryFromBackpack(item)
        bag.UpdateBackpackInventoryCount()

    def apply():
        nonlocal touched, others, fresh, added_address
        player, bag = session.get()
        current = rt.selected(bag, key)
        if addr(current) != source or not eligible(player, current) or bag.GetEmptyBackpackSlots() < 1:
            return False
        others, originals, staged = classify(bag.Backpack)
        if len(originals) != 1 or addr(originals[0]) != source or staged:
            return False
        touched = True
        add(bag, new_data)
        # Record the unique new address from the exact backpack we just wrote,
        # even if the engine normalized its definition. This only authorizes
        # removing that actor during rollback while the original is intact.
        _, bag = session.get(connected=False)
        additions = [addr(x) for x in bag.Backpack if x and addr(x) != source and addr(x) not in others
                     and item_id(x) == uid and x.Class.Name == item_class]
        if len(additions) == 1:
            added_address = additions[0]
        player, bag = session.get()
        originals, staged = scan(bag)
        if not staged or not originals or addr(originals[0]) != source or not eligible(player, originals[0]):
            raise ValueError(tr('err.replace'))
        if not weapon and (not eligible(player, staged[0]) or not staged[0].ValidateDefinitions()):
            raise ValueError(tr('err.replace'))
        wanted = addr(staged[0])
        remove(bag, originals[0])
        _, bag = session.get()
        originals, staged = scan(bag)
        if originals or not staged or addr(staged[0]) != wanted:
            raise ValueError(tr('err.replace'))
        fresh = staged[0]
        return True

    def restore():
        if not touched:
            return
        # A dropped peer need not prevent cleanup on the exact same local
        # actor. Never touch a replacement pawn, controller, world or backpack.
        _, bag = session.get(connected=False)
        if added_address is not None:
            by_addr = {addr(x):x for x in bag.Backpack if x}
            original, added = by_addr.get(source), by_addr.get(added_address)
            if (original is not None and added is not None and set(by_addr) == others | {source, added_address}
                    and int(original.GetMark()) == mark
                    and rt.signature(rt.copy_fields(original.DefinitionData)) == old_sig):
                remove(bag, added)
                _, bag = session.get(connected=False)
        originals, staged = scan(bag)
        if not originals:
            add(bag, old_data)
            _, bag = session.get(connected=False)
            originals, staged = scan(bag)
        if not originals:
            raise RuntimeError('Original could not be verified; retaining candidate')
        if staged:
            remove(bag, staged[0])
        _, bag = session.get(connected=False)
        originals, staged = scan(bag)
        if not originals or staged:
            raise RuntimeError('LAN rollback could not be verified')

    removed = old_sig[rt.part_field(w, slot)]
    if not removed or (weapon and factory_sight(removed)) or removed not in rt.options_for(w, slot):
        removed = None
    return fresh if catalog.exchange(key[3], slot, removed, apply, restore) else False
