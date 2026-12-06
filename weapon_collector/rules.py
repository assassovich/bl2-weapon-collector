from collections.abc import Mapping
from .i18n import tr

MODEL = "GD_Orchid_BossWeapons.SMG.SMG_Dahl_3_SandHawk"
PISTAL = "GD_Weap_Pistol.A_Weapons.Pistol_Bandit_2_Uncommon"
MODELS = frozenset(p.casefold() for p in (MODEL, PISTAL,
 "GD_Weap_Pistol.A_Weapons.Pistol_Vladof_2_Uncommon",
 "GD_Weap_Pistol.A_Weapons.Pistol_Jakobs_2_Uncommon",
 "GD_Weap_Pistol.A_Weapons.Pistol_Maliwan_2_Uncommon",
 "GD_Weap_Pistol.A_Weapons.Pistol_Maliwan",
 "GD_Weap_Pistol.A_Weapons.Pistol_Torgue_2_Uncommon",
 "GD_Weap_Pistol.A_Weapons.Pistol_Tediore",
 "GD_Weap_Shotgun.A_Weapons.SG_Torgue_2_Uncommon",
))


class SlotLabels(Mapping):
    def __init__(self, names):
        self._names = names

    def __iter__(self):
        return iter(self._names)

    def __len__(self):
        return len(self._names)

    def __getitem__(self, slot):
        label, _, suffix = self._names[slot].partition(' ')
        return tr('slot.'+label)+((' '+suffix) if suffix else '')


ACCESSORY_SLOTS = ('Accessory1','Accessory2')
SLOTS = SlotLabels({**{name:name.lower() for name in ('Sight','Grip','Barrel','Stock')},
                    'Accessory1':'attachment','Accessory2':'attachment II'})
GEAR_SLOTS = {kind:SlotLabels(dict(zip(slots,names.split(','),strict=True))) for kind,slots,names in (
    ('WillowShield',('Alpha','Beta','Gamma','Delta'),'body,battery,capacitor,module'),
    ('WillowGrenadeMod',('Alpha','Beta','Gamma','Delta','Epsilon','Zeta','Eta','Theta'),'effect,delivery,fuse,element,damage,radius,charges,status'),
    ('WillowArtifact',('Alpha','Beta','Gamma','Delta','Epsilon','Zeta','Eta','Theta'),'effect I,effect II,effect III,effect IV,effect V,effect VI,base,boost'),
    ('WillowClassMod',('Alpha','Beta','Gamma','Delta','Epsilon','Zeta','Eta','Theta','Material'),'skills,bonus I,bonus II,bonus III,bonus IV,bonus V,bonus VI,bonus VII,penalty'),
)}
TRASH_MARK = 0  # Willow PlayerMark.PM_Trash
SLOT = "Sight"
SIGHT = "SightPartDefinition"


def is_model(model_id):
    return model_id.casefold() in MODELS


def is_solo(netmode, players):
    return netmode == 0 or (netmode == 2 and players == 1)


def factory_sight(part):
    return part.casefold().endswith("_none")


def factory_accessory(slot, part):
    # The caller must first resolve this exact path in the native slot table.
    return slot in ACCESSORY_SLOTS and factory_sight(part)


def workshop_part_state(slot, part, state):
    if state=='locked' and factory_sight(part):
        return 'unlocked' if factory_accessory(slot,part) else 'stock'
    return state


def salvageable(current, native):
    return [(slot, part) for slot, part in current.items()
            if part and not factory_sight(part) and part in native.get(slot, ())
            and len(native[slot]) > 1]


def calculate_install(original, part, eligible, unlocked):
    if part not in eligible or part not in unlocked:
        raise ValueError("Sight is locked or incompatible")
    return {**original, SIGHT: part}


def physical_fields(fields):
    return {k:v for k,v in fields.items() if k not in ("PrefixPartDefinition", "TitlePartDefinition", "PrefixItemNamePartDefinition", "TitleItemNamePartDefinition")}
