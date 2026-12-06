"""Presentation only: never use these labels as catalog or compatibility keys."""
import re
from .rules import factory_sight
from .i18n import language, tr
from .part_labels import lookup

BRAND_NAMES = {'bandit':'Bandit','dahl':'Dahl','hyperion':'Hyperion','jakobs':'Jakobs',
               'maliwan':'Maliwan','tedior':'Tediore','tediore':'Tediore','torgue':'Torgue',
               'vladof':'Vladof','anshin':'Anshin','pangolin':'Pangolin'}
_RU_BRANDS = {'bandit':'Бандиты','dahl':'Даль','hyperion':'Гиперион','jakobs':'Джейкобс',
               'maliwan':'Маливан','tedior':'Тедиор','tediore':'Тедиор','torgue':'Торг',
               'vladof':'Владоф','anshin':'Аншин','pangolin':'Панголин'}
ELEMENT_COLORS = {'fire':0xFFA459,'shock':0x6CBFFF,'corrosive':0x9FE164,'slag':0xD19AFA,'explosive':0xF5CE72}
_RU_RESIST = {'fire':'огня','shock':'шока','corrosive':'коррозии','slag':'шлака','explosive':'взрывов'}
ELEMENT_TOKEN = {k:k for k in ELEMENT_COLORS} | {'incendiary':'fire'}
DELIVERY = frozenset('lob longbow homing rubberized fastball skyrocket nastysurprise rollingthunder'.split())
EXTRA = frozenset('rubi infinity hornet maggie ladyfist thunderballfists law accuracy double stability firerate damage mag small normal large extralarge'.split())


def brand_name(maker):
    return (_RU_BRANDS if language()=='ru' else BRAND_NAMES).get(maker)


def element_name(element):
    return tr('element.'+element)


def _suffix(suffix):
    return (' · '+(tr('part.legendary') if suffix.casefold()=='legendary' else suffix.replace('_',' '))) if suffix else ''


GRADES = ('0','I','II','III','IV','V','VI','VII','VIII','IX','X')
RESIST = re.compile(r'^Capacitor\d+_[a-z]+_(Fire|Shock|Corrosive|Slag|Explosive)Res(_Legendary)?$', re.I)
GRENADE = re.compile(r'^Accessory_(Incendiary|Fire|Shock|Corrosive|Slag|Explosive)(?:_Grade(\d+))?$', re.I)
SHIELD_EFFECT = re.compile(r'^Accessory\d+_(Nova|Spike)_(Fire|Shock|Corrosive|Slag|Explosive)(?:_(.+))?$', re.I)
WEAPON_ELEMENT = re.compile(r'(?:^|_)Elemental_(Fire|Shock|Corrosive|Slag|Explosive)$', re.I)
BAYONET = re.compile(r'(?:^|_)Bayonet_?(\d*)(?:_(.+))?$', re.I)


def short_name(part):
    return part.rsplit('.',1)[-1]


def rank(digits):
    n = int(digits)
    return GRADES[n] if n<len(GRADES) else str(n)


def element_color(part):
    if part:
        name=short_name(part)
        for pattern,index in ((RESIST,1),(GRENADE,1),(SHIELD_EFFECT,2),(WEAPON_ELEMENT,1)):
            if match:=pattern.search(name):
                return ELEMENT_COLORS[ELEMENT_TOKEN[match[index].casefold()]]
    return None


# Frame numbers in the stock "item card" -> "elementalIcon" AS2 clip.
ELEMENT_FRAMES = {'shock':1,'fire':2,'corrosive':3,'explosive':4,'slag':5}


def element_badge(part):
    if not part:
        return None, ''
    name=short_name(part)
    if match:=GRENADE.fullmatch(name):
        frame=ELEMENT_FRAMES[ELEMENT_TOKEN[match[1].casefold()]]
        return frame, rank(match[2]) if match[2] else ''
    if match:=RESIST.fullmatch(name):
        return ELEMENT_FRAMES[match[1].casefold()], tr('part.resist.short')+_suffix('legendary' if match[2] else '')
    if match:=SHIELD_EFFECT.fullmatch(name):
        effect=tr('part.'+match[1].casefold())
        return ELEMENT_FRAMES[match[2].casefold()], effect+_suffix(match[3])
    if match:=WEAPON_ELEMENT.search(name):
        return ELEMENT_FRAMES[match[1].casefold()], ''
    return None, ''


def label_override(part):
    return lookup(part, language())


def icon_caption(part, fallback):
    return label_override(part) or fallback


def label(part):
    if not part:
        return tr('part.none')
    if override := label_override(part):
        return override
    name=short_name(part)
    if name.casefold().endswith('_elemental_none'):
        return tr('part.no_element')
    if factory_sight(part) or name.casefold()=='none':
        return tr('part.none')
    if match:=RESIST.fullmatch(name):
        e=match[1].casefold()
        return tr('part.resist',element=_RU_RESIST[e] if language()=='ru' else element_name(e))+_suffix('legendary' if match[2] else '')
    if match:=GRENADE.fullmatch(name):
        return element_name(ELEMENT_TOKEN[match[1].casefold()])+(' '+rank(match[2]) if match[2] else '')
    if match:=SHIELD_EFFECT.fullmatch(name):
        effect=tr('part.'+match[1].casefold())
        return effect+' · '+element_name(match[2].casefold())+_suffix(match[3])
    if match:=WEAPON_ELEMENT.search(name):
        return element_name(match[1].casefold())
    if match:=BAYONET.search(name):
        return tr('part.bayonet')+(' '+rank(match[1]) if match[1] else '')+_suffix(match[2])
    tokens=name.split('_')
    last=tokens[-1].casefold()
    if tokens[0].casefold()=='delivery' and len(tokens)>=2 and tokens[1].casefold() in DELIVERY:
        return tr('delivery.'+tokens[1].casefold())+(' · '+tr('part.sticky') if last=='sticky' else '')
    if match:=re.fullmatch(r'Trigger_Grade(\d+)',name,re.I):
        return tr('part.fuse',rank=rank(match[1]))
    if last in BRAND_NAMES:
        return brand_name(last)
    if len(tokens)>=3 and (maker:=brand_name(tokens[-2].casefold())) and any(x.casefold() in ('barrel','grip','sight','stock') for x in tokens[:-2]):
        return maker+' · '+(tr('part.'+last) if last in EXTRA else tokens[-1])
    if match:=re.fullmatch(r'grade(\d+)',last):
        return tr('part.grade',rank=match[1])
    if match:=re.fullmatch(r'effect(\d+)',last):
        return tr('part.variant',rank=match[1])
    if last in EXTRA or last in ELEMENT_TOKEN:
        return tr('part.'+last) if last in EXTRA else element_name(ELEMENT_TOKEN[last])
    return name.replace('_',' ')
