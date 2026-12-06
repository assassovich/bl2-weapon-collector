import unittest
from types import SimpleNamespace
from unittest.mock import patch


def stat(label, value, aux=''):
    return SimpleNamespace(LabelText=label, ValueText=value, AuxText=aux)


class NativeCardTests(unittest.TestCase):
    def test_reads_visible_shield_stats_without_retaining_native_rows(self):
        from weapon_collector import comparison

        context = object()
        rows = [stat('Ёмкость', '<font color="#99ff99">1234</font>'),
                stat('Задержка&nbsp;зарядки', '2,45', 'с'), stat('Тип', 'Щит')]

        class Shield:
            def GetInventoryStatNumberData(self, Stats, CompareAgainstThing, WPCContext):
                self.assert_call = Stats, CompareAgainstThing, WPCContext
                return ..., rows

        shield = Shield()
        snapshot = comparison.snapshot_card(shield, context)
        rows[0].ValueText = '999'
        self.assertEqual(shield.assert_call, ([], None, context))
        self.assertEqual(snapshot, (('Ёмкость', '1234'), ('Задержка зарядки', '2,45 с')))

    def test_stripping_native_inline_markup_preserves_numeric_format(self):
        from weapon_collector.comparison import snapshot_card

        item = SimpleNamespace(GetInventoryStatNumberData=lambda *_: (
            ..., [stat('Bonus', '+<font color="#99ff99">12,5</font>%')]))
        self.assertEqual(snapshot_card(item, object()), (('Bonus', '+12,5%'),))

    def test_optional_datastore_lookup_does_not_hide_unrelated_plain_stats(self):
        from weapon_collector.comparison import snapshot_card

        item = SimpleNamespace(GetInventoryStatNumberData=lambda *_: (
            ..., [stat('Capacity', '100'), stat('Rate', '5')]))
        self.assertEqual(snapshot_card(item, object(), object()), (('Capacity', '100'), ('Rate', '5')))


class ComparisonTests(unittest.TestCase):
    def test_only_differences_are_aligned_by_native_label(self):
        from weapon_collector.comparison import changed_stats

        before = (('Урон', '100 × 2'), ('Скорострельность', '4,0'), ('Шанс шлака', '15%'))
        after = (('Скорострельность', '4,0'), ('Урон', '100 × 3'), ('Шанс шока', '15%'))
        self.assertEqual(changed_stats(before, after), (
            ('Урон', '100 × 2', '100 × 3'),
            ('Шанс шлака', '15%', None),
            ('Шанс шока', None, '15%'),
        ))

    def test_unavailable_native_stats_are_not_reported_as_removed(self):
        from weapon_collector.comparison import compare_items

        old = SimpleNamespace(GetInventoryStatNumberData=lambda *_: (..., [stat('Damage', '100')]))
        with self.subTest('getter not exposed'):
            self.assertIsNone(compare_items(old, object(), object()))
        with self.subTest('no player context'):
            self.assertIsNone(compare_items(old, old, None))

    def test_datastore_markup_resolves_to_visible_class_mod_label(self):
        from weapon_collector.comparison import compare_items

        def actor(value):
            return SimpleNamespace(GetInventoryStatNumberData=lambda *_: (
                ..., [stat('<Binding:SkillName>', value), stat('Cooldown', '9%')]))

        movie = SimpleNamespace(ResolveDataStoreMarkup=lambda label: label.replace('<Binding:SkillName>', '加速'))
        self.assertEqual(compare_items(actor('+3'), actor('+4'), object(), movie), (('加速', '+3', '+4'),))
        self.assertEqual(compare_items(actor('+3'), actor('+3'), object(), movie), ())

    def test_ambiguous_duplicate_labels_are_not_paired(self):
        from weapon_collector.comparison import changed_stats

        before = (('Bonus', '10%'), ('Bonus', '15%'), ('Radius', '80'))
        after = (('Bonus', '10%'), ('Radius', '90'))
        self.assertEqual(changed_stats(before, after), (('Radius', '80', '90'),))
        self.assertIsNone(changed_stats(before[:2], after[:1]))


class ComparisonLayoutTests(unittest.TestCase):
    def test_all_parts_use_the_space_above_the_footer_without_a_comparison_band(self):
        from weapon_collector.visual_model import layout

        for aspect in (4/3, 16/9, 21/9):
            with self.subTest(aspect=aspect):
                panel = layout(1280, 720, aspect, 27, 8)
                self.assertFalse(hasattr(panel,'comparison'))
                self.assertGreater(panel.w-(panel.install.x+panel.install.w+8)-18, 100)
                for i, row in enumerate(panel.rows):
                    self.assertLessEqual(row.y+row.h, panel.footer_y)
                    self.assertEqual(panel.hit(panel.x+row.x+5, panel.y+row.y+5), ('row', i))

    def test_comparison_passes_preview_and_baseline_to_the_stock_card(self):
        from weapon_collector.comparison import show_native_comparison
        calls=[]
        movie=SimpleNamespace(ItemCard=SimpleNamespace(SetItemCardEx=lambda *args:calls.append(args)))
        pc, preview, baseline=object(),object(),object()
        show_native_comparison(movie,pc,preview,baseline)
        self.assertEqual(calls,[(pc,preview,baseline,0,0)])
        show_native_comparison(movie,pc,preview,None)
        self.assertEqual(len(calls),1)


class EditorComparisonTests(unittest.TestCase):
    def setUp(self):
        from test_workshop_redraw import Clip, ui
        from weapon_collector import i18n

        previous = i18n.language()
        i18n.set_language('ru')
        self.addCleanup(i18n.set_language, previous)
        root = Clip()
        movie = SimpleNamespace(bIsUsingFlashMouse=False, SendMousePos=lambda: None,
                                GetVariableObject=lambda _: root,
                                GetVariableNumber=lambda key: 1280 if key.endswith('width') else 720)

        def as_call(clip, name, *args):
            if name == 'createTextField':
                text = clip.CreateEmptyMovieClip(args[0], args[1])
                text.position = args[2], args[3]
                text.SetString = lambda _, value: setattr(text, 'value', value)
            elif name == 'removeMovieClip':
                clip.remove()

        for stub in (patch.object(ui, 'as_call', as_call), patch.object(ui, 'game_window', return_value=None)):
            stub.start()
            self.addCleanup(stub.stop)
        self.preview_calls = []
        self.editor = ui.Editor(movie, ('item',), (('a', 'Деталь'), ('b', 'Элемент')),
                                lambda *_: ((('Старая', 'installed'), ('Новая', 'locked'),
                                            ('Доступная', 'unlocked')), 'Старая'),
                                lambda part: part, self.preview, lambda *_: ('new_item',))

    def preview(self, key, slot, part, current):
        self.preview_calls.append(part)
        return (('Ёмкость', '100', '120'),) if part is not None else None

    def texts(self):
        from html import unescape
        return {unescape(o.value.partition('>')[2].rpartition('<')[0]): o.position
                for o in self.editor.clip.GetObject('controls').children.values() if hasattr(o, 'value')}

    def test_only_locked_wanted_parts_have_stars_after_catalog_reload(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from weapon_collector.catalog import Catalog
        from weapon_collector.loot_wishlist import Wishlist
        from weapon_collector.i18n import tr

        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'catalog.json'
            wishes = Wishlist(Path(tmp)/'wishlist.json')
            model, current = 'item|fastball', 'accessory_incendiary_grade3'
            obtained, missing = 'accessory_shock_grade2', 'accessory_shock_grade3'
            for part in (current, obtained, missing):
                wishes.toggle(model,8,'a',part)
            ed = self.editor
            ed.wished_rows = lambda slot: Wishlist(wishes.path).parts_for(model,9,slot)
            ed.rows_for = lambda _,slot: (Catalog(path).rows(model,slot,current,[current,obtained,missing]),current)
            def rows_with_status(state):
                tag = tr('state.'+state).upper()+'</font>'
                return [o.value for o in ed.clip.GetObject('controls').children.values()
                        if hasattr(o,'value') and o.value.endswith(tag)]
            ed.reload()
            locked = rows_with_status('locked')
            self.assertEqual(len(locked),2)
            self.assertTrue(all('color="#ff78cf">* ' in row for row in locked))
            self.assertTrue(Catalog(path).salvage(model,'a',obtained,lambda:True))
            ed.reload()
            row, = rows_with_status('unlocked')
            self.assertIn(f'color="#acedaf">{tr("state.unlocked").upper()}</font>',row)
            row, = rows_with_status('installed')
            self.assertNotIn('>* ',row)
            row, = rows_with_status('locked')
            self.assertIn('color="#ff78cf">* ',row)
            self.assertIn(obtained, wishes.parts_for(model,9,'a'))

    def test_locked_preview_delegates_to_native_card_without_duplicate_text(self):
        self.editor.pick(1)
        texts = self.texts()
        self.assertEqual(self.preview_calls,['Новая'])
        self.assertFalse({'До','После','Ёмкость','100','120'} & texts.keys())
        self.assertIsNone(self.editor.choice.installable(self.editor.rows))

    def test_reset_and_switch_restore_the_original_preview(self):
        for clear in (lambda: self.editor.key_event('BackSpace', 0), lambda: self.editor.switch(1)):
            self.editor.pick(2)
            clear()
            self.assertEqual(self.preview_calls[-2:],['Доступная',None])
