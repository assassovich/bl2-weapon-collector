import ast, unittest
from pathlib import Path

class NativeReloadTest(unittest.TestCase):
    def test_derived_weapon_title_does_not_count_as_changed_hardware(self):
        from weapon_collector.rules import physical_fields
        a={'TitlePartDefinition':'Bandit','PrefixPartDefinition':'Prefix','BarrelPartDefinition':'barrel','UniqueId':42,'GameStage':4}
        self.assertEqual(physical_fields(a),physical_fields({**a,'TitlePartDefinition':'Dahl'}))
        self.assertNotEqual(physical_fields(a),physical_fields({**a,'BarrelPartDefinition':'other'}))
