"""Run the Weapon Collector contracts without a game or SDK installation."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "weapon_collector"
TESTS = ROOT / "tests" / "core"


def main() -> int:
    # Load the Python modules without running the live SDK registration in __init__.
    spec = importlib.util.spec_from_file_location(
        "weapon_collector", PACKAGE / "__init__.py", submodule_search_locations=[str(PACKAGE)]
    )
    assert spec is not None
    sys.modules["weapon_collector"] = importlib.util.module_from_spec(spec)
    from weapon_collector import i18n

    i18n.set_language("ru")
    suite = unittest.defaultTestLoader.discover(str(TESTS), pattern="test_*.py")
    return int(not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())


if __name__ == "__main__":
    sys.exit(main())
