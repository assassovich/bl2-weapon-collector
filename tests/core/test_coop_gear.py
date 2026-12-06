import unittest
from unittest.mock import patch
import test_public_install as public_fixture
from test_gear_runtime import GearItem
from test_swap_retention import ns


class CoopGear(unittest.TestCase):
    add = public_fixture.PublicInstall.add
    remove = public_fixture.PublicInstall.remove
    kinds = ('WillowShield', 'WillowGrenadeMod', 'WillowArtifact', 'WillowClassMod')

    def setUp(self):
        public_fixture.PublicInstall.setUp(self)
        self.inv.ClientAddItemToBackpack = self.add_item
        self.pc.IsInPublicOnlineGame = lambda: True
        self.pawn.Spawn = lambda *args: self.spawn()

    def spawn(self):
        obj = GearItem(cls=self.kind)
        obj.SetCollision = lambda a, b: None
        obj.Destroy = lambda: None
        obj.ValidateDefinitions = lambda: obj.DefinitionData.BetaItemPartDefinition != self.bad
        return obj

    def add_item(self, data, quantity, mark, ready, location):
        self.assertEqual((quantity, ready, location), (1, False, 14))
        self.log.append('add')
        obj = self.spawn()
        obj.InitializeFromDefinitionData(data, self.pc, False)
        obj.SetMark(mark)
        self.inv.Backpack.append(obj)
        self.on_add()

    def fixture(self, kind):
        from weapon_collector import public_preview
        self.kind = kind
        self.bad = None
        self.w = GearItem(cls=kind)
        self.w.bReadied = False
        self.w.mark = 2
        self.w.cat.PartListCollection.BetaPartData = ns(bEnabled=True, WeightedParts=self.w.d.BetaParts.WeightedParts)
        self.inv.Backpack[:] = [self.w]
        key = self.rt.inspect_weapon(self.w)
        self.catalog.salvage(key[3], 'Beta', self.w.second.path, lambda: True)
        session = public_preview.open_coop_session(self.pc, lambda: self.current)
        self.assertIsNotNone(session)
        return session, key

    def test_preview_and_install_each_non_weapon_class(self):
        for kind in self.kinds:
            with self.subTest(kind=kind):
                session, key = self.fixture(kind)
                self.assertIn('Beta', self.lan.slot_order(self.w))
                before = self.catalog.path.read_bytes()
                clone = session.preview(key, 'Beta', self.w.second.path, self.w.first.path, self.catalog)
                self.assertEqual(clone.RemoteRole, 0)
                self.assertIs(clone.DefinitionData.BetaItemPartDefinition, self.w.second)
                self.assertEqual(self.inv.Backpack, [self.w])
                self.assertEqual(self.catalog.path.read_bytes(), before)
                item = session.install(key, self.w.second.path, self.catalog, 'Beta', self.w.first.path)
                self.assertEqual(self.inv.Backpack, [item])
                self.assertEqual((item.Class.Name, item.GetMark(), item.DefinitionData.UniqueId, item.Quantity), (kind, 2, key[0], 1))
                self.assertIs(item.DefinitionData.BetaItemPartDefinition, self.w.second)
                self.assertTrue(self.catalog.has(key[3], 'Beta', self.w.first.path))

    def test_failed_catalog_write_restores_exact_gear(self):
        session, key = self.fixture('WillowGrenadeMod')
        before = self.catalog.path.read_bytes()
        with patch('weapon_collector.catalog.os.replace', side_effect=OSError('unwritable')):
            with self.assertRaises(OSError):
                session.install(key, self.w.second.path, self.catalog, 'Beta', self.w.first.path)
        item, = self.inv.Backpack
        self.assertEqual(item.GetMark(), 2)
        self.assertIs(item.DefinitionData.BetaItemPartDefinition, self.w.first)
        self.assertEqual(self.catalog.path.read_bytes(), before)

    def test_equipped_and_unvalidated_do_not_mutate(self):
        session, key = self.fixture('WillowShield')
        self.w.bReadied = True
        self.assertFalse(session.install(key, self.w.second.path, self.catalog, 'Beta', self.w.first.path))
        self.w.bReadied = False
        self.bad = self.w.second
        with self.assertRaises((ValueError, RuntimeError)):
            session.install(key, self.w.second.path, self.catalog, 'Beta', self.w.first.path)
        self.assertEqual(self.inv.Backpack, [self.w])
        self.assertEqual(self.log, [])
