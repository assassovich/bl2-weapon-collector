import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {
    "weapon_collector": (42, "weapon-collector"),
    "pickup_as_trash_vendor": (15, "pickup-as-trash-vendor"),
    "field_storage": (13, "field-storage"),
}


class ReleaseLayout(unittest.TestCase):
    def test_builder_uses_the_exact_installable_package_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "tools/build_sdkmods.py"), "--output", tmp],
                cwd=ROOT, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(set(p.stem for p in output.glob("*.sdkmod")), set(PACKAGES))
            before = {p.name: p.read_bytes() for p in output.glob("*.sdkmod")}
            for name, (count, tag_prefix) in PACKAGES.items():
                path = output / f"{name}.sdkmod"
                with self.subTest(package=name), ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    files = archive.namelist()
                    self.assertEqual(len(set(files)), count)
                    self.assertEqual({Path(f).parts[0] for f in files}, {name})
                    self.assertIn(f"{name}/__init__.py", files)
                    manifest = tomllib.loads(archive.read(f"{name}/pyproject.toml").decode())
                    self.assertEqual(manifest["tool"]["sdkmod"]["supported_games"], ["BL2"])
                    version = manifest["project"]["version"]
                    self.assertTrue(manifest["tool"]["sdkmod"]["download"].endswith(f"/download/{tag_prefix}-v{version}/{name}.sdkmod"))
                    for f in files:
                        data = archive.read(f)
                        self.assertEqual(data, (ROOT / f).read_bytes())
                        if f.endswith(".json"):
                            self.assertIsInstance(json.loads(data), dict)
            subprocess.run(
                [sys.executable, "-B", str(ROOT / "tools/build_sdkmods.py"), "--output", tmp],
                cwd=ROOT, check=True, capture_output=True,
            )
            self.assertEqual({p.name: p.read_bytes() for p in output.glob("*.sdkmod")}, before)


if __name__ == "__main__":
    unittest.main()
