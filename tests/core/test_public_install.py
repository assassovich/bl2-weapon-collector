import unittest
from unittest.mock import patch

import test_public_preview as fixtures
from weapon_collector.rules import PISTAL


class PublicInstall(unittest.TestCase):
    add = fixtures.PublicGuest.add
    remove = fixtures.PublicGuest.remove
    opening = fixtures.PublicGuest.opening

    def setUp(self):
        fixtures.PublicGuest.setUp(self)
        spawn = self.pawn.Spawn
        def local(*args):
            clone = spawn(*args)
            clone.RemoteRole = 2
            clone.SetCollision = lambda a, b: setattr(clone, 'collision', (a, b))
            init = clone.InitializeFromDefinitionData
            def initialize(*xyz):
                if xyz[2]:
                    self.assertEqual((clone.RemoteRole, clone.collision), (0, (False, False)))
                return init(*xyz)
            clone.InitializeFromDefinitionData = initialize
            return clone
        self.pawn.Spawn = local

    def swap(self, session=None):
        if session is None:
            self.pc.IsInPublicOnlineGame = lambda: True
            session = self.opening()
        return session.install(self.rt.inspect_weapon(self.w), self.w.other.path,
                               self.catalog, 'Grip', self.w.grip.path)

    def unchanged(self):
        self.assertEqual(self.inv.Backpack, [self.w])
        self.assertEqual(self.catalog.path.read_bytes(), self.catalog_path)

    def test_guest_installs_unlocked_grip_with_same_id_and_mark(self):
        out = self.swap()
        self.assertNotEqual(out, self.w)
        self.assertEqual(self.inv.Backpack, [out])
        self.assertIs(out.DefinitionData.GripPartDefinition, self.w.other)
        self.assertEqual(out.DefinitionData.UniqueId, 42)
        self.assertEqual(out.GetMark(), 2)
        self.assertEqual(self.log, ['add', 'remove-original'])
        self.assertTrue(self.catalog.has(PISTAL, 'Grip', self.w.grip.path))

    def test_session_change_between_preview_and_confirm_refuses(self):
        self.pc.IsInPublicOnlineGame = lambda: True
        session = self.opening()
        self.pc.WorldInfo.GRI.PRIArray = (*self.ids, object())
        with self.assertRaises(ValueError):
            self.swap(session)
        self.unchanged()
        self.assertEqual(self.log, [])

    def test_disconnect_after_add_removes_only_the_staged_copy(self):
        self.on_add = lambda: setattr(self.pc.WorldInfo, 'NetMode', 2)
        with self.assertRaises(ValueError):
            self.swap()
        self.unchanged()
        self.assertEqual(self.log, ['add', 'remove-staged'])

    def test_readied_target_is_never_replaced(self):
        self.w.bReadied = True
        self.assertFalse(self.swap())
        self.unchanged()
        self.assertEqual(self.log, [])

    def test_full_backpack_refuses_without_writes(self):
        self.inv.GetEmptyBackpackSlots = lambda: 0
        with self.assertRaises(ValueError):
            self.swap()
        self.unchanged()
        self.assertEqual(self.log, [])

    def test_catalog_failure_restores_old_signature_and_mark(self):
        with patch('weapon_collector.catalog.os.replace', side_effect=OSError('unwritable')):
            with self.assertRaises(OSError):
                self.swap()
        old, = self.inv.Backpack
        self.assertIs(old.DefinitionData.GripPartDefinition, self.w.grip)
        self.assertEqual(old.DefinitionData.UniqueId, 42)
        self.assertEqual(old.GetMark(), 2)
        self.assertEqual(self.catalog.path.read_bytes(), self.catalog_path)
        self.assertEqual(self.log, ['add', 'remove-original', 'add', 'remove-staged'])

    def test_native_validation_refusal_does_not_change_backpack(self):
        self.pc.ValidateWeaponDefinition = lambda item: item.GripPartDefinition == self.w.grip
        with self.assertRaises(ValueError):
            self.swap()
        self.unchanged()
        self.assertEqual(self.log, [])
