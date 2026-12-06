"""Keep LAN sight swaps exact and apply the existing stock-sight rules."""
import unittest
from unittest.mock import patch

import test_lan_workshop as fixture
from test_swap_retention import Part, ns
from weapon_collector.rules import PISTAL


class LanSight(unittest.TestCase):
    setUp = fixture.LanWorkshop.setUp
    add = fixture.LanWorkshop.add
    remove = fixture.LanWorkshop.remove

    def sight(self, physical_old=False):
        d = self.w.DefinitionData
        self.old = Part('Sight.Jakobs') if physical_old else self.w.stock
        self.new = self.w.sight
        d.SightPartDefinition = self.old
        d.PrefixPartDefinition = Part('Name.Prefix')
        d.TitlePartDefinition = Part('Name.Title')
        names = tuple(k for k in vars(d) if k != '_type')
        d._type = ns(_properties=lambda: tuple(ns(Name=n) for n in names))
        d.BalanceDefinition.RuntimePartListCollection.SightPartData.WeightedParts.append(ns(Part=self.old, bDisabled=False))
        assert self.catalog.salvage(PISTAL, 'Sight', self.new.path, lambda: True)
        self.baseline = self.rt.signature(self.rt.copy_fields(d))
        self.cat0 = self.catalog.path.read_bytes()
        self.session = self.lan.open_session(self.pc, lambda: self.current, self.endpoint)
        self.key = self.rt.inspect_weapon(self.w)

    def swap(self):
        return self.lan.install(self.session, self.key, self.new.path, self.catalog, 'Sight', self.old.path)

    def test_preview_keeps_exact_name_and_does_not_touch_backpack_or_catalog(self):
        self.sight()
        clone = self.lan.preview(self.session, self.key, 'Sight', self.new.path, self.old.path, self.catalog)
        expected = {**self.baseline, 'SightPartDefinition': self.new.path}
        self.assertEqual(self.rt.signature(self.rt.copy_fields(clone.DefinitionData)), expected)
        self.assertEqual(self.inv.Backpack, [self.w])
        self.assertEqual(self.catalog.path.read_bytes(), self.cat0)

    def test_native_install_changes_only_sight_and_does_not_catalog_factory_placeholder(self):
        self.sight()
        validation = []
        self.pc.ValidateWeaponDefinition = lambda data: (validation.append(self.rt.signature(vars(data))), True)[1]
        fresh = self.swap()
        expected = {**self.baseline, 'SightPartDefinition': self.new.path}
        self.assertEqual(self.rt.signature(self.rt.copy_fields(fresh.DefinitionData)), expected)
        self.assertEqual(validation, [self.baseline, expected])
        self.assertEqual(fresh.GetMark(), 2)
        self.assertEqual(self.inv.Backpack, [fresh])
        self.assertEqual(self.catalog.path.read_bytes(), self.cat0)
        self.assertEqual(self.log, ['add', 'remove-original'])

    def test_native_assembly_rejection_blocks_sight_before_mutation(self):
        self.sight()
        self.pc.ValidateWeaponDefinition = lambda data: data.SightPartDefinition is not self.new
        with self.assertRaises(ValueError):
            self.swap()
        self.assertEqual(self.log, [])
        self.assertEqual(self.inv.Backpack, [self.w])
        self.assertEqual(self.catalog.path.read_bytes(), self.cat0)

    def test_catalog_commit_failure_restores_hardware_and_original_name(self):
        self.sight(physical_old=True)
        with patch('weapon_collector.catalog.os.replace', side_effect=OSError('unwritable')):
            with self.assertRaises(OSError):
                self.swap()
        restored, = self.inv.Backpack
        self.assertEqual(self.rt.signature(self.rt.copy_fields(restored.DefinitionData)), self.baseline)
        self.assertEqual(restored.GetMark(), 2)
        self.assertEqual(self.catalog.path.read_bytes(), self.cat0)
        self.assertEqual(self.log, ['add', 'remove-original', 'add', 'remove-staged'])
