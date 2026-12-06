import tempfile
import unittest
from pathlib import Path

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"catalog.json"
        self.model = "SandHawk"

    def catalog(self):
        from weapon_collector.catalog import Catalog
        return Catalog(self.path)

    def test_confirmed_salvage_persists_exact_model_slot_and_part(self):
        calls = []
        self.assertTrue(self.catalog().salvage(self.model, "Sight", "Dahl", lambda: calls.append("removed") or True))
        self.assertEqual(calls, ["removed"])
        fresh = self.catalog()
        self.assertTrue(fresh.has("sandhawk", "Sight", "dahl"))
        self.assertFalse(fresh.has("AnotherModel", "Sight", "Dahl"))
        self.assertFalse(fresh.has(self.model, "Grip", "Dahl"))
        self.assertFalse(fresh.salvage(self.model, "Sight", "Dahl", lambda: self.fail("duplicate consumed")))

    def test_failed_removal_neither_unlocks_nor_changes_file(self):
        self.assertFalse(self.catalog().salvage(self.model, "Sight", "Dahl", lambda: False))
        self.assertFalse(self.path.exists())

    def test_unfound_and_incompatible_cannot_be_installed(self):
        c = self.catalog()
        c.salvage(self.model, "Sight", "Dahl", lambda: True)
        self.assertEqual(c.rows(self.model, "Sight", "Bandit", ["Dahl", "Bandit", "Maliwan"]),
                         [("Dahl", "unlocked"), ("Bandit", "installed"), ("Maliwan", "locked")])
        self.assertFalse(c.can_apply(self.model, "Sight", "Dahl", ["Bandit"]))
        self.assertFalse(c.can_apply(self.model, "Sight", "Maliwan", ["Maliwan"]))
        self.assertTrue(c.can_apply(self.model, "Sight", "Dahl", ["Dahl"]))

    def test_corrupt_catalog_is_not_overwritten_or_consumed(self):
        self.path.write_text("broken", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.catalog().salvage(self.model, "Sight", "Dahl", lambda: self.fail("donor consumed"))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "broken")

if __name__ == "__main__": unittest.main()
