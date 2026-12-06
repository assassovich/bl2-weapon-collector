import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from weapon_collector.catalog import Catalog
from weapon_collector.rules import PISTAL


class ResetAndScope(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.c=Catalog(Path(t.name)/'parts.json')
        self.c.salvage(PISTAL,'Sight','gd.sight.dahl',lambda:True)
        self.c.salvage('item|shield|model|def|brand','Alpha','gd.shield.anshin',lambda:True)

    def test_weapon_model_and_rarity_remain_separate(self):
        self.assertTrue(self.c.can_apply(PISTAL,'Sight','gd.sight.dahl',['gd.sight.dahl']))
        self.assertFalse(self.c.can_apply('GD_Weap_Pistol.A_Weapons.Pistol_Bandit_3_Rare','Sight','gd.sight.dahl',['gd.sight.dahl']))
        self.assertFalse(self.c.can_apply('GD_Weap_Pistol.A_Weapons.Pistol_Maliwan_2_Uncommon','Sight','gd.sight.dahl',['gd.sight.dahl']))

    def test_confirmed_reset_is_persistent_with_exact_backup(self):
        old=self.c.path.read_bytes(); n,b=self.c.reset(self.c.read())
        self.assertEqual(n,2); self.assertEqual(b.read_bytes(),old)
        self.assertEqual(Catalog(self.c.path).read(),set())
        self.assertIsNone(self.c.reset(set())[1])

    def test_reset_cannot_erase_discoveries_not_in_confirmation(self):
        expected=self.c.read(); self.c.salvage(PISTAL,'Sight','new',lambda:True)
        before=self.c.path.read_bytes()
        with self.assertRaises(ValueError): self.c.reset(expected)
        self.assertEqual(self.c.path.read_bytes(),before)

    def test_reset_write_failure_keeps_catalog_and_recovery_copy(self):
        before=self.c.path.read_bytes()
        with patch('weapon_collector.catalog.os.replace',side_effect=PermissionError('blocked')):
            with self.assertRaises(PermissionError): self.c.reset(self.c.read())
        self.assertEqual(self.c.path.read_bytes(),before)
        copies=list(self.c.path.parent.rglob('*.bak'))
        self.assertEqual([b.read_bytes() for b in copies],[before])
