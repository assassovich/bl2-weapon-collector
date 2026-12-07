"""Check the shipped catalogs, including loading them through zipimport."""
import ast
import importlib
import json

import string
import sys
import tempfile
import tomllib
import unicodedata
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'pickup_as_trash_vendor'
EXPECTED = {
    'INT': ('en', 'Buy as trash'), 'RUS': ('ru', 'Купить как мусор'),
    'DEU': ('de', 'Als Schrott kaufen'), 'FRA': ('fr', 'Acheter comme camelote'),
    'ESN': ('es', 'Comprar como chatarra'), 'ITA': ('it', 'Compra come rottame'),
    'JPN': ('ja', 'ジャンクとして購入'), 'KOR': ('ko', '잡동사니로 구매'),
    'TWN': ('zh-Hant', '當作廢品購買'),
}
REQUIRED = {'mod.name', 'mod.description', 'radius.name', 'radius.tip',
            'salvage.name', 'salvage.tip', 'on', 'off', 'buy.hint', 'pickup.hint', 'hud.title',
            'hud.totals', 'hud.unconfirmed'}


class LocaleContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / f'{PACKAGE}.sdkmod'
            import subprocess
            subprocess.run([sys.executable, '-B', str(ROOT/'tools'/'build_sdkmods.py'), '--output', tmp],
                           cwd=ROOT, check=True, capture_output=True)
            with ZipFile(archive) as z:
                assert z.testzip() is None
                cls.docs = {Path(n).stem: json.loads(z.read(n)) for n in z.namelist()
                            if n.startswith(PACKAGE+'/locales/') and n.endswith('.json')}
                cls.runtime = ast.parse(z.read(PACKAGE+'/__init__.py'))
                cls.manifest = tomllib.loads(z.read(PACKAGE+'/pyproject.toml').decode())
                # Use the identical zipped module and resources without booting the SDK.
                fixture = Path(tmp) / 'resources.sdkmod'
                with ZipFile(fixture, 'w') as target:
                    target.writestr('fixture/__init__.py', '')
                    for n in z.namelist():
                        if n == PACKAGE+'/i18n.py' or n.startswith(PACKAGE+'/locales/'):
                            target.writestr(n.replace(PACKAGE+'/', 'fixture/', 1), z.read(n))
            sys.path.insert(0, str(fixture))
            cls.addClassCleanup(sys.path.remove, str(fixture))
            cls.addClassCleanup(lambda: [sys.modules.pop(k, None) for k in ('fixture.i18n', 'fixture')])
            cls.module = importlib.import_module('fixture.i18n')
            for code, (locale, _) in EXPECTED.items():
                cls.module.catalog(locale)

    def test_complete_catalogs_and_placeholder_contract(self):
        self.assertEqual(set(self.docs), {loc for loc, _ in EXPECTED.values()})
        for locale, messages in self.docs.items():
            self.assertEqual(set(messages), REQUIRED, locale)
            for key, msg in messages.items():
                self.assertIsInstance(msg, str)
                self.assertTrue(msg.strip())
                fields = {field for _, field, _, _ in string.Formatter().parse(msg) if field is not None}
                self.assertEqual(fields, {'kept', 'dismantled', 'parts'} if key == 'hud.totals' else set(), (locale, key))

    def test_mods_menu_copy_stays_within_the_measured_layout_budget(self):
        # The stock options view shows three description lines and puts the toggle
        # arrows beside the label. These conservative budgets guard against the old
        # clipping/overlap; the actual proportional layout is checked in-game.
        for locale, messages in self.docs.items():
            for key, budget in {'mod.description': 112, 'salvage.name': 24, 'salvage.tip': 112}.items():
                with self.subTest(locale=locale, key=key):
                    columns = sum(2 if unicodedata.east_asian_width(c) in 'FW' else 1
                                  for c in messages[key])
                    self.assertLessEqual(columns, budget)

    def test_native_language_selection_and_fallback(self):
        for code, (locale, hint) in EXPECTED.items():
            with self.subTest(code=code):
                self.assertEqual(self.module.locale_for(code.lower()), locale)
                self.assertEqual(self.module.text('buy.hint', code), hint)
                self.assertIn('31', self.module.text('hud.totals', code, kept=31, dismantled=42, parts=53))
        for code in (None, 'None', 'unknown', '../RUS'):
            self.assertEqual(self.module.text('buy.hint', code), EXPECTED['INT'][1])

    def test_manifest_remains_the_only_runtime_version(self):
        version = self.manifest['project']['version']
        self.assertNotEqual(version, '1.3.0')
        self.assertIn('zip', str(self.module.__spec__.loader).casefold())
        builds = [n for n in ast.walk(self.runtime) if isinstance(n, ast.Call)
                  and isinstance(n.func, ast.Name) and n.func.id == 'build_mod']
        self.assertEqual(len(builds), 1)
        self.assertNotIn('version', [k.arg for k in builds[0].keywords])
