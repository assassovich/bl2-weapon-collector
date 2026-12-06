"""LAN: run the existing inventory transaction for every native weapon slot."""
import unittest
from unittest.mock import patch
import test_lan_workshop
from test_swap_retention import Part, Weapon, ns
from weapon_collector.rules import ACCESSORY_SLOTS, PISTAL


class LanAttachments(unittest.TestCase):
    setUp = test_lan_workshop.LanWorkshop.setUp
    add = test_lan_workshop.LanWorkshop.add
    remove = test_lan_workshop.LanWorkshop.remove

    def scenario(self, slot, stock_empty=False):
        d = self.w.DefinitionData
        self.old = Part(f'Parts.{slot}_None' if stock_empty else f'Parts.{slot}_Old')
        self.new = Part(f'Parts.{slot}_New')
        self.denied = Part(f'Parts.{slot}_Disabled')
        self.field = slot+'PartDefinition'
        self.prefix = Part('Name.Original')
        self.derived = Part('Name.AfterNativeDerivation')
        setattr(d, self.field, self.old)
        d.PrefixPartDefinition = self.prefix
        d.TitlePartDefinition = Part('Name.Model')
        names = tuple(n for n in vars(d) if n != '_type')
        d._type = ns(_properties=lambda: tuple(ns(Name=n) for n in names))
        setattr(d.BalanceDefinition.RuntimePartListCollection, slot+'PartData', ns(bEnabled=True, WeightedParts=[
            ns(Part=p, bDisabled=(p is self.denied)) for p in (self.old,self.new,self.denied)]))
        for p in (self.new, self.denied):
            self.assertTrue(self.catalog.salvage(PISTAL, slot, p.path, lambda: True))
        self.cat0 = self.catalog.path.read_bytes()
        self.key = self.rt.inspect_weapon(self.w)
        self.session = self.lan.open_session(self.pc, lambda: self.current, self.endpoint)
        self.slot = slot

    def install(self, part):
        return self.lan.install(self.session,self.key,part.path,self.catalog,self.slot,self.old.path)

    def test_selects_all_native_weapon_attachment_slots_in_stable_order(self):
        self.assertEqual(self.lan.ENABLED_SLOTS, ('Barrel','Grip','Sight','Stock',*ACCESSORY_SLOTS))

    def test_stock_preview_and_install_preserve_name_and_catalog_real_old_part(self):
        self.scenario('Stock')
        clone=self.lan.preview(self.session,self.key,'Stock',self.new.path,self.old.path,self.catalog)
        self.assertIs(clone.DefinitionData.StockPartDefinition,self.new)
        self.assertIs(clone.DefinitionData.PrefixPartDefinition,self.prefix)
        self.assertEqual(self.inv.Backpack,[self.w]); self.assertEqual(self.catalog.path.read_bytes(),self.cat0)
        self.assertFalse(self.install(self.denied)); self.assertEqual(self.log,[])
        result=self.install(self.new)
        self.assertIs(result.DefinitionData.StockPartDefinition,self.new)
        self.assertIs(result.DefinitionData.PrefixPartDefinition,self.prefix)
        self.assertTrue(self.catalog.has(PISTAL,'Stock',self.old.path))

    def accessories(self, slot):
        self.scenario(slot,stock_empty=True)
        original=Weapon.InitializeFromDefinitionData
        def name_from_accessory(w,data,pc,relabel):
            original(w,data,pc,relabel)
            if relabel and getattr(data,self.field) is self.new:
                w.DefinitionData.PrefixPartDefinition=self.derived
        def valid(data):
            return getattr(data,self.field) is self.old or data.PrefixPartDefinition is self.derived
        self.pc.ValidateWeaponDefinition=valid
        with patch.object(Weapon,'InitializeFromDefinitionData',name_from_accessory):
            clone=self.lan.preview(self.session,self.key,slot,self.new.path,self.old.path,self.catalog)
            self.assertIs(clone.DefinitionData.PrefixPartDefinition,self.derived)
            self.assertEqual(self.inv.Backpack,[self.w]); self.assertEqual(self.catalog.path.read_bytes(),self.cat0)
            result=self.install(self.new)
        self.assertIs(getattr(result.DefinitionData,self.field),self.new)
        self.assertIs(result.DefinitionData.PrefixPartDefinition,self.derived)
        self.assertEqual(result.GetMark(),2)
        self.assertEqual(self.log,['add','remove-original'])
        self.assertEqual(self.catalog.path.read_bytes(),self.cat0)

    def test_native_first_accessory_updates_derived_name_but_does_not_catalog_empty_slot(self):
        self.accessories('Accessory1')

    def test_native_second_accessory_uses_same_derived_name_and_placeholder_rules(self):
        self.accessories('Accessory2')

    def test_native_grip_can_change_name_and_preview_must_match_installed(self):
        self.accessories('Grip')
