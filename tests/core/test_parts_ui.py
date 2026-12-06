import tempfile,unittest
from pathlib import Path
from weapon_collector import rules
from weapon_collector.catalog import Catalog

class PartWorkshop(unittest.TestCase):
    def test_actual_loot_balances_supported(self):
        for m in ("GD_Weap_Pistol.A_Weapons.Pistol_Vladof_2_Uncommon", "GD_Weap_Pistol.A_Weapons.Pistol_Jakobs_2_Uncommon"):
            self.assertTrue(rules.is_model(m))

    def test_sightless_donor_can_unlock_a_native_grip_only(self):
        self.assertEqual(rules.salvageable({'Sight':'Pkg.Pistol_Sight_None','Grip':'Pkg.Dahl','Barrel':'Pkg.Fixed'},
            {'Sight':{'Pkg.Pistol_Sight_None','Pkg.Dahl'},'Grip':{'Pkg.Dahl','Pkg.Other'},'Barrel':{'Pkg.Fixed'}}), [('Grip','Pkg.Dahl')])

    def test_bundle_consumes_one_donor_once_and_ignores_already_known_parts(self):
        with tempfile.TemporaryDirectory() as d:
            c=Catalog(Path(d)/'parts.json'); m=rules.PISTAL; calls=[]
            c.salvage(m,'Sight','Dahl',lambda:True)
            supply=[('Sight','Dahl'),('Grip','Bandit'),('Barrel','Dahl')]
            self.assertEqual(c.salvage_parts(m,supply,lambda:calls.append(1) or True),[('Grip','Bandit'),('Barrel','Dahl')])
            self.assertEqual(c.salvage_parts(m,supply,lambda:self.fail('duplicate donor consumed')),[])
            self.assertEqual(calls,[1]); self.assertFalse(c.has(rules.MODEL,'Grip','Bandit'))
