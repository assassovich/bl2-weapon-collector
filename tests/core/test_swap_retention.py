import importlib
import sys
import tempfile
import types
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from weapon_collector.catalog import Catalog
from weapon_collector.rules import PISTAL, MODEL


class Part:
    def __init__(self,path): self.path=path
    def _path_name(self): return self.path


def ns(**fields): return types.SimpleNamespace(**fields)


class Weapon:
    def __init__(self):
        self.Class=ns(Name='WillowWeapon')
        self.grip,self.other=Part('Grip.Original'),Part('Grip.Opened')
        self.stock,self.sight=Part('Sight.Pistol_Sight_None'),Part('Sight.Dahl')
        def table(*parts): return ns(bEnabled=True,WeightedParts=[ns(Part=p,bDisabled=False) for p in parts])
        balance=Part(PISTAL)
        balance.RuntimePartListCollection=ns(GripPartData=table(self.grip,self.other),SightPartData=table(self.stock,self.sight))
        fields=dict(UniqueId=42,GameStage=4,BalanceDefinition=balance,SightPartDefinition=self.stock,GripPartDefinition=self.grip,BarrelPartDefinition=None,StockPartDefinition=None)
        self.DefinitionData=ns(_type=ns(_properties=lambda:[ns(Name=n) for n in fields]),**fields)
        self.mark=2
        self.fail=False

    def _get_address(self): return id(self)
    def StaticCalculateWeaponRarityLevel(self, data): return (3,data)
    def IsMissionWeapon(self): return False
    def GetMark(self): return self.mark
    def SetMark(self,v): self.mark=v
    def InitializeFromDefinitionData(self,fields,pc,relabel):
        for k,v in vars(fields).items(): setattr(self.DefinitionData,k,v)
        if self.fail and self.DefinitionData.GripPartDefinition==self.other:
            self.DefinitionData.GameStage=99


def spawn_fixture(pawn, template):
    import copy
    pawn.Location=pawn.Rotation=None
    def spawn(*_):
        actor=copy.copy(template)
        actor.DefinitionData=copy.copy(template.DefinitionData)
        actor.Destroy=lambda:None
        return actor
    pawn.Spawn=spawn


def add_fixture(pc, inv, template):
    spawn_fixture(pc.Pawn,template)
    def add(data):
        actor=pc.Pawn.Spawn()
        actor.InitializeFromDefinitionData(data,pc,False)
        inv.Backpack.append(actor)
    inv.AddBackpackWeaponFromDefinitionData=inv.AddBackpackItemFromDefinitionData=add


class SwapRetention(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sdk=types.ModuleType('unrealsdk.unreal'); sdk.WrappedStruct=lambda _type, **fields: ns(**fields)
        with patch.dict(sys.modules,{'unrealsdk.unreal':sdk}):
            cls.wc=importlib.import_module('weapon_collector.runtime')

    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.c=Catalog(Path(d.name)/'parts.json'); self.w=Weapon(); self.inv=ns(Backpack=[self.w]); self.pc=ns(Pawn=ns(Class=ns(Name='WillowPlayerPawn')),WorldInfo=ns(NetMode=0,GRI=None),GetPawnInventoryManager=lambda:self.inv)
        self.inv.AddBackpackInventory=self.inv.Backpack.append
        self.inv.RemoveInventoryFromBackpack=self.inv.Backpack.remove
        self.inv.UpdateBackpackInventoryCount=lambda:None
        self.pc.ValidateWeaponDefinition=lambda fields:True
        hooks=patch.dict(sys.modules,{'unrealsdk.hooks':ns(prevent_hooking_direct_calls=nullcontext)})
        hooks.start()
        self.addCleanup(hooks.stop)
        self.c.salvage(PISTAL,'Grip',self.w.other.path,lambda:True)

    def change(self,new,slot='Grip'):
        add_fixture(self.pc,self.inv,self.w)
        fresh=self.wc.install(self.pc,self.wc.inspect_weapon(self.w),new.path,self.c,slot,expected=self.wc.active_parts(self.w)[slot])
        if fresh:self.w=fresh
        return fresh

    def attachment_fixture(self):
        d=self.w.DefinitionData
        blade, damage, empty, bad = map(Part,('Parts.Pistol_Accessory_Bayonet_2',
                                            'Parts.Pistol_Accessory_Tech_2_Damage',
                                            'Parts.Pistol_Accessory_None', 'Parts.Forbidden'))
        d.Accessory1PartDefinition=blade
        d.PrefixPartDefinition=Part('Name.Bayonet')
        d.TitlePartDefinition=Part('Name.UniqueModel')
        names=tuple(name for name in vars(d) if name!='_type')
        d._type=ns(_properties=lambda:tuple(ns(Name=name) for name in names))
        col=d.BalanceDefinition.RuntimePartListCollection
        col.Accessory1PartData=ns(bEnabled=True,WeightedParts=[ns(Part=p,bDisabled=p is bad)
                                                              for p in (blade,damage,empty,bad)])
        col.BarrelPartData=ns(bEnabled=True,WeightedParts=[ns(Part=Part('Barrel.Signature'),bDisabled=False)])
        return blade,damage,empty,bad

    def test_attachment_uses_only_native_slot_choices_and_keeps_signature_barrel_fixed(self):
        blade,damage,empty,bad=self.attachment_fixture()
        def rarity(data):return (4 if data.Accessory1PartDefinition is damage else 3,data)
        self.w.StaticCalculateWeaponRarityLevel=rarity
        self.assertIn('Accessory1',self.wc.slots_for(self.w))
        self.assertEqual(self.wc.active_parts(self.w)['Accessory1'],blade.path)
        self.assertEqual(set(self.wc.options_for(self.w,'Accessory1')),{blade.path,empty.path})
        self.assertEqual(len(self.wc.options_for(self.w,'Barrel')),1)
        self.c.salvage(PISTAL,'Accessory1',bad.path,lambda:True)
        self.assertIsNone(self.wc.replacement(self.w,'Accessory1',bad.path,self.c))

    def test_native_empty_attachment_needs_no_donor_and_bayonet_is_retained(self):
        blade,damage,empty,_=self.attachment_fixture()
        self.assertFalse(self.c.has(PISTAL,'Accessory1',empty.path))
        self.assertIsNone(self.wc.replacement(self.w,'Accessory1',damage.path,self.c))
        self.assertTrue(self.change(empty,'Accessory1'))
        self.assertTrue(self.c.has(PISTAL,'Accessory1',blade.path))
        self.assertIs(self.w.DefinitionData.Accessory1PartDefinition,empty)
        self.assertTrue(self.change(blade,'Accessory1'))
        self.assertFalse(self.c.has(PISTAL,'Accessory1',empty.path))

    def test_attachment_install_uses_engine_reselected_prefix(self):
        blade,damage,_,_=self.attachment_fixture()
        self.c.salvage(PISTAL,'Accessory1',damage.path,lambda:True)
        fresh_prefix=Part('Name.Damage')
        original=Weapon.InitializeFromDefinitionData
        def initialize(actor,fields,pc,relabel):
            original(actor,fields,pc,relabel)
            if relabel and actor.DefinitionData.Accessory1PartDefinition is damage:
                actor.DefinitionData.PrefixPartDefinition=fresh_prefix
        checked=[]
        def validate(fields):
            checked.append(fields.PrefixPartDefinition)
            return fields.Accessory1PartDefinition is damage and fields.PrefixPartDefinition is fresh_prefix
        self.pc.ValidateWeaponDefinition=validate
        with patch.object(Weapon,'InitializeFromDefinitionData',initialize):
            self.assertTrue(self.change(damage,'Accessory1'))
        self.assertIn(fresh_prefix,checked)
        self.assertIs(self.w.DefinitionData.PrefixPartDefinition,fresh_prefix)
        self.assertEqual(self.w.DefinitionData.TitlePartDefinition.path,'Name.UniqueModel')
        self.assertTrue(self.c.has(PISTAL,'Accessory1',blade.path))

    def test_replaced_grip_is_available_after_reopening_backpack_and_catalog(self):
        self.assertTrue(self.change(self.w.other))
        self.inv.Backpack.clear()  # Equipped; the menu can no longer resolve it.
        self.inv.Backpack.append(self.w)
        self.c=Catalog(self.c.path)
        self.assertEqual(dict(self.c.rows(PISTAL,'Grip',self.w.other.path,[self.w.grip.path,self.w.other.path]))[self.w.grip.path],'unlocked')
        self.assertFalse(self.c.has(MODEL,'Grip',self.w.grip.path))
        self.assertTrue(self.change(self.w.grip))
        self.assertIs(self.w.DefinitionData.GripPartDefinition,self.w.grip)
        self.assertEqual(self.w.mark,2)
        self.assertTrue(self.c.has(PISTAL,'Grip',self.w.other.path))

    def test_allowed_slot_part_rejected_for_the_full_weapon_never_touches_backpack_or_catalog(self):
        blade,_,_,_=self.attachment_fixture()
        self.assertIn(self.w.other.path,self.wc.options_for(self.w,'Grip'))
        original=self.w
        previous=self.c.path.read_bytes()
        def fail_if_mutated(_):self.fail('Backpack was written before full validation')
        self.inv.RemoveInventoryFromBackpack=fail_if_mutated
        def validate(fields):
            self.assertIs(fields.Accessory1PartDefinition,blade)
            self.assertIs(fields.GripPartDefinition,original.other)
            return False
        self.pc.ValidateWeaponDefinition=validate
        with self.assertRaises(ValueError):
            self.change(self.w.other)
        self.assertEqual(self.inv.Backpack,[original])
        self.assertEqual(self.c.path.read_bytes(),previous)

    def test_validation_unavailable_is_not_permission_to_write(self):
        del self.pc.ValidateWeaponDefinition
        original=self.w
        previous=self.c.path.read_bytes()
        with self.assertRaises(RuntimeError):
            self.change(self.w.other)
        self.assertEqual(self.inv.Backpack,[original])
        self.assertEqual(self.c.path.read_bytes(),previous)

    def test_stock_no_sight_can_be_restored_after_mounting_a_sight(self):
        self.c.salvage(PISTAL,'Sight',self.w.sight.path,lambda:True)
        self.assertTrue(self.change(self.w.sight,'Sight'))
        self.assertTrue(self.change(self.w.stock,'Sight'))

    def test_catalog_error_rolls_the_swap_back(self):
        before=self.c.path.read_bytes()
        with patch('weapon_collector.catalog.os.replace',side_effect=PermissionError('blocked')):
            with self.assertRaises(PermissionError): self.change(self.w.other)
        self.assertEqual(self.c.path.read_bytes(),before)
        self.assertIs(self.w.DefinitionData.GripPartDefinition,self.w.grip)

    def test_rejected_engine_swap_does_not_unlock_original(self):
        self.w.fail=True
        before=self.c.path.read_bytes()
        with self.assertRaisesRegex(RuntimeError,'замену только одной детали'): self.change(self.w.other)
        self.assertEqual(self.c.path.read_bytes(),before)
        self.assertIs(self.w.DefinitionData.GripPartDefinition,self.w.grip)
        self.assertEqual(self.w.DefinitionData.GameStage,4)

    def test_locked_replacement_does_not_leak_unlock(self):
        self.c.path.unlink()
        self.assertFalse(self.change(self.w.other))
        self.assertFalse(self.c.path.exists())
