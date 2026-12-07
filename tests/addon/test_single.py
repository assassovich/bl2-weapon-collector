"""Exercise the registered Secondary Use path with delayed stock delivery."""
import importlib.util
import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import patch

import test_bulk as fixtures

ROOT = Path(__file__).resolve().parents[2] / 'pickup_as_trash_vendor'
USE = 'WillowGame.WillowPlayerController:PerformedSecondaryUseAction'
TICK = 'WillowGame.WillowGameViewportClient:Tick'
SAW = 'WillowGame.WillowPlayerController:SawPickupable'


def load(owner, enabled=()):
    def decorate(target, phase, **_):
        def wrap(f):
            f.target = target
            f.phase = phase
            return f
        return wrap

    sdk = ModuleType('unrealsdk')
    sdk.logging = NS(warning=lambda *_: None)
    sdk.find_all = lambda *_, **__: []
    primary = NS(Class='InteractionIconDefinition', Outer=object(), Icon=1, Action='Use', Text='Pick up')
    def find_icon(_kind, path):
        if path.endswith('.Icon_DefaultUse'):
            return primary
        if path=='Core.Default__Object':
            return None
        raise ValueError(path)
    sdk.find_object = find_icon
    sdk.construct_object = lambda **_: NS(Text='Pick up')
    sdk.find_enum = {'EUsabilityType': NS(UT_Secondary=1),
                     'EInteractionIcons': NS(INTERACTION_ICON_PickUp=1)}.__getitem__
    sdk.make_struct = lambda _name, **kw: NS(**kw)
    mods = ModuleType('mods_base')
    mods.hook = decorate
    mods.Game = NS(BL2=1)
    mods.ModType = NS(Standard=1)
    mods.ObjectFlags = NS(KEEP_ALIVE=1)
    mods.build_mod = lambda **kw: NS(**kw)
    mods.get_pc = lambda **_: owner
    mods.get_ordered_mod_list = lambda: enabled
    mods.BoolOption = mods.SliderOption = lambda *a, **_: NS(value=a[1])
    hooks = ModuleType('unrealsdk.hooks')
    hooks.Type = NS(PRE=0, POST=1, POST_UNCONDITIONAL=2)
    hooks.Block = object()
    hooks.prevent_hooking_direct_calls = nullcontext
    unreal = ModuleType('unrealsdk.unreal')
    unreal.WeakPointer = lambda obj: lambda: obj
    ui = ModuleType('ui_utils')
    ui.show_hud_message = lambda *a: None
    name = 'standalone_trash_suite'
    with patch.dict(sys.modules, {'unrealsdk': sdk, 'unrealsdk.hooks': hooks, 'unrealsdk.unreal': unreal,
                                  'mods_base': mods, 'ui_utils': ui}):
        spec = importlib.util.spec_from_file_location(name, ROOT/'__init__.py', submodule_search_locations=[str(ROOT)])
        pkg = importlib.util.module_from_spec(spec)
        sys.modules[name] = pkg
        spec.loader.exec_module(pkg)
    return pkg, hooks.Block


class Player(fixtures.Fixture):
    def __init__(self, mode=3, public=True):
        self.target = fixtures.Drop(113, 120)
        super().__init__([self.target], [fixtures.Inv(99, mark=2)])
        self.Pawn.Class = NS(Name='WillowPlayerPawn')
        self.Pawn._get_address = lambda: id(self.Pawn)
        self.PlayerReplicationInfo = NS(_get_address=lambda: 91)
        guest = NS(_get_address=lambda: 92)
        self.WorldInfo = NS(_get_address=lambda: 41, NetMode=mode, GRI=NS(_get_address=lambda: 89,
                       PRIArray=[self.PlayerReplicationInfo, guest] if mode!=0 else [self.PlayerReplicationInfo]))
        self.target.WorldInfo = self.WorldInfo
        self.Role = 2 if mode==3 else 3
        self.public = public
        self.requested = []
        self.CurrentSeenPickupable = NS(ObjectPointer=self.target)
        self.GFxUIManager = NS(FindFocusMovie=lambda: None, GetPlayingMovie=lambda: None)
        self.local = True
        self.paused = False
        self.wait_for_delivery = True
        self.inventory = self
        self.tooltips = []
        self.PlayerInput = NS(bUsingGamepad=False, GetKeyForAction=lambda *_: 'Q')
        self.hud = NS(ShowToolTip=lambda data, slot: self.tooltips.append((data.IconDef.Action, data.IconDef.Text, slot)))

    def _get_address(self): return id(self)
    def IsLocalPlayerController(self): return self.local
    def IsInPublicOnlineGame(self): return self.public
    def IsPaused(self): return self.paused
    def GetHUDMovie(self): return self.hud
    def GetPawnInventoryManager(self): return self.inventory
    def ServerPickupSpecific(self, target): self.requested.append(('server',target))
    def PickupPickupable(self, target, ready):
        self.requested.append(('local',target,ready))
        if not self.wait_for_delivery:
            self.deliver(target)

    def deliver(self, d=None):
        d = d or self.target
        new = fixtures.Inv(d.Inventory.DefinitionData.UniqueId, d.Inventory.Class.Name, d.Inventory.GetMark(),
                           value=d.Inventory.value)
        self.Backpack.append(new)
        return new


class SinglePickupContract(unittest.TestCase):
    def setup_case(self, pc=None, legacy=False):
        self.pc = pc if pc is not None else Player()
        self.addon, self.block = load(self.pc, [NS(name='PickupAsTrash',is_enabled=True)] if legacy else [])

    def fire(self, target, caller=None, args=None):
        # importlib.resources must resolve the temporary package at callback time.
        with patch.dict(sys.modules, {self.addon.__name__: self.addon}):
            return [f(caller if caller is not None else self.pc, args, None, None)
                    for f in self.addon.mod.hooks if f.target == target]

    def test_looking_at_eligible_loot_adds_localized_secondary_tooltip_without_picking_it_up(self):
        self.setup_case()
        self.pc.GetLanguage = lambda: 'RUS'
        self.fire(SAW, args=NS(Pickup=self.pc.CurrentSeenPickupable))
        self.assertEqual(self.pc.tooltips, [('UseSecondary', 'Подобрать как мусор', 1)])
        self.assertEqual(self.pc.requested, [])
        self.assertEqual(self.pc.target.Inventory.GetMark(), 1)

    def test_guest_tap_requests_only_seen_pickup_then_marks_received_copy(self):
        self.setup_case()
        p = self.pc
        other = fixtures.Drop(114,10)
        p.drops.append(other)
        self.assertIn(self.block, self.fire(USE))
        self.assertEqual(p.requested,[('server',p.target)])
        self.assertEqual(p.target.Inventory.GetMark(),1)
        self.fire(USE)
        self.assertEqual(len(p.requested),1)
        other_arrival = p.deliver(other)
        self.fire(TICK)
        self.assertEqual(other_arrival.GetMark(),1)
        received = p.deliver()
        self.fire(TICK)
        self.assertEqual([x.GetMark() for x in p.Backpack],[2,1,0])
        self.assertFalse(self.addon.bulk.hold.key)

    def test_solo_tap_uses_stock_local_pickup_without_legacy(self):
        self.setup_case(Player(mode=0,public=False))
        self.pc.wait_for_delivery=False
        self.assertIn(self.block,self.fire(USE))
        self.assertEqual(self.pc.requested,[('local',self.pc.target,False)])
        self.assertEqual([x.GetMark() for x in self.pc.Backpack],[2,0])

    def test_solo_shows_the_hint_and_picks_up_a_sellable_skin_as_trash(self):
        self.setup_case(Player(mode=0, public=False))
        p = self.pc
        p.target.Inventory.Class.Name = 'WillowUsableCustomizationItem'
        p.wait_for_delivery = False
        self.fire(SAW)
        self.assertEqual(len(p.tooltips), 1)
        self.assertIn(self.block, self.fire(USE))
        self.assertEqual(p.requested, [('local', p.target, False)])
        self.assertEqual([x.GetMark() for x in p.Backpack], [2, 0])

    def test_guest_marks_sellable_skin_only_after_it_reaches_the_backpack(self):
        self.setup_case()
        p = self.pc
        p.target.Inventory.Class.Name = 'WillowUsableCustomizationItem'
        self.assertIn(self.block, self.fire(USE))
        self.assertEqual(p.requested, [('server', p.target)])
        self.assertEqual(p.target.Inventory.GetMark(), 1)
        result = p.deliver()
        self.fire(TICK)
        self.assertEqual(result.GetMark(), 0)

    def test_does_not_offer_trash_pickup_for_a_zero_value_cosmetic(self):
        self.setup_case()
        self.pc.target.Inventory.Class.Name = 'WillowUsableCustomizationItem'
        self.pc.target.Inventory.value = 0
        self.fire(SAW)
        self.assertEqual(self.pc.tooltips, [])
        self.assertNotIn(self.block, self.fire(USE))
        self.assertEqual(self.pc.requested, [])

    def test_online_listen_host_can_pick_up_one_without_a_radius_scan(self):
        self.setup_case(Player(mode=2))
        self.pc.wait_for_delivery=False
        self.assertIn(self.block,self.fire(USE))
        self.assertEqual(self.pc.requested,[('local',self.pc.target,False)])
        self.assertEqual([x.GetMark() for x in self.pc.Backpack],[2,0])
        self.assertFalse(self.addon.bulk.hold.key)

    def test_currently_enabled_legacy_action_is_not_fired_twice(self):
        self.setup_case(legacy=True)
        self.fire(SAW, args=NS(Pickup=self.pc.CurrentSeenPickupable))
        self.assertEqual(self.pc.tooltips,[])
        self.assertNotIn(self.block,self.fire(USE))
        self.assertEqual(self.pc.requested,[])

    def test_refuses_unavailable_protected_or_not_local_target(self):
        def foreign(p): p.target.WorldInfo = object()
        def paused(p): p.paused = True
        def full(p): p.capacity = len(p.Backpack)
        def favorite(p): p.target.Inventory.SetMark(2)
        def mission(p): p.target.bIsMissionItem = True
        def remote(p): p.local = False
        def duplicate(p): p.deliver()
        def consumable(p): p.target.Inventory = fixtures.Inv(113, 'WillowUsableItem')
        def too_far(p): p.target.Location.X = 401
        def not_seen(p): p.CurrentSeenPickupable.ObjectPointer = None
        def no_roster(p): p.WorldInfo.GRI.PRIArray.pop()
        for rule in (foreign, paused, full, favorite, mission, remote, duplicate, consumable, too_far, not_seen, no_roster):
            with self.subTest(rule=rule.__name__):
                self.setup_case(); rule(self.pc)
                self.fire(SAW, args=NS(Pickup=self.pc.CurrentSeenPickupable))
                self.assertEqual(self.pc.tooltips,[])
                self.assertNotIn(self.block,self.fire(USE))
                self.assertEqual(self.pc.requested,[])

    def test_does_not_mark_a_receipt_after_backpack_is_replaced(self):
        self.setup_case()
        self.assertIn(self.block,self.fire(USE))
        received = self.pc.deliver()
        replacement = fixtures.Fixture([], [received]); replacement._get_address=lambda: id(replacement)
        self.pc.inventory = replacement
        self.fire(TICK)
        self.assertEqual(received.GetMark(),1)

    def test_does_not_mark_a_receipt_after_timeout(self):
        self.setup_case()
        self.assertIn(self.block,self.fire(USE))
        received=self.pc.deliver()
        with patch.object(self.addon.single,'monotonic',return_value=float('inf')):
            self.fire(TICK)
        self.assertEqual(received.GetMark(),1)

    def test_does_not_mark_ambiguous_receipt(self):
        self.setup_case()
        self.assertIn(self.block,self.fire(USE))
        one=self.pc.deliver(); another=self.pc.deliver()
        self.fire(TICK)
        self.assertEqual((one.GetMark(),another.GetMark()),(1,1))


if __name__ == '__main__':
    unittest.main()
