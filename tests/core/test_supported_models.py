import tempfile
import unittest
from pathlib import Path
from weapon_collector import rules
from weapon_collector.catalog import Catalog

PISTAL = "GD_Weap_Pistol.A_Weapons.Pistol_Bandit_2_Uncommon"
DAHL_SMG = "GD_Weap_SMG.Sight.SMG_Sight_Dahl"
DAHL_PISTOL = "GD_Weap_Pistol.Sight.Pistol_Sight_Dahl"

class SupportedModels(unittest.TestCase):
    def test_pistal_and_sandhawk_are_both_supported_by_exact_balance(self):
        self.assertTrue(rules.is_model(PISTAL))
        self.assertTrue(rules.is_model(PISTAL.lower()))
        self.assertTrue(rules.is_model(rules.MODEL))
        self.assertFalse(rules.is_model(PISTAL.replace("_2_Uncommon", "_3_Rare")))

    def test_a_brand_does_not_share_unlocks_between_weapon_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp)/"catalog.json")
            self.assertTrue(catalog.salvage(rules.MODEL,rules.SLOT,DAHL_SMG,lambda:True))
            self.assertFalse(catalog.can_apply(PISTAL,rules.SLOT,DAHL_PISTOL,[DAHL_PISTOL]))
            self.assertTrue(catalog.salvage(PISTAL,rules.SLOT,DAHL_PISTOL,lambda:True))
            self.assertTrue(catalog.can_apply(PISTAL,rules.SLOT,DAHL_PISTOL,[DAHL_PISTOL]))
