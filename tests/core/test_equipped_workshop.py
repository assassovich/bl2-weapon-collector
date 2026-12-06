import unittest
from unittest.mock import patch
import test_public_install as fixture


class EquippedWorkshop(unittest.TestCase):
    def add(self,*args):
        fixture.PublicInstall.add(self,*args)
        added=self.inv.Backpack[-1]
        added.CanBeUsedBy=lambda pawn: True
        added.bReadied=False
        added.QuickSelectSlot=0
    remove = fixture.PublicInstall.remove

    def setUp(self):
        fixture.PublicInstall.setUp(self)
        from weapon_collector import equipped_workshop as eq
        self.inv.Backpack.clear()
        self.w.bReadied = True
        self.w.QuickSelectSlot = 1
        self.w.Inventory = None
        self.inv.InventoryChain = self.w
        self.inv.ItemChain = None
        self.inv.GetWeaponInSlot = lambda i: self.inv.InventoryChain if i==1 else None
        self.pawn.Weapon = self.w
        self.inv.ReadyBackpackInventory = self.ready
        self.inv.EquipWeaponFromSlot = lambda i: setattr(self.pawn, 'Weapon', self.inv.GetWeaponInSlot(i))
        self.catalog_path = self.catalog.path.read_bytes()
        self.key = self.rt.inspect_weapon(self.w)
        self.capture = eq.capture(self.pc, self.inv, self.key)

    def ready(self, item, slot):
        self.assertIn(item,self.inv.Backpack)
        original=self.inv.InventoryChain
        self.inv.Backpack.remove(item)
        self.inv.Backpack.append(original)
        self.inv.InventoryChain=item
        original.bReadied=False
        original.QuickSelectSlot=0
        item.bReadied=True
        item.QuickSelectSlot=slot
        item.Inventory=None
        self.pawn.Weapon=None

    def swap(self):
        return self.capture.install(self.scope, self.key, self.w.other.path, self.catalog, 'Grip', self.w.grip.path)

    def scope(self, *, connected=True):
        return self.pc, self.inv

    def test_preview_stays_in_slot_without_catalog_changes(self):
        clone=self.capture.preview(self.scope, self.key, 'Grip', self.w.other.path, self.w.grip.path, self.catalog)
        self.assertEqual(clone.RemoteRole,0)
        self.assertIs(clone.DefinitionData.GripPartDefinition,self.w.other)
        self.assertIs(self.inv.GetWeaponInSlot(1),self.w)
        self.assertIs(self.pawn.Weapon,self.w)
        self.assertEqual(self.inv.Backpack,[])
        self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)

    def test_install_retains_active_slot_and_only_replacement(self):
        fresh=self.swap()
        self.assertIs(self.pawn.Weapon,fresh)
        self.assertIs(self.inv.GetWeaponInSlot(1),fresh)
        self.assertEqual(self.inv.Backpack,[])
        self.assertEqual(fresh.GetMark(),2)
        self.assertEqual(fresh.DefinitionData.UniqueId,42)
        self.assertIs(fresh.DefinitionData.GripPartDefinition,self.w.other)
        self.assertTrue(self.catalog.has(self.key[3],'Grip',self.w.grip.path))

    def test_catalog_failure_re_equips_original(self):
        with patch('weapon_collector.catalog.os.replace',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):self.swap()
        restored=self.inv.GetWeaponInSlot(1)
        self.assertIs(self.pawn.Weapon,restored)
        self.assertEqual(self.inv.Backpack,[])
        self.assertEqual(restored.GetMark(),2)
        self.assertIs(restored.DefinitionData.GripPartDefinition,self.w.grip)
        self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)

    def test_move_out_of_slot_after_preview_blocks_confirm(self):
        self.w.QuickSelectSlot=2
        with self.assertRaises((ValueError,RuntimeError)):self.swap()
        self.assertEqual(self.log,[])

    def test_stock_no_sight_is_not_added_as_a_collected_part(self):
        self.catalog.salvage(self.key[3],'Sight',self.w.sight.path,lambda:True)
        fresh=self.capture.install(self.scope,self.key,self.w.sight.path,self.catalog,'Sight',self.w.stock.path)
        self.assertIs(fresh.DefinitionData.SightPartDefinition,self.w.sight)
        self.assertFalse(self.catalog.has(self.key[3],'Sight',self.w.stock.path))

    def test_requires_free_staging_slot_without_unequipping(self):
        self.inv.GetEmptyBackpackSlots=lambda:0
        with self.assertRaises(ValueError):self.swap()
        self.assertIs(self.inv.GetWeaponInSlot(1),self.w)
        self.assertIs(self.pawn.Weapon,self.w)
        self.assertEqual(self.log,[])

    def test_disconnect_after_stage_preserves_original(self):
        lost=False
        def disconnect():
            nonlocal lost
            lost=True
        self.on_add=disconnect
        def get(*,connected=True):
            if connected and lost:raise ValueError('link lost')
            return self.pc,self.inv
        with self.assertRaises(ValueError):
            self.capture.install(get,self.key,self.w.other.path,self.catalog,'Grip',self.w.grip.path)
        self.assertIs(self.pawn.Weapon,self.w)
        self.assertIs(self.inv.GetWeaponInSlot(1),self.w)
        self.assertEqual(self.inv.Backpack,[])
        self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)
