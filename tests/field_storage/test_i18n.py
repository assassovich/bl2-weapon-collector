"""Contract for the text actually included in the installable SDK archive."""
from contextlib import contextmanager
from importlib import import_module, invalidate_caches
from pathlib import Path
from zipfile import ZipFile
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))


@contextmanager
def packaged_module():
    with TemporaryDirectory() as d:
        package = import_module('build_sdkmods').build('field_storage', Path(d))
        stubs = {name: ModuleType(name) for name in ('mods_base', 'unrealsdk', 'unrealsdk.hooks')}
        modbase, sdk, hooks = stubs.values()
        def forbidden(*_args, **_kwargs):
            raise AssertionError('Engine access during module import')
        def decorator(identifier, key=None, **kw):
            def apply(fn):
                fn.identifier = identifier
                fn.key = key
                fn.display_name = kw.get('display_name', identifier)
                fn.description_title = kw.get('description_title', fn.display_name)
                fn.description = kw.get('description', '')
                return fn
            return apply
        modbase.keybind = modbase.hook = decorator
        modbase.Game = SimpleNamespace(BL2='BL2')
        modbase.ModType = SimpleNamespace(Standard='Standard')
        modbase.EInputEvent = SimpleNamespace(IE_Pressed=0)
        modbase.ObjectFlags = SimpleNamespace(KEEP_ALIVE=1)
        modbase.get_pc = sdk.find_all = sdk.find_object = sdk.load_package = forbidden
        modbase.build_mod = lambda **kw: SimpleNamespace(**kw)
        sdk.logging = SimpleNamespace(info=lambda _: None, warning=lambda _: None)
        hooks.Type = SimpleNamespace(PRE=0, POST=1, POST_UNCONDITIONAL=2)
        with patch.dict(sys.modules, stubs), patch.object(sys, 'path', [str(package), *sys.path]):
            invalidate_caches()
            yield import_module('field_storage'), package


class LocalizationContract(unittest.TestCase):
    def test_frontend_language_updates_installed_name_and_keeps_binding_ids(self):
        with packaged_module() as (addon, package):
            self.assertTrue(addon.__file__.startswith(str(package)))
            self.assertTrue(hasattr(addon, 'refresh_language'), 'No language-aware frontend hook')
            addon.refresh_language(SimpleNamespace(GetLanguage=lambda: 'RUS'))
            self.assertEqual(addon.mod.name, 'Полевое хранилище')
            self.assertEqual(addon.bank_shortcut.display_name, 'Открыть банк')
            self.assertEqual(addon.stash_shortcut.display_name, 'Открыть тайник')
            self.assertEqual((addon.bank_shortcut.identifier, addon.stash_shortcut.identifier),
                             ('Open bank', 'Open shared stash'))
            self.assertEqual((addon.bank_shortcut.key, addon.stash_shortcut.key), ('F10', 'F11'))

    def test_exact_package_translates_every_surface_in_all_nine_game_languages(self):
        rows = {'INT': 'en', 'RUS': 'ru', 'DEU': 'de', 'FRA': 'fr', 'ITA': 'it', 'ESN': 'es',
                'JPN': 'ja', 'KOR': 'ko', 'TWN': 'zh-Hant'}
        keys = {'mod.name', 'mod.description', 'key.bank', 'key.stash', 'help.bank', 'help.stash',
                'error.assets', 'error.open'}
        with packaged_module() as (addon, package), ZipFile(package) as archive:
            names = {name for name in archive.namelist() if '/locales/' in name}
            self.assertEqual(names, {f'field_storage/locales/{code}.json' for code in rows.values()})
            addon.bank_shortcut.key = 'F7'
            for native, locale in rows.items():
                with self.subTest(native=native):
                    self.assertTrue(addon.refresh_language(SimpleNamespace(GetLanguage=lambda: native)))
                    catalog = addon.i18n.catalog(locale)
                    self.assertEqual(addon.i18n.locale_for(native), locale)
                    self.assertEqual(set(catalog), keys)
                    self.assertTrue(all(isinstance(x, str) and x.strip() and '<' not in x for x in catalog.values()))
                    self.assertEqual(addon.mod.name, catalog['mod.name'])
                    self.assertEqual(addon.mod.description, catalog['mod.description'])
                    for kind, bind in zip(('bank','stash'), addon.mod.keybinds, strict=True):
                        self.assertEqual(bind.display_name, catalog[f'key.{kind}'])
                        self.assertEqual(bind.description, catalog[f'help.{kind}'])
                    self.assertEqual(addon.bank_shortcut.key, 'F7')
                    if native != 'INT':
                        self.assertTrue(all(value != addon.i18n.catalog('en')[key] for key, value in catalog.items()))
            self.assertEqual(addon.i18n.locale_for('zh_TW'), 'zh-Hant')
            self.assertEqual(addon.i18n.text('error.assets', 'unknown'), addon.i18n.text('error.assets', 'INT'))
            self.assertIn('DFGGothicP-W5', addon.i18n.hud_text('金庫', 'ja'))


if __name__ == '__main__':
    unittest.main()
