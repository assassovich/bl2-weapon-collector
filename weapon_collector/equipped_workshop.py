"""Edit an equipped item using the game's own backpack-to-slot swap."""
from collections import Counter
from dataclasses import dataclass

from . import lan_workshop as lan, runtime as rt
from .i18n import language, tr
from .rules import factory_sight


def changed():
    return ValueError(tr('err.item_changed'))


def uid(obj):
    return rt.field(rt.field(obj, 'DefinitionData'), 'UniqueId')


def signature(obj):
    data = rt.field(obj, 'DefinitionData')
    if data is None:
        return (obj.Class.Name, lan.addr(obj))
    return (obj.Class.Name, int(obj.GetMark()), int(rt.field(obj, 'Quantity', 1)),
            rt.signature(rt.copy_fields(data)))


def chain(inv, name):
    item = rt.field(inv, name)
    seen = set()
    while item:
        address = lan.addr(item)
        if address in seen or len(seen) >= 128:
            raise changed()
        seen.add(address)
        yield item
        item = item.Inventory


def rows(inv):
    for item in inv.Backpack:
        if item:
            yield None, item
    for item in chain(inv, 'InventoryChain'):
        yield ('weapon', int(item.QuickSelectSlot)), item
    for item in chain(inv, 'ItemChain'):
        yield (item.Class.Name, 0), item


def where(player, inv, place, item):
    if not item or not rt.field(item, 'bReadied', False) or rt.protected(item):
        return False
    if place[0] == 'weapon':
        return (place[1] in (1, 2, 3, 4) and item.Class.Name == 'WillowWeapon'
                and inv.GetWeaponInSlot(place[1]) == item)
    return place[0] == item.Class.Name and item.Class.Name in rt.GEAR_SLOTS


def capture(pc, inv, key):
    if not key:
        return None
    matches = [(p, x) for p, x in rows(inv) if uid(x) == key[0]]
    if not any(place is not None for place, _ in matches):
        return None
    if len(matches) != 1:
        raise changed()
    place, item = matches[0]
    if rt.inspect_weapon(item) != key or not where(pc, inv, place, item):
        raise changed()
    return Equipped(place, key[0], signature(item))


def solo_get(pc, current):
    found = lan.objects(pc)
    if not found or found[0] != rt.inventory(pc):
        raise changed()
    def get(*, connected=True):
        player = current()
        live = lan.objects(player)
        if not live or live[1] != found[1]:
            raise changed()
        if connected:
            rt.inventory(player)
        return player, live[0]
    return get


@dataclass
class Equipped:
    place: tuple
    identity: int
    original: tuple

    def actor(self, get, key):
        pc, inv = get()
        found = capture(pc, inv, key)
        if not found or found.place != self.place or found.identity != self.identity or found.original != self.original:
            raise changed()
        item, = (x for p, x in rows(inv) if p == self.place and uid(x) == self.identity)
        return pc, item

    def preview(self, get, key, slot, part, expected, catalog):
        pc, item = self.actor(get, key)
        return rt.preview_item(pc, item, slot, part, expected, catalog,
                               True, reselect_names=True, local_only=True)

    def install(self, get, key, part, catalog, slot, expected):
        pc, item = self.actor(get, key)
        _, bag = get()
        if rt.active_parts(item).get(slot) != expected or slot not in lan.slot_order(item):
            return False
        if int(bag.GetEmptyBackpackSlots()) < 1:
            raise ValueError('Для замены нужна одна свободная ячейка рюкзака.' if language() == 'ru'
                             else 'Leave one backpack slot free to swap a part.')
        candidate = rt.replacement(item, slot, part, catalog)
        if not candidate:
            return False
        # Native re-readied actors are recreated, not mutated. Never use an
        # actor reference captured before ReadyBackpackInventory for cleanup.
        kind, mark, quantity, old_sig = self.original
        old_fields = rt.copy_fields(item.DefinitionData)
        typ = item.DefinitionData._type
        weapon = self.place[0] == 'weapon'
        clone = rt.fresh_item(pc, item, candidate, True, local_only=True)
        try:
            fields = rt.copy_fields(clone.DefinitionData)
        finally:
            clone.Destroy()
        new_sig = rt.signature(fields)
        if new_sig == old_sig:
            return False
        original_data, staged_data = (rt.WrappedStruct(typ, **x) for x in (old_fields, fields))
        if weapon:
            rt.require_valid_weapon(pc, original_data)
            rt.require_valid_weapon(pc, staged_data)
        removed = old_sig[rt.part_field(item, slot)]
        if removed not in rt.options_for(item, slot) or (weapon and factory_sight(removed)):
            removed = None

        def state(inv):
            neighbors = Counter()
            target = []
            for place, other in rows(inv):
                if uid(other) == self.identity:
                    target.append((place, other, signature(other)))
                else:
                    sig = signature(other)
                    neighbors[place, lan.addr(other), repr(sig)] += 1
            return neighbors, target

        def equipped_weapon(player, inv):
            active = rt.field(player.Pawn, 'Weapon')
            n = int(rt.field(active, 'QuickSelectSlot', 0))
            if n in (1, 2, 3, 4) and inv.GetWeaponInSlot(n) == active:
                return (n, uid(active))
            return None

        neighbors, _ = state(bag)
        original_address = lan.addr(item)
        active_before = equipped_weapon(pc, bag)
        fresh = None
        touched = False
        wanted = (kind, mark, quantity, new_sig)

        def inspect(inv):
            other, target = state(inv)
            if other != neighbors or any(p not in (None, self.place) or s[0] != kind for p, _, s in target):
                raise changed()
            worn = [(x,s) for p,x,s in target if p == self.place]
            packed = [(x,s) for p,x,s in target if p is None]
            if len(worn) != 1 or len(packed) > 1:
                raise changed()
            return worn[0], (packed[0] if packed else (None,None))

        def add(inv, data):
            if weapon:
                inv.ClientAddWeaponToBackpack(data, mark, False, 14)
            else:
                inv.ClientAddItemToBackpack(data, quantity, mark, False, 14)
            inv.UpdateBackpackInventoryCount()

        def remove(inv, packed):
            if rt.field(packed, 'bReadied', True) or not any(lan.addr(x) == lan.addr(packed) for x in inv.Backpack if x):
                raise changed()
            inv.RemoveInventoryFromBackpack(packed)
            inv.UpdateBackpackInventoryCount()

        def reselect(player, inv):
            if active_before and equipped_weapon(player,inv) != active_before:
                n, ident = active_before
                selected = inv.GetWeaponInSlot(n)
                if not selected or uid(selected) != ident:
                    raise changed()
                inv.EquipWeaponFromSlot(n)

        def apply():
            nonlocal fresh, touched
            self.actor(get,key)
            player, inv = get()
            (worn, sig), (packed, _) = inspect(inv)
            if lan.addr(worn) != original_address or sig != self.original or packed or inv.GetEmptyBackpackSlots() < 1:
                return False
            touched = True
            add(inv, staged_data)
            player, inv = get()
            (worn, sig), (packed, staged_sig) = inspect(inv)
            if lan.addr(worn) != original_address or sig != self.original or not packed or staged_sig != wanted or not packed.CanBeUsedBy(player.Pawn):
                raise changed()
            inv.ReadyBackpackInventory(packed, self.place[1])
            player, inv = get()
            (worn, sig), (packed, old) = inspect(inv)
            if sig != wanted or not where(player,inv,self.place,worn) or not packed or old != self.original:
                raise changed()
            if not weapon and not worn.ValidateDefinitions():
                raise changed()
            reselect(player, inv)
            remove(inv, packed)
            player, inv = get()
            (fresh, sig), (packed, _) = inspect(inv)
            if packed or sig != wanted or not where(player,inv,self.place,fresh):
                raise changed()
            return True

        def restore():
            if not touched:
                return
            player, inv = get(connected=False)
            (worn, sig), (packed, packed_sig) = inspect(inv)
            if sig != self.original:
                if sig != wanted or (packed and packed_sig != self.original):
                    raise changed()
                if not packed:
                    add(inv, original_data)
                    player, inv = get(connected=False)
                    (_, sig), (packed, packed_sig) = inspect(inv)
                if not packed or packed_sig != self.original or not packed.CanBeUsedBy(player.Pawn):
                    raise changed()
                inv.ReadyBackpackInventory(packed, self.place[1])
                player, inv = get(connected=False)
                (worn, sig), (packed, packed_sig) = inspect(inv)
            if sig != self.original or not where(player,inv,self.place,worn):
                raise changed()
            reselect(player, inv)
            if packed:
                # The only extra same-ID entry came from this transaction.
                remove(inv, packed)
            player, inv = get(connected=False)
            (worn, sig), (packed, _) = inspect(inv)
            if sig != self.original or packed or not where(player,inv,self.place,worn):
                raise changed()

        if not catalog.exchange(key[3], slot, removed, apply, restore):
            return False
        self.original = wanted
        return fresh
