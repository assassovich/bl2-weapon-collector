"""Barrel-only extensions to the existing isolated LAN workshop tests."""
from unittest.mock import patch
import unittest
import test_lan_workshop as fixture
from test_swap_retention import Part, Weapon, ns
from weapon_collector.rules import PISTAL


class LanBarrel(unittest.TestCase):
    setUp=fixture.LanWorkshop.setUp
    add=fixture.LanWorkshop.add
    remove=fixture.LanWorkshop.remove

    def barrel(self):
        d=self.w.DefinitionData
        self.old,self.new,self.forbidden=map(Part,('Barrel.Stock','Barrel.Alternate','Barrel.Banned'))
        d.BarrelPartDefinition=self.old
        d.PrefixPartDefinition=Part('Name.StartPrefix')
        d.TitlePartDefinition=Part('Name.StartTitle')
        names=tuple(n for n in vars(d) if n!='_type')
        d._type=ns(_properties=lambda:tuple(ns(Name=n) for n in names))
        d.BalanceDefinition.RuntimePartListCollection.BarrelPartData=ns(bEnabled=True,WeightedParts=[ns(Part=p,bDisabled=p is self.forbidden) for p in (self.old,self.new,self.forbidden)])
        self.catalog.salvage(PISTAL,'Barrel',self.new.path,lambda:True)
        self.catalog.salvage(PISTAL,'Barrel',self.forbidden.path,lambda:True)
        self.cat0=self.catalog.path.read_bytes()

    def swap(self,part):
        return self.lan.install(self.lan.open_session(self.pc,lambda:self.current,self.endpoint),self.rt.inspect_weapon(self.w),part.path,self.catalog,'Barrel',self.old.path)

    def test_barrel_passes_engine_derived_prefix_and_title_to_full_validation(self):
        self.barrel()
        original=Weapon.InitializeFromDefinitionData
        prefix,title=Part('Name.NewPrefix'),Part('Name.NewTitle')
        def derive(w,fields,pc,relabel):
            original(w,fields,pc,relabel)
            if relabel and fields.BarrelPartDefinition is self.new:
                w.DefinitionData.PrefixPartDefinition=prefix
                w.DefinitionData.TitlePartDefinition=title
        checks=[]
        def validator(data):
            checks.append(data.BarrelPartDefinition)
            return data.BarrelPartDefinition is self.old or (data.PrefixPartDefinition is prefix and data.TitlePartDefinition is title)
        self.pc.ValidateWeaponDefinition=validator
        with patch.object(Weapon,'InitializeFromDefinitionData',derive):
            fresh=self.swap(self.new)
        self.assertTrue(fresh)
        self.assertEqual(checks,[self.old,self.new])
        d=fresh.DefinitionData
        self.assertEqual((d.BarrelPartDefinition,d.PrefixPartDefinition,d.TitlePartDefinition),(self.new,prefix,title))
        self.assertEqual((d.UniqueId,d.GameStage,fresh.GetMark()),(42,4,2))
        self.assertTrue(self.catalog.has(PISTAL,'Barrel',self.old.path))

    def test_disabled_native_barrel_cannot_be_installed_even_if_catalog_knows_it(self):
        self.barrel()
        self.assertFalse(self.swap(self.forbidden))
        self.assertEqual(self.log,[])
        self.assertEqual(self.inv.Backpack,[self.w]);self.assertEqual(self.catalog.path.read_bytes(),self.cat0)

    def test_barrel_that_changes_rarity_cannot_be_installed(self):
        self.barrel()
        self.w.StaticCalculateWeaponRarityLevel=lambda data:(4 if data.BarrelPartDefinition is self.new else 3,data)
        self.assertFalse(self.swap(self.new))
        self.assertEqual(self.log,[])
        self.assertEqual(self.inv.Backpack,[self.w]);self.assertEqual(self.catalog.path.read_bytes(),self.cat0)

    def test_mismatch_in_native_names_refuses_before_removing_original(self):
        self.barrel()
        orig_add=self.inv.ClientAddWeaponToBackpack
        def stripped(data,*a):
            orig_add(data,*a)
            self.inv.Backpack[-1].DefinitionData.TitlePartDefinition=Part('Name.Incorrect')
        self.inv.ClientAddWeaponToBackpack=stripped
        with self.assertRaises((RuntimeError,ValueError)):
            self.swap(self.new)
        self.assertIn(self.w,self.inv.Backpack)
        self.assertEqual(self.catalog.path.read_bytes(),self.cat0)
        self.assertNotIn('remove-original',self.log)
        self.assertEqual(self.inv.Backpack,[self.w])
