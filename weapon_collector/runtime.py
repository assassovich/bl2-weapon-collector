"""BL2 parts workshop and guarded inventory operations."""
from dataclasses import dataclass
from unrealsdk.unreal import WrappedStruct
from .i18n import tr
from .rules import ACCESSORY_SLOTS, GEAR_SLOTS, SLOT, SLOTS, TRASH_MARK, factory_accessory, is_model, is_solo, physical_fields, salvageable


def object_path(obj):
    return obj._path_name() if obj is not None else ""


def inventory(pc):
    if not pc or not pc.Pawn or pc.Pawn.Class.Name != "WillowPlayerPawn":
        raise ValueError(tr("err.no_character"))
    if network_workshop(pc):
        raise ValueError(tr("err.solo"))
    inv = pc.GetPawnInventoryManager()
    if not inv:
        raise ValueError(tr("err.backpack"))
    return inv


def public_online(pc):
    check = getattr(pc,'IsInPublicOnlineGame',None)
    return bool(check and check())


def network_workshop(pc):
    world = pc.WorldInfo
    players = len(world.GRI.PRIArray) if world.GRI else 0
    return not is_solo(int(world.NetMode), players) or public_online(pc)


def field(obj, name, default=None):
    if obj is not None:
        try:
            return getattr(obj, name)
        except (AttributeError, ValueError):
            pass
    return default


def slots_for(w):
    return SLOTS if w.Class.Name == "WillowWeapon" else GEAR_SLOTS.get(w.Class.Name, {})


def part_field(w, slot):
    return slot + ("PartDefinition" if w.Class.Name == "WillowWeapon" else "ItemPartDefinition")


def scope(w):
    d = w.DefinitionData
    balance = object_path(d.BalanceDefinition)
    if not balance:
        return ""
    if w.Class.Name == "WillowWeapon":
        # Preserve exact pre-existing weapon keys (including rarity) verbatim.
        return balance
    item = object_path(d.ItemDefinition)
    maker = object_path(d.ManufacturerDefinition)
    return "|".join(("item", w.Class.Name, balance, item, maker)) if item and maker else ""


def rarity_for(w, fields):
    method = (w.StaticCalculateWeaponRarityLevel if w.Class.Name == "WillowWeapon"
              else w.StaticCalculateItemRarityLevel)
    result = method(WrappedStruct(w.DefinitionData._type, **fields))
    # DefinitionData is an in/out script struct on both native functions.
    return int(result[0] if isinstance(result, tuple) else result)


def options_for(w, slot):
    if slot not in slots_for(w):
        return {}
    d = w.DefinitionData
    b = d.BalanceDefinition
    kind = w.Class.Name
    is_weapon = kind == "WillowWeapon"
    collection = field(b, "RuntimePartListCollection")
    if not is_weapon and not collection:
        collection = field(b, "PartListCollection")
    data = field(collection, slot + "PartData")
    if not field(data, "bEnabled", False):
        # Regular shields inherit body/battery/capacitor from the shield definition;
        # grenade, relic and class mod defaults can span incompatible variants.
        data = field(field(b, "InventoryDefinition") or field(d,"ItemDefinition"), slot + "Parts") if kind == "WillowShield" else None
    if not data or (not is_weapon and not field(d, part_field(w, slot))):
        return {}
    maker = object_path(field(d, "ManufacturerDefinition"))
    choices = {}
    fields = copy_fields(d)
    base_rarity = rarity_for(w, fields)
    component = part_field(w, slot)
    for row in data.WeightedParts:
        part = field(row,"Part")
        if not part or field(row,"bDisabled",False):
            continue
        if not is_weapon:
            mfrs = field(row,"Manufacturers") or ()
            if mfrs and not any(not a.Manufacturer or object_path(a.Manufacturer) == maker for a in mfrs):
                continue
        if part == fields.get(component) or rarity_for(w, {**fields, component: part}) == base_rarity:
            choices[object_path(part)] = part
    return choices


def active_parts(w):
    return {slot: object_path(field(w.DefinitionData, part_field(w,slot))) for slot in slots_for(w)}


def protected(w):
    if w.Class.Name == "WillowWeapon":
        return w.IsMissionWeapon()
    item = field(w.DefinitionData,"ItemDefinition")
    return not item or field(item, "bMissionItem",False) or field(w, "Quantity",1) != 1


def new_parts(w, catalog):
    if protected(w) or int(w.GetMark()) == 2 or not w.CanInventoryBeDroppedByOwner():
        return []
    model = scope(w)
    installed = active_parts(w)
    native = {slot: options_for(w,slot) for slot in installed}
    saved = catalog.read()
    return [(slot,part) for slot,part in salvageable(installed,native) if catalog.key(model,slot,part) not in saved]


def inspect_weapon(w):
    if not w or not slots_for(w):
        return None
    d = w.DefinitionData
    exact = scope(w)
    if not exact or protected(w):
        return None
    if w.Class.Name == "WillowWeapon":
        if not field(d.BalanceDefinition,"RuntimePartListCollection") and not is_model(exact):
            return None
        part_marker = object_path(d.SightPartDefinition)
    else:
        part_marker = tuple(active_parts(w).values())
    return (d.UniqueId, part_marker, d.GameStage, exact)


def selected(inv, key):
    if not key:
        raise ValueError(tr("err.item_missing"))
    exact = [w for w in inv.Backpack if inspect_weapon(w) == key]
    if len(exact) != 1:
        raise ValueError(tr("err.item_changed"))
    w = exact[0]
    if protected(w):
        raise ValueError(tr("err.protected"))
    return w


def in_backpack(inv, weapon):
    address = weapon._get_address()
    return any(w and w._get_address() == address for w in inv.Backpack)


def salvage(pc, key, expected, catalog):
    inv = inventory(pc)
    w = selected(inv,key)
    parts = new_parts(w,catalog)
    if not parts or list(expected) != parts:
        raise ValueError(tr("err.parts_changed"))
    def remove():
        inv.RemoveInventoryFromBackpack(w)
        inv.UpdateBackpackInventoryCount()
        return not in_backpack(inv,w)
    def restore():
        if not in_backpack(inv,w):
            inv.AddBackpackInventory(w)
            inv.UpdateBackpackInventoryCount()
        if not in_backpack(inv,w):
            raise RuntimeError("Не удалось восстановить донор из памяти игры.")
    return catalog.salvage_parts(key[3],parts,remove,restore)


@dataclass(frozen=True)
class TrashPlan:
    entries: tuple
    known: frozenset
    discoveries: frozenset
    no_new: int
    skipped: int
    only_new: bool = False


def _scan_trash(pc, inv, catalog, *, only_new=False):
    current = field(pc.Pawn, "Weapon")
    active_address = current._get_address() if current else None
    known = frozenset(catalog.read())
    discoveries = set()
    rows, observed = [], set()
    no_new = skipped = 0
    for obj in tuple(inv.Backpack):
        get_mark = field(obj, "GetMark")
        if not get_mark or int(get_mark()) != TRASH_MARK:
            continue
        if field(obj, "bReadied", True) or obj._get_address() == active_address:
            skipped += 1
            continue
        key = inspect_weapon(obj)
        if not key or not obj.CanInventoryBeDroppedByOwner():
            skipped += 1
            continue
        if key[0] in observed:
            raise ValueError(tr("err.duplicate"))
        observed.add(key[0])
        installed=active_parts(obj)
        native={slot:options_for(obj,slot) for slot in installed}
        offered={catalog.key(key[3],slot,part) for slot,part in salvageable(installed,native)}
        added=offered - known - discoveries
        discoveries.update(added)
        no_new += not added
        if only_new and not added:
            continue
        snapshot = tuple(sorted(signature(copy_fields(obj.DefinitionData)).items()))
        rows.append(((key,snapshot,int(field(obj,'Quantity',1))),obj))
    return TrashPlan(tuple(token for token,_ in rows),known,frozenset(discoveries),no_new,skipped,only_new), [obj for _,obj in rows]


def plan_trash(pc, catalog, *, only_new=False, session=None):
    pc,inv = session.get() if session is not None else (pc,inventory(pc))
    return _scan_trash(pc,inv,catalog,only_new=only_new)[0]


def salvage_trash(pc, expected, catalog, *, session=None):
    pc,inv = session.get() if session is not None else (pc,inventory(pc))
    plan, donors=_scan_trash(pc,inv,catalog,only_new=expected.only_new)
    if plan!=expected:
        raise ValueError(tr("err.backpack_changed"))
    if not donors:
        return 0,0
    if session is not None:
        return _commit_coop_trash(session, inv, plan, donors, catalog)

    def remove():
        for obj in donors:
            inv.RemoveInventoryFromBackpack(obj)
            if in_backpack(inv,obj):
                raise RuntimeError("Игра не подтвердила разбор одного из предметов.")
        inv.UpdateBackpackInventoryCount()

    def restore():
        for obj in donors:
            if not in_backpack(inv,obj):
                inv.AddBackpackInventory(obj)
                obj.SetMark(TRASH_MARK)
        inv.UpdateBackpackInventoryCount()
        if any(not in_backpack(inv,obj) for obj in donors):
            raise RuntimeError("Игра не подтвердила восстановление всех предметов.")

    return len(donors),catalog.salvage_batch(plan.known,plan.discoveries,remove,restore)


def _commit_coop_trash(session, inv, plan, donors, catalog):
    def matching(bag, uid):
        return [x for x in bag.Backpack if x and field(field(x,'DefinitionData'),'UniqueId') == uid]

    def matches(obj, expected):
        name, fields, quantity = expected
        return (obj.Class.Name == name and not field(obj,'bReadied',True)
                and int(obj.GetMark()) == TRASH_MARK and int(field(obj,'Quantity',1)) == quantity
                and signature(copy_fields(obj.DefinitionData)) == fields)

    removals=[]
    attempted=[]
    for obj in donors:
        row=obj.DefinitionData
        fields=copy_fields(row)
        uid=int(row.UniqueId)
        name=obj.Class.Name
        method='ClientAddWeaponToBackpack' if name == 'WillowWeapon' else 'ClientAddItemToBackpack'
        if not callable(field(inv,method)) or len(matching(inv,uid)) != 1:
            raise ValueError(tr('err.backpack_changed'))
        data=WrappedStruct(row._type,**fields)
        if name == 'WillowWeapon':
            require_valid_weapon(session.get()[0],data)
        removals.append((uid,obj._get_address(),method,data,(name,signature(fields),int(field(obj,'Quantity',1)))))

    def remove():
        for uid,address,method,data,snapshot in removals:
            owner,bag=session.get()
            present=matching(bag,uid)
            if (len(present)!=1 or present[0]._get_address()!=address or not matches(present[0],snapshot)
                    or field(owner.Pawn,'Weapon') == present[0] or protected(present[0])
                    or not present[0].CanInventoryBeDroppedByOwner()):
                raise ValueError(tr('err.backpack_changed'))
            attempted.append((uid,method,data,snapshot))
            bag.RemoveInventoryFromBackpack(present[0])
            if matching(bag,uid):
                raise RuntimeError(tr('err.quick_salvage'))
        _,bag=session.get()
        bag.UpdateBackpackInventoryCount()
        if any(matching(bag,uid) for uid,_,_,_ in attempted):
            raise RuntimeError(tr('err.quick_salvage'))

    def restore():
        failures=[]
        for uid,method,data,snapshot in attempted:
            try:
                _,bag=session.get(connected=False)
                if not matching(bag,uid):
                    params=() if method == 'ClientAddWeaponToBackpack' else (snapshot[2],)
                    getattr(bag,method)(data,*params,TRASH_MARK,False,14)
                    bag.UpdateBackpackInventoryCount()
                restored=matching(bag,uid)
                if len(restored)!=1 or not matches(restored[0],snapshot):
                    failures.append(uid)
            except Exception:
                failures.append(uid)
        if failures:
            raise RuntimeError(f'Could not verify restoration of trash donors: {failures}')

    return len(donors),catalog.salvage_batch(plan.known,plan.discoveries,remove,restore)


def copy_fields(data):
    return {p.Name:getattr(data,p.Name) for p in data._type._properties()}


def signature(row):
    return {k:(object_path(v) if hasattr(v,"_path_name") else v) for k,v in row.items()}


def replacement(w,slot,part,catalog):
    current=active_parts(w).get(slot)
    options=options_for(w,slot)
    model=scope(w)
    if part == current or part not in options:
        return None
    if not factory_accessory(slot,part) and not catalog.can_apply(model,slot,part,options):
        return None
    return {**copy_fields(w.DefinitionData),part_field(w,slot):options[part]}


def fresh_item(pc, original, fields, reselect_names, *, local_only=False):
    # InitializeFromDefinitionData on an already initialized actor retains
    # derived effects/name slots. A fresh actor uses the same native path as save load.
    pawn=pc.Pawn
    fresh=pawn.Spawn(original.Class,None,'None',pawn.Location,pawn.Rotation,None,True)
    if not fresh or fresh == original:
        raise RuntimeError("Движок не создал новый экземпляр предмета.")
    try:
        if local_only:
            fresh.RemoteRole = 0
            fresh.SetCollision(False,False)
            if int(fresh.RemoteRole) != 0:
                raise RuntimeError(tr('err.editor'))
        fresh.InitializeFromDefinitionData(WrappedStruct(original.DefinitionData._type,**fields),pc,reselect_names)
        if local_only and int(fresh.RemoteRole) != 0:
            raise RuntimeError(tr('err.editor'))
        if original.Class.Name != "WillowWeapon" and not fresh.ValidateDefinitions():
            raise RuntimeError("Новая компоновка не прошла игровую проверку.")
        expected=signature(fields)
        actual=signature(copy_fields(fresh.DefinitionData))
        compare=physical_fields if reselect_names else lambda row:row
        if compare(actual)!=compare(expected):
            raise RuntimeError("Игра не подтвердила замену только одной детали.")
        return fresh
    except Exception:
        fresh.Destroy()
        raise


def preview(pc,key,slot,part,expected,catalog,allow_locked=False):
    return preview_in_inventory(pc,inventory(pc),key,slot,part,expected,catalog,allow_locked)


def preview_in_inventory(pc,inv,key,slot,part,expected,catalog,allow_locked=False,*,reselect_names=False,local_only=False):
    return preview_item(pc,selected(inv,key),slot,part,expected,catalog,allow_locked,
                        reselect_names=reselect_names,local_only=local_only)


def preview_item(pc,w,slot,part,expected,catalog,allow_locked=False,*,reselect_names=False,local_only=False):
    if active_parts(w).get(slot)!=expected:
        raise ValueError(tr("err.part_changed"))
    if allow_locked:
        native=options_for(w,slot)
        fields=({**copy_fields(w.DefinitionData),part_field(w,slot):native[part]}
                if part in native and part!=expected else None)
    else:
        fields=replacement(w,slot,part,catalog)
    if fields is None:
        raise ValueError(tr("err.part_locked"))
    refresh=reselect_names or slot=="Barrel" or slot in ACCESSORY_SLOTS or w.Class.Name != "WillowWeapon"
    if local_only:
        return fresh_item(pc,w,fields,refresh,local_only=True)
    return fresh_item(pc,w,fields,refresh)


def require_valid_weapon(pc, data):
    # Validate the complete candidate with the game, not a Python hook that
    # might force item validation to pass. This does not roll or alter loot.
    from unrealsdk.hooks import prevent_hooking_direct_calls
    try:
        with prevent_hooking_direct_calls():
            valid = pc.ValidateWeaponDefinition(data)
    except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError(tr('err.weapon_check_unavailable')) from exc
    if not valid:
        raise ValueError(tr('err.weapon_invalid'))


def derive_weapon_names(pc, w, fields, *, local_only=False):
    # A fresh native actor computes the same derived names as the preview.
    relabel = fresh_item(pc,w,fields,True,local_only=True) if local_only else fresh_item(pc,w,fields,True)
    try:
        return {**fields, **{name:getattr(relabel.DefinitionData,name)
                             for name in ('PrefixPartDefinition','TitlePartDefinition')}}
    finally:
        relabel.Destroy()


def install(pc,key,part,catalog,slot=SLOT,expected=None):
    inv=inventory(pc)
    w=selected(inv,key)
    if expected is not None and active_parts(w).get(slot)!=expected:
        return False
    before=copy_fields(w.DefinitionData)
    updated=replacement(w,slot,part,catalog)
    if updated is None:
        return False
    if field(w,'bReadied',False) or field(pc.Pawn,'Weapon') == w:
        return False
    mark=w.GetMark()
    refresh_name=slot=="Barrel" or w.Class.Name != "WillowWeapon"
    removed = object_path(before[part_field(w,slot)])
    native_removed = removed if removed in options_for(w, slot) and not factory_accessory(slot,removed) else None
    fresh = None
    old_address=w._get_address()
    struct_type=w.DefinitionData._type
    native_add=(inv.AddBackpackWeaponFromDefinitionData if w.Class.Name=="WillowWeapon"
                else inv.AddBackpackItemFromDefinitionData)
    compare=physical_fields if refresh_name else lambda row:row

    def matching_items():
        return [x for x in inv.Backpack if x and field(field(x,'DefinitionData'),'UniqueId') == key[0]]

    if len(matching_items())!=1:
        return False

    if w.Class.Name == 'WillowWeapon' and (slot in ACCESSORY_SLOTS or slot == 'Barrel'):
        # Match the preview's native name selection before testing the exact
        # definition that will be sent to AddBackpackWeaponFromDefinitionData.
        updated = derive_weapon_names(pc,w,updated)

    candidate_data = WrappedStruct(struct_type,**updated)
    if w.Class.Name == 'WillowWeapon':
        require_valid_weapon(pc, candidate_data)

    def apply():
        nonlocal fresh
        inv.RemoveInventoryFromBackpack(w)
        if matching_items():
            raise RuntimeError("Игра не освободила место исходного предмета.")
        inv.UpdateBackpackInventoryCount()
        native_add(candidate_data)
        items=matching_items()
        if len(items)!=1 or items[0]._get_address()==old_address:
            raise RuntimeError("Игра не подтвердила замену предмета в рюкзаке.")
        fresh=items[0]
        fresh.SetMark(mark)
        if ((w.Class.Name!="WillowWeapon" and not fresh.ValidateDefinitions())
                or compare(signature(copy_fields(fresh.DefinitionData)))!=compare(signature(updated))
                or int(fresh.GetMark())!=int(mark)):
            raise RuntimeError("Игра не подтвердила замену только одной детали.")
        return True

    def restore():
        for item in matching_items():
            if item._get_address()!=old_address:
                inv.RemoveInventoryFromBackpack(item)
        inv.UpdateBackpackInventoryCount()
        items=matching_items()
        if not items:
            native_add(WrappedStruct(struct_type,**before))
            items=matching_items()
        if len(items)!=1 or signature(copy_fields(items[0].DefinitionData))!=signature(before):
            raise RuntimeError("Игра не подтвердила откат состава предмета.")
        items[0].SetMark(mark)
        if int(items[0].GetMark())!=int(mark):
            raise RuntimeError("Игра не подтвердила метку предмета при откате.")

    return fresh if catalog.exchange(key[3], slot, native_removed, apply, restore) else False
