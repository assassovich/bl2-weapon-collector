import unittest

class EngineAdapterContract(unittest.TestCase):
    def test_plan_preserves_identity_level_and_other_parts(self):
        from weapon_collector.rules import calculate_install
        original={"SightPartDefinition":"Bandit", "UniqueId":42,"GameStage":25,"BarrelPartDefinition":"SandHawkSpecial"}
        updated=calculate_install(original,"Dahl", {"Dahl","Bandit"}, {"Dahl"})
        self.assertEqual(updated,{**original,"SightPartDefinition":"Dahl"})
        self.assertEqual(original["SightPartDefinition"],"Bandit")

    def test_locked_or_non_native_sight_cannot_generate_plan(self):
        from weapon_collector.rules import calculate_install
        for choice, unlocked in [("Torgue",{"Torgue"}),("Dahl",set())]:
            with self.assertRaises(ValueError):
                calculate_install({"SightPartDefinition":"Bandit"},choice,{"Dahl","Bandit"},unlocked)

    def test_model_scope_and_solo_host(self):
        from weapon_collector.rules import is_solo, is_model, MODEL
        self.assertTrue(is_model(MODEL.lower()))
        self.assertFalse(is_model(MODEL+"Other"))
        self.assertTrue(is_solo(2,1))
        self.assertFalse(is_solo(2,2))
        self.assertFalse(is_solo(3,1))
