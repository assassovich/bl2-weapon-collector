import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from weapon_collector.catalog import Catalog

class Recovery(unittest.TestCase):
    def test_exception_after_donor_removal_restores_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog=Catalog(Path(tmp)/'catalog.json')
            owned=['Donor']
            def remove():
                owned.clear()
                raise RuntimeError('inventory count refresh failed')
            with self.assertRaises(RuntimeError):
                catalog.salvage('m','s','p',remove,lambda: owned.append('Donor'))
            self.assertEqual(owned,['Donor'])
            self.assertFalse(catalog.path.exists())

    def test_blocked_commit_restores_donor_and_keeps_old_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog=Catalog(Path(tmp)/'catalog.json')
            catalog.salvage('m','s','first',lambda: True)
            restored=[]
            with patch('weapon_collector.catalog.os.replace',side_effect=PermissionError('blocked')):
                with self.assertRaises(PermissionError):
                    catalog.salvage('m','s','second',lambda:True,lambda:restored.append(True))
            self.assertEqual(restored,[True]); self.assertEqual(catalog.read(),{('m','s','first')})
            self.assertEqual([p.name for p in Path(tmp).iterdir()],['catalog.json'])

    def test_stock_no_sight_is_not_a_donor_part(self):
        from weapon_collector.rules import factory_sight
        self.assertTrue(factory_sight('GD_Weap_SMG.Sight.SMG_Sight_None'))
        self.assertFalse(factory_sight('GD_Weap_SMG.Sight.SMG_Sight_Dahl'))
