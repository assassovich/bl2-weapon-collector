"""Run the add-on's bulk, storefront and translation contracts without the SDK."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    sys.path.insert(0, str(ROOT / "pickup_as_trash_vendor"))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests" / "addon"), pattern="test_*.py")
    return int(not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())


if __name__ == "__main__":
    sys.exit(main())
