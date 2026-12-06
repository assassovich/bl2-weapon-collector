import ast
import json
from pathlib import Path
from string import Formatter
import unittest
from unittest.mock import patch

from weapon_collector import i18n, part_names, rules


class LocaleTests(unittest.TestCase):
    def setUp(self):self.addCleanup(i18n.set_language,i18n.language())

    def test_selects_ue_language_and_falls_back_to_english(self):
        expected={'INT':'en','FRA':'fr','DEU':'de','ITA':'it','ESN':'es','JPN':'ja','RUS':'ru','KOR':'ko','TWN':'zh-Hant','pt-BR':'en','zh-TW':'zh-Hant'}
        for native,want in expected.items():
            with self.subTest(native=native):
                self.assertEqual(i18n.use_game_language(lambda:native),want)
                self.assertEqual(i18n.language(),want)
        self.assertEqual(i18n.use_game_language(lambda:None),'en')

    def test_catalogs_are_complete_and_keep_format_parameters(self):
        root=Path(i18n.__file__).with_name('locales')
        def fields(s):return sorted(k for _,k,_,_ in Formatter().parse(s) if k is not None)
        en=i18n.catalog('en')
        base_keys=set(json.loads((root/'en.json').read_text(encoding='utf8')))
        for loc in i18n.LOCALES:
            with self.subTest(loc=loc):
                self.assertEqual(set(json.loads((root/f'{loc}.json').read_text(encoding='utf8'))),base_keys)
                d=i18n.catalog(loc)
                self.assertEqual(set(d),set(en))
                i18n.set_language(loc)
                for k,v in d.items():
                    self.assertTrue(v.strip(),(loc,k))
                    self.assertEqual(fields(v),fields(en[k]),(loc,k))
                    self.assertEqual(i18n.tr(k,**{field: 2 for field in fields(v)}),v.format(**{field: 2 for field in fields(v)}))
        for path in root.parent.glob('*.py'):
            tree=ast.parse(path.read_text(encoding='utf8'))
            for call in ast.walk(tree):
                if isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='tr' and call.args:
                    key=call.args[0]
                    if isinstance(key,ast.Constant):self.assertIn(key.value,en,(path.name,call.lineno))

    def test_parts_and_slots_follow_language_without_changing_internal_ids(self):
        key='GD_GrenadeMods.Accessory.Accessory_Shock_Grade3'
        self.assertEqual(i18n.use_game_language(lambda:'RUS'),'ru')
        self.assertEqual(part_names.label(key),'Шок III')
        self.assertEqual(rules.SLOTS['Grip'],'Рукоять')
        self.assertEqual(i18n.use_game_language(lambda:'DEU'),'de')
        self.assertEqual(part_names.label(key),'Schock III')
        self.assertEqual(rules.SLOTS['Grip'],'Griff')
        self.assertEqual(part_names.element_badge(key),(1,'III'))
        self.assertTrue(rules.is_model(rules.MODEL))
        self.assertEqual(list(rules.SLOTS),['Sight','Grip','Barrel','Stock','Accessory1','Accessory2'])

    def test_accessories_have_semantic_labels_without_merging_bayonet_variants(self):
        i18n.set_language('ru')
        base='GD_Weap_Pistol.Accessory.Pistol_Accessory_'
        self.assertEqual(rules.SLOTS['Accessory1'],'Обвес')
        self.assertEqual(part_names.label(base+'Bayonet_1'),'Штык I')
        self.assertEqual(part_names.label(base+'Bayonet_2'),'Штык II')
        self.assertEqual(part_names.label(base+'Laser_Double'),'Двойной выстрел')

    def test_font_uses_game_face_for_east_asian_locale(self):
        i18n.set_language('ja')
        self.assertEqual(i18n.ui_font(),'DFGGothicP-W5')
        i18n.set_language('ko')
        cfg='[Fonts]\nWillowBody=Native Korean Face,normal\n'
        self.assertEqual(i18n.ui_font(cfg),'Native Korean Face')
        self.assertEqual(i18n.ui_font(''),'_sans')
        i18n.set_language('ru')
        self.assertEqual(i18n.ui_font(),'WillowBody')

    def test_unknown_native_assets_are_readable_but_exact_ids_are_untouched(self):
        i18n.set_language('en')
        self.assertEqual(part_names.label('GD_Test.Capacitor.Capacitor_Special'), 'Capacitor Special')
