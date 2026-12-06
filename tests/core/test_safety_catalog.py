import importlib
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from test_swap_retention import Weapon, ns
from weapon_collector import i18n
from weapon_collector.catalog import Catalog


class SafeBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        unreal = types.ModuleType('unrealsdk.unreal')
        unreal.WrappedStruct = lambda _, **fields: ns(**fields)
        with patch.dict(sys.modules, {'unrealsdk.unreal': unreal}):
            cls.runtime = importlib.import_module('weapon_collector.runtime')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.catalog = Catalog(Path(tmp.name) / 'parts.json')
        self.first, self.duplicate = [self.gun(uid) for uid in (12, 13)]
        self.inv = ns(Backpack=[self.first, self.duplicate], UpdateBackpackInventoryCount=lambda: None)
        self.inv.RemoveInventoryFromBackpack = self.inv.Backpack.remove
        self.inv.AddBackpackInventory = self.inv.Backpack.append
        self.pc = ns(Pawn=ns(Class=ns(Name='WillowPlayerPawn'), Weapon=None),
                     WorldInfo=ns(NetMode=0, GRI=None), GetPawnInventoryManager=lambda: self.inv)

    @staticmethod
    def gun(uid):
        w = Weapon()
        w.DefinitionData.UniqueId = uid
        w.mark = 0
        w.bReadied = False
        w.CanInventoryBeDroppedByOwner = lambda: True
        native = w.DefinitionData.BalanceDefinition.RuntimePartListCollection
        native.BarrelPartData = native.StockPartData = None
        return w

    def test_only_first_donor_with_same_new_parts_is_consumed(self):
        plan = self.runtime.plan_trash(self.pc, self.catalog, only_new=True)
        self.assertEqual(len(plan.entries), 1)
        self.assertEqual(plan.no_new, 1)
        self.assertEqual(self.runtime.salvage_trash(self.pc, plan, self.catalog), (1, 1))
        self.assertEqual(self.inv.Backpack, [self.duplicate])

    def test_all_known_donors_remain_without_catalog_rewrite(self):
        normal = self.runtime.plan_trash(self.pc, self.catalog)
        for model, slot, part in normal.discoveries:
            self.catalog.salvage(model, slot, part, lambda: True)
        before = self.catalog.path.stat().st_mtime_ns
        plan = self.runtime.plan_trash(self.pc, self.catalog, only_new=True)
        self.assertEqual(plan.no_new, 2)
        self.assertEqual(self.runtime.salvage_trash(self.pc, plan, self.catalog), (0, 0))
        self.assertEqual(self.inv.Backpack, [self.first, self.duplicate])
        self.assertEqual(self.catalog.path.stat().st_mtime_ns, before)

    def test_donor_with_new_part_is_kept_in_plan_despite_overlap(self):
        self.duplicate.DefinitionData.SightPartDefinition = self.duplicate.DefinitionData.BalanceDefinition.RuntimePartListCollection.SightPartData.WeightedParts[1].Part
        plan = self.runtime.plan_trash(self.pc, self.catalog, only_new=True)
        self.assertEqual(len(plan.entries), 2)
        self.assertEqual(len(plan.discoveries), 2)

    def test_reordered_duplicates_do_not_consume_a_different_donor(self):
        plan = self.runtime.plan_trash(self.pc, self.catalog, only_new=True)
        self.inv.Backpack.reverse()
        with self.assertRaises(ValueError):
            self.runtime.salvage_trash(self.pc, plan, self.catalog)
        self.assertEqual(self.inv.Backpack, [self.duplicate, self.first])
        self.assertFalse(self.catalog.path.exists())


class CatalogBackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.catalog = Catalog(Path(tmp.name) / 'parts.json')

    def unlock(self, part):
        return self.catalog.salvage('model', 'Grip', part, lambda: True)

    def test_auto_backup_is_optional_and_copies_committed_bytes(self):
        self.unlock('before-enable')
        self.assertEqual(self.catalog.list_backups(), [])
        self.catalog.auto_backup = True
        self.unlock('after-enable')
        [backup] = self.catalog.list_backups()
        self.assertEqual(backup.path.read_bytes(), self.catalog.path.read_bytes())
        self.assertFalse(self.unlock('after-enable'))
        self.assertEqual(self.catalog.list_backups(), [backup])

    def test_all_catalog_write_paths_snapshot_after_commit(self):
        self.catalog.auto_backup = True
        self.unlock('donor')
        self.catalog.exchange('model', 'Grip', 'outgoing', lambda: True, lambda: None)
        self.catalog.salvage_batch(self.catalog.read(), [('model', 'Grip', 'batch')], lambda: None, lambda: None)
        self.assertEqual(sorted(len(b.rows) for b in self.catalog.list_backups()), [1, 2, 3])

    def test_rotation_keeps_reset_backup_and_newest_automatic_versions(self):
        self.catalog.auto_backup = True
        self.unlock('initial')
        original = self.catalog.path.read_bytes()
        _, reset_backup = self.catalog.reset(self.catalog.read())
        for n in range(7):
            self.unlock(f'part-{n}')
        backups = self.catalog.list_backups()
        self.assertEqual(sorted(len(b.rows) for b in backups if b.path.name.startswith('auto-')), [3, 4, 5, 6, 7])
        self.assertEqual(reset_backup.read_bytes(), original)
        self.assertIn(reset_backup, {b.path for b in backups})

    def test_rotation_does_not_prune_files_not_created_by_automatic_backup(self):
        self.catalog.auto_backup = True
        self.unlock('initial')
        other = self.catalog.backup_dir / 'auto-personal-copy.bak'
        other.write_bytes(b'manual bytes')
        for n in range(7):
            self.unlock(f'part-{n}')
        self.assertEqual(other.read_bytes(), b'manual bytes')
        self.assertEqual(len(self.catalog.list_backups()), 5)

    def test_backup_failure_does_not_undo_committed_donor(self):
        self.catalog.auto_backup = True
        self.catalog.backup_dir.write_bytes(b'blocks mkdir')
        removed = []
        with self.assertLogs('weapon_collector.catalog', level='WARNING'):
            success = self.catalog.salvage('model', 'Grip', 'part', lambda: not removed.append(True), removed.clear)
        self.assertTrue(success)
        self.assertEqual(removed, [True])
        self.assertTrue(self.catalog.has('model', 'Grip', 'part'))

    def test_failed_catalog_commit_does_not_publish_a_backup(self):
        self.catalog.auto_backup = True
        with patch('weapon_collector.catalog.os.replace', side_effect=PermissionError('blocked')):
            with self.assertRaises(PermissionError):
                self.unlock('not committed')
        self.assertEqual(self.catalog.list_backups(), [])


class CatalogRestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.catalog = Catalog(Path(tmp.name) / 'parts.json', auto_backup=True)
        self.catalog.salvage('model', 'Grip', 'part', lambda: True)
        [self.backup] = self.catalog.list_backups()

    def test_restores_from_reset_backup_without_removing_it(self):
        n, reset = self.catalog.reset(self.catalog.read())
        source = next(b for b in self.catalog.list_backups() if b.path == reset)
        count, _ = self.catalog.restore(source, self.catalog.snapshot())
        self.assertEqual(count, n)
        self.assertEqual(Catalog(self.catalog.path).read(), source.rows)
        self.assertEqual(self.catalog.path.read_bytes(), reset.read_bytes())

    def test_restores_over_corrupt_live_catalog_without_discarding_its_original_bytes(self):
        corrupt = b'\xffbroken live catalog'
        self.catalog.path.write_bytes(corrupt)
        count, saved = self.catalog.restore(self.backup, self.catalog.snapshot())
        self.assertEqual(count, 1)
        self.assertEqual(saved.read_bytes(), corrupt)
        self.assertEqual(self.catalog.path.read_bytes(), self.backup.data)
        self.assertNotIn(saved, {b.path for b in self.catalog.list_backups()})

    def test_missing_live_catalog_can_be_recovered(self):
        self.catalog.path.unlink()
        count, saved = self.catalog.restore(self.backup, self.catalog.snapshot())
        self.assertEqual((count, saved), (1, None))
        self.assertEqual(self.catalog.path.read_bytes(), self.backup.data)

    def test_newer_corrupt_or_unrelated_files_are_not_offered(self):
        bad = {
            'auto-broken.bak': b'\xff',
            'auto-wrong-schema.bak': b'{"schema":2,"parts":[]}',
            'auto-bool-schema.bak': b'{"schema":true,"parts":[]}',
            'before-reset-bad-row.bak': b'{"schema":1,"parts":[["m", "s", 42]]}',
            'other.bak': self.backup.data,
        }
        for name, data in bad.items():
            (self.catalog.backup_dir / name).write_bytes(data)
        self.assertEqual(self.catalog.list_backups(), [self.backup])

    def test_source_modified_after_confirmation_is_rejected(self):
        original = self.catalog.snapshot()
        self.backup.path.write_bytes(b'{"schema":1,"parts":[]}')
        with self.assertRaises(ValueError):
            self.catalog.restore(self.backup, original)
        self.assertEqual(self.catalog.snapshot(), original)

    def test_target_modified_after_confirmation_is_rejected(self):
        original = self.catalog.snapshot()
        self.catalog.salvage('model', 'Grip', 'new', lambda: True)
        newer = self.catalog.snapshot()
        with self.assertRaises(ValueError):
            self.catalog.restore(self.backup, original)
        self.assertEqual(self.catalog.snapshot(), newer)

    def test_failed_atomic_restore_keeps_live_and_recovery_files(self):
        self.catalog.salvage('model', 'Grip', 'new', lambda: True)
        original = self.catalog.snapshot()
        with patch('weapon_collector.catalog.os.replace', side_effect=PermissionError('blocked')):
            with self.assertRaises(PermissionError):
                self.catalog.restore(self.backup, original)
        self.assertEqual(self.catalog.snapshot(), original)
        self.assertEqual(self.backup.path.read_bytes(), self.backup.data)
        copies = list(self.catalog.backup_dir.glob('before-restore-*.bak'))
        self.assertEqual([p.read_bytes() for p in copies], [original])
        self.assertEqual(list(self.catalog.path.parent.glob('*.tmp')), [])


class SafetyMenuTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(i18n.set_language, i18n.language())
        self.native = 'RUS'
        decorate = lambda *a, **k: lambda f: f
        def bool_option(identifier, value, true_text=None, false_text=None, **kw):
            return ns(identifier=identifier, value=value, true_text=true_text, false_text=false_text, **kw)
        stub = ns(ButtonOption=lambda identifier, **kw: ns(identifier=identifier, **kw),
                  BoolOption=bool_option, build_mod=Mock(), command=decorate, get_pc=Mock(), hook=decorate,
                  keybind=lambda *a, **kw: ns(key=a[1], callback=a[2]))
        mocks = {'mods_base': stub, 'mods_base.settings': ns(SETTINGS_DIR=Path(tmp.name)),
                 'ui_utils': ns(OptionBox=Mock(), OptionBoxButton=Mock(), show_hud_message=Mock()),
                 'unrealsdk': ns(logging=Mock(), make_struct=None,
                                 find_object=lambda *a: ns(GetLanguage=lambda: self.native)),
                 'unrealsdk.hooks': ns(Block=object, Type=ns(POST=1, POST_UNCONDITIONAL=2), prevent_hooking_direct_calls=None),
                 'unrealsdk.unreal': ns(WeakPointer=None, WrappedStruct=lambda _, **kw: ns(**kw))}
        path = Path(__file__).resolve().parents[2].joinpath('weapon_collector') / '__init__.py'
        spec = importlib.util.spec_from_file_location('weapon_collector.safety_test_entry', path)
        self.entry = importlib.util.module_from_spec(spec)
        self.entry.__package__ = 'weapon_collector'
        with patch.dict(sys.modules, mocks):
            spec.loader.exec_module(self.entry)
        self.pc = ns(Pawn=None, GetFrontendMovie=lambda: ns(Class=ns(Name='FrontendGFxMovie')))
        self.entry.get_pc.return_value = self.pc
        self.entry.choose = Mock()
        self.options = stub.build_mod.call_args.kwargs['options']

    def test_turning_on_safe_f8_passes_policy_and_reports_saved_donors(self):
        e = self.entry
        self.assertIn(e.safe_f8_option, self.options)
        self.assertFalse(e.safe_f8_option.value)
        e.safe_f8_option.value = True
        e.plan_trash = Mock(return_value=ns(entries=(1,), no_new=2))
        e.salvage_trash = Mock(return_value=(1, 1))
        e.quick_salvage(self.pc)
        e.plan_trash.assert_called_once_with(self.pc, e.CATALOG, only_new=True)
        self.assertIn('Оставлено предметов без новых деталей: 2.', e.show_hud_message.call_args.args[1])
        e.choose.assert_not_called()

    def test_backup_option_applies_to_subsequent_catalog_commits(self):
        e = self.entry
        self.assertIn(e.auto_backup_option, self.options)
        self.assertTrue(e.auto_backup_option.value)
        e.auto_backup_option.value = False
        e.CATALOG.salvage('model', 'Grip', 'without', lambda: True)
        self.assertEqual(e.CATALOG.list_backups(), [])
        e.auto_backup_option.value = True
        e.CATALOG.salvage('model', 'Grip', 'with', lambda: True)
        self.assertEqual(len(e.CATALOG.list_backups()), 1)

    def test_f7_leaves_saved_wishes_alone_for_already_available_parts(self):
        e = self.entry
        e.WISHLIST.toggle('comet',8,'Delta','shock')
        before = e.WISHLIST.snapshot()
        e.actor = Mock(return_value=(self.pc, ns(GetRarityLevel=lambda:9)))
        editor = ns(choice=ns(index=0), rows=[('shock','unlocked')], slot='Delta',
                    key=('key',), cancel_input=Mock(), render=Mock())
        with patch.object(e._runtime,'scope',return_value='comet'):
            e.toggle_wish(editor)
            self.assertEqual(e.WISHLIST.snapshot(),before)
            self.assertEqual(editor.status,e.tr('wish.already'))
            editor.rows[0] = ('corrosive','locked')
            e.toggle_wish(editor)
        self.assertEqual(e.WISHLIST.parts_for('comet',8,'Delta'),{'shock','corrosive'})

    def test_restore_button_requires_explicit_confirmation_before_write(self):
        e = self.entry
        self.assertIn(e.restore_option, self.options)
        e.CATALOG.salvage('model', 'Grip', 'old', lambda: True)
        e.CATALOG.reset(e.CATALOG.read())
        e.restore_option.on_press(e.restore_option)
        actions = e.choose.call_args.args[2]
        actions[0][2]()
        _, _, confirm = e.choose.call_args.args[2][-1]
        self.assertFalse(e.CATALOG.read())
        self.assertIsNone(e.choose.call_args.args[2][0][2])
        confirm()
        self.assertEqual(e.CATALOG.read(), {('model', 'Grip', 'old')})

    def test_restore_rechecks_main_menu_at_confirmation(self):
        e = self.entry
        e.CATALOG.salvage('model', 'Grip', 'old', lambda: True)
        e.CATALOG.reset(e.CATALOG.read())
        e.ask_restore(None)
        e.choose.call_args.args[2][0][2]()
        _, _, confirm = e.choose.call_args.args[2][-1]
        self.pc.Pawn = ns(Class=ns(Name='WillowPlayerPawn'))
        confirm()
        self.assertFalse(e.CATALOG.read())

    def test_stop_searching_clears_all_wishes_only_after_confirmation(self):
        e = self.entry
        option = next(o for o in self.options if o.identifier=='Stop Tracking All Wanted Parts')
        self.assertEqual(option.display_name, 'Перестать искать все детали')
        e.WISHLIST.toggle('comet',8,'Delta','shock')
        e.WISHLIST.toggle('pistol',3,'Grip','maliwan')
        e.CATALOG.salvage('comet','Delta','fire',lambda:True)
        saved, catalog = e.WISHLIST.path.read_bytes(), e.CATALOG.path.read_bytes()
        option.on_press(option)
        title, warning, actions = e.choose.call_args.args
        self.assertIn('2', warning)
        self.assertIsNone(actions[0][2])
        self.assertEqual(e.WISHLIST.path.read_bytes(), saved)
        actions[-1][2]()
        self.assertFalse(e.Wishlist(e.WISHLIST.path).read())
        self.assertEqual(e.CATALOG.path.read_bytes(), catalog)
        backups=list(e.WISHLIST.path.parent.glob('weapon_collector_wishlist-backups/before-reset-*.bak'))
        self.assertEqual([p.read_bytes() for p in backups],[saved])

    def test_stop_searching_rechecks_menu_and_refuses_a_stale_confirmation(self):
        e = self.entry
        option = next(o for o in self.options if o.identifier=='Stop Tracking All Wanted Parts')
        e.WISHLIST.toggle('comet',8,'Delta','shock')
        option.on_press(option)
        confirm=e.choose.call_args.args[2][-1][2]
        self.pc.Pawn = ns(Class=ns(Name='WillowPlayerPawn'))
        confirm()
        self.assertTrue(e.WISHLIST.read())
        self.pc.Pawn = None
        e.WISHLIST.toggle('pistol',3,'Grip','maliwan')
        changed=e.WISHLIST.path.read_bytes()
        confirm()
        self.assertEqual(e.WISHLIST.path.read_bytes(),changed)

    def test_safety_options_refresh_when_the_game_language_changes(self):
        e = self.entry
        names = [e.safe_f8_option.display_name, e.auto_backup_option.display_name, e.restore_option.display_name]
        self.native = 'FRA'
        e.refresh_language()
        actual = [e.safe_f8_option.display_name, e.auto_backup_option.display_name, e.restore_option.display_name]
        for before, after in zip(names, actual, strict=True):
            self.assertNotEqual(before, after)
