import sys, unittest
from contextlib import nullcontext
from unittest.mock import patch
import test_trash_batch as fixtures
from test_swap_retention import ns


class CoopBulk(unittest.TestCase):
    setUpClass = classmethod(fixtures.Batch.setUpClass.__func__)
    gun = fixtures.Batch.gun

    def setUp(self):
        fixtures.Batch.setUp(self)
        from weapon_collector import public_preview
        peers = (object(), object())
        self.pc.WorldInfo = ns(NetMode=3, GRI=ns(PRIArray=peers))
        self.pc.Role = 2
        self.pc.PlayerReplicationInfo = peers[0]
        self.pc.IsLocalPlayerController = lambda: True
        self.pc.ValidateWeaponDefinition = lambda _: True
        hooks=patch.dict(sys.modules,{'unrealsdk.hooks':ns(prevent_hooking_direct_calls=nullcontext)})
        hooks.start(); self.addCleanup(hooks.stop)
        self.originals = {x.DefinitionData.UniqueId: x for x in self.inv.Backpack if hasattr(x, 'DefinitionData')}
        self.inv.ClientAddWeaponToBackpack = self.add_weapon
        self.inv.ClientAddItemToBackpack = self.add_item
        self.session = public_preview.open_coop_session(self.pc, lambda: self.pc)
        self.assertIsNotNone(self.session)

    def put(self, data, mark):
        item = self.originals[data.UniqueId]
        item.SetMark(mark)
        self.inv.Backpack.append(item)

    def add_weapon(self, data, mark, ready, location):
        self.assertEqual((mark,ready,location), (0,False,14))
        self.put(data, mark)

    def add_item(self, data, quantity, mark, ready, location):
        self.assertEqual((quantity,mark,ready,location), (1,0,False,14))
        self.put(data, mark)

    def plan(self, **kw):
        return self.wc.plan_trash(self.pc, self.cat, session=self.session, **kw)

    def apply(self, plan):
        return self.wc.salvage_trash(self.pc, plan, self.cat, session=self.session)

    def test_guest_batch_removes_only_eligible_trash(self):
        planned = self.plan()
        self.assertEqual(self.apply(planned), (3, 2))
        self.assertEqual(self.inv.Backpack, [self.equipped,self.favorite,self.normal,self.mission,self.active,self.nope])

    def test_changed_session_before_confirmation_writes_nothing(self):
        planned = self.plan()
        before = list(self.inv.Backpack)
        self.pc.WorldInfo.GRI = ns(PRIArray=self.pc.WorldInfo.GRI.PRIArray)
        with self.assertRaises(ValueError):
            self.apply(planned)
        self.assertEqual(before, self.inv.Backpack)
        self.assertFalse(self.cat.path.exists())

    def test_second_remove_failure_restores_first_without_catalog_write(self):
        planned = self.plan()
        before = list(self.inv.Backpack)
        self.inv.RemoveInventoryFromBackpack = lambda obj: self.inv.Backpack.remove(obj) if obj is not self.dupe else None
        with self.assertRaises(RuntimeError):
            self.apply(planned)
        self.assertCountEqual(before, self.inv.Backpack)
        self.assertFalse(self.cat.path.exists())

    def test_catalog_failure_restores_weapons_and_full_gear_quantity(self):
        planned = self.plan()
        before = list(self.inv.Backpack)
        with patch('weapon_collector.catalog.os.replace', side_effect=PermissionError('blocked')):
            with self.assertRaises(PermissionError):
                self.apply(planned)
        self.assertCountEqual(before, self.inv.Backpack)
        self.assertEqual(self.shield.Quantity, 1)
        self.assertFalse(self.cat.path.exists())

    def test_safe_f8_keeps_the_second_donor_with_no_new_parts(self):
        self.assertEqual(self.apply(self.plan(only_new=True)), (2, 2))
        self.assertIn(self.dupe, self.inv.Backpack)

    def test_new_stack_count_requires_new_confirmation(self):
        planned = self.plan()
        self.shield.Quantity = 3
        with self.assertRaises(ValueError):
            self.apply(planned)
        self.assertIn(self.shield, self.inv.Backpack)
        self.assertFalse(self.cat.path.exists())
