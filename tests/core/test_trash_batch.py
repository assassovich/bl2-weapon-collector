import importlib, tempfile, types, sys, unittest
from pathlib import Path
from unittest.mock import patch
from test_swap_retention import Weapon, ns
from test_gear_runtime import GearItem
from weapon_collector.catalog import Catalog


class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sdk=types.ModuleType('unrealsdk.unreal'); sdk.WrappedStruct=lambda _,**fields:ns(**fields)
        with patch.dict(sys.modules,{'unrealsdk.unreal':sdk}):cls.wc=importlib.import_module('weapon_collector.runtime')

    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.cat=Catalog(Path(t.name)/'parts.json')
        self.trash=self.gun(41); self.dupe=self.gun(42); self.equipped=self.gun(43,readied=True)
        self.favorite=self.gun(44,mark=2); self.normal=self.gun(45,mark=1); self.mission=self.gun(46); self.mission.IsMissionWeapon=lambda:True
        self.active=self.gun(47); self.nope=ns(Class=ns(Name='WillowUsableItem'),GetMark=lambda:0); self.nope.bReadied=False; self.nope._get_address=lambda:id(self.nope)
        self.shield=GearItem(); self.shield.bReadied=False
        self.inv=ns(Backpack=[self.trash,self.dupe,self.equipped,self.favorite,self.normal,self.mission,self.active,self.shield,self.nope],UpdateBackpackInventoryCount=lambda:None)
        self.inv.RemoveInventoryFromBackpack=self.inv.Backpack.remove; self.inv.AddBackpackInventory=self.inv.Backpack.append
        self.pc=ns(Pawn=ns(Class=ns(Name='WillowPlayerPawn'),Weapon=self.active),WorldInfo=ns(NetMode=0,GRI=None),GetPawnInventoryManager=lambda:self.inv)

    def gun(self,uid,mark=0,readied=False):
        w=Weapon();w.DefinitionData.UniqueId=uid;w.bReadied=readied;w.mark=mark;w.CanInventoryBeDroppedByOwner=lambda:True; w.DefinitionData.BalanceDefinition.RuntimePartListCollection.BarrelPartData=None; w.DefinitionData.BalanceDefinition.RuntimePartListCollection.StockPartData=None;return w

    def plan(self):return self.wc.plan_trash(self.pc,self.cat)

    def test_removes_all_marked_eligible_including_duplicate_and_preserves_equipped(self):
        p=self.plan();self.assertEqual(len(p.entries),3);self.assertEqual(len(p.discoveries),2)
        self.assertEqual(self.wc.salvage_trash(self.pc,p,self.cat),(3,2)); self.assertEqual(len(self.cat.read()),2)
        self.assertEqual(self.inv.Backpack,[self.equipped,self.favorite,self.normal,self.mission,self.active,self.nope])

    def test_already_known_items_are_still_removed_without_catalog_rewrite(self):
        for obj in (self.trash,self.shield):
            for s,part in self.wc.new_parts(obj,self.cat):self.cat.salvage(self.wc.scope(obj),s,part,lambda:True)
        before=self.cat.path.read_bytes(); p=self.plan(); self.assertFalse(p.discoveries)
        self.assertEqual(self.wc.salvage_trash(self.pc,p,self.cat),(3,0)); self.assertEqual(self.cat.path.read_bytes(),before)

    def test_mark_changed_after_dialog_refuses_the_entire_batch(self):
        p=self.plan(); self.trash.mark=1
        with self.assertRaises(ValueError): self.wc.salvage_trash(self.pc,p,self.cat)
        self.assertEqual(len(self.inv.Backpack),9);self.assertFalse(self.cat.path.exists())

    def test_unreadied_at_confirmation_then_equipped_refuses_entire_batch(self):
        p=self.plan(); self.dupe.bReadied=True
        with self.assertRaises(ValueError): self.wc.salvage_trash(self.pc,p,self.cat)
        self.assertEqual(len(self.inv.Backpack),9)
        self.assertFalse(self.cat.path.exists())

    def test_native_second_removal_failure_restores_first_item_and_catalog(self):
        p=self.plan()
        def remove(obj):
            if obj is self.dupe: return
            self.inv.Backpack.remove(obj)
        self.inv.RemoveInventoryFromBackpack=remove
        with self.assertRaises(RuntimeError): self.wc.salvage_trash(self.pc,p,self.cat)
        self.assertEqual(len(self.inv.Backpack),9);self.assertIn(self.trash,self.inv.Backpack); self.assertFalse(self.cat.path.exists())

    def test_catalog_write_failure_restores_every_donor(self):
        p=self.plan()
        with patch('weapon_collector.catalog.os.replace',side_effect=PermissionError('blocked')):
            with self.assertRaises(PermissionError):self.wc.salvage_trash(self.pc,p,self.cat)
        self.assertEqual(len(self.inv.Backpack),9); self.assertFalse(self.cat.path.exists())
