from array import array
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from types import SimpleNamespace
import wave

from weapon_collector import i18n
from weapon_collector.loot_alerts import LootAlerts
from weapon_collector.loot_wishlist import LootSignature
from weapon_collector.part_names import label


PART = 'gd_test.parts.TestGrip'


def make_scan():
    world = SimpleNamespace(_get_address=lambda: 1, GetStreamingPersistentMapName=lambda: 'TestMap')
    rows = []
    pc = SimpleNamespace(WorldInfo=world, GetWillowGlobals=lambda: SimpleNamespace(PickupList=rows))
    notices, warnings = [], []

    def missing_legacy_cue(*_):
        raise ValueError('legacy AkEvent is unavailable')

    sdk = SimpleNamespace(find_object=missing_legacy_cue, logging=SimpleNamespace(warning=warnings.append))
    alerts = LootAlerts(sdk, lambda obj: lambda: obj, None, SimpleNamespace(read=set),
                        SimpleNamespace(read=lambda: {('model', 3, 'Grip', PART.casefold())}),
                        lambda *args: notices.append(args))
    alerts.solo_player = lambda _: True
    alerts.signature = lambda *_: LootSignature('model', 3, (('Grip', PART),))
    alerts._marker = lambda *_: None
    alerts._apply_beam = lambda *_: None

    def drop(address):
        rows.append(SimpleNamespace(_get_address=lambda: address, bDeleteMe=False,
                                    Inventory=SimpleNamespace(_get_address=lambda: address + 10)))

    drop(2)
    return alerts, pc, drop, notices, warnings


class LootAudioIntegrationTest(unittest.TestCase):
    def test_audio_failure_does_not_skip_hud_notification(self):
        alerts, pc, _, notices, warnings = make_scan()

        def fail(_):
            raise RuntimeError('audio backend unavailable')

        alerts.audio.play = fail
        alerts.scan(pc, 10.0)
        self.assertEqual(len(notices), 1)
        self.assertIn('audio backend unavailable', warnings[0])

    def test_simultaneous_matching_drops_each_alert_once_without_overlapping(self):
        alerts, pc, drop, notices, _ = make_scan()
        calls = []
        alerts.audio.play = calls.append
        drop(3)
        alerts.scan(pc, 10.0)
        alerts.scan(pc, 10.5)
        self.assertEqual(calls, [pc])
        alerts.scan(pc, 12.0)
        alerts.scan(pc, 14.0)
        self.assertEqual(calls, [pc, pc])
        self.assertEqual(len(notices), 2)

    def test_disappearing_drop_is_not_announced_from_cooldown_queue(self):
        alerts, pc, drop, notices, _ = make_scan()
        alerts.sound_enabled = lambda: False
        drop(3)
        alerts.scan(pc, 10.0)
        pc.GetWillowGlobals().PickupList.pop()
        alerts.scan(pc, 12.0)
        self.assertEqual(len(notices), 1)

    def test_existing_sound_toggle_mutes_both_layers_without_losing_translated_toast(self):
        prior_language = i18n.language()
        self.addCleanup(i18n.set_language, prior_language)
        for locale in i18n.LOCALES:
            with self.subTest(locale=locale):
                i18n.set_language(locale)
                alerts, pc, _, notices, warnings = make_scan()
                calls = []
                alerts.audio.play = calls.append
                alerts.sound_enabled = lambda: False
                alerts.scan(pc, 10.0)
                self.assertEqual(calls, [])
                self.assertEqual(warnings, [])
                self.assertEqual(notices, [(i18n.tr('wish.title'),
                                            i18n.tr('wish.found', part=label(PART)), 3.0)])


class LootVoiceTest(unittest.TestCase):
    def test_loot_tag_is_triggered_on_each_current_pawns_own_component(self):
        alerts, pc, _, _, _ = make_scan()
        emitted = []
        for character in ('Salvador', 'Maya'):
            tag = object()
            component = SimpleNamespace(TriggerEvent=lambda *args: emitted.append((character, args)) or True)
            pc.Pawn = SimpleNamespace(GetDialogGlobals=lambda: SimpleNamespace(DET_RareWeaponEquipped=tag),
                                      GetDialogComponent=lambda: component)
            self.assertTrue(alerts.audio.play_reaction(pc))
            self.assertEqual(emitted[-1], (character, (tag, None, None, None)))
        self.assertEqual(len(emitted), 2)


class CoinCueTest(unittest.TestCase):
    def test_local_wav_replaces_only_the_chime(self):
        alerts, pc, _, _, warnings = make_scan()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'custom.wav'
            buf = BytesIO()
            with wave.open(buf,'wb') as wav:
                wav.setparams((1, 2, 22050, 0, 'NONE', 'not compressed'))
                wav.writeframes(b'\x08\x01' * 11025)
            path.write_bytes(buf.getvalue())
            alerts.audio.cue_path = path
            captured, reaction = [], []
            alerts.audio._output = captured.append
            alerts.audio.play_reaction = reaction.append
            alerts.audio.play(pc)
            alerts.audio._coin_thread.join(3)
            alerts.audio.poll()
            self.assertEqual(captured, [path.read_bytes()])
            self.assertEqual(reaction, [pc])
            self.assertEqual(warnings, [])

    def test_missing_or_damaged_override_uses_original_coin(self):
        alerts, _, _, _, warnings = make_scan()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'custom.wav'
            alerts.audio.cue_path = path
            captured = []
            alerts.audio._output = captured.append
            for data in (None, b'RIFFbad-WAV', b'\x00' * 400_000):
                if data is not None:
                    path.write_bytes(data)
                self.assertTrue(alerts.audio.play_coin())
                alerts.audio._coin_thread.join(3)
                alerts.audio.poll()
                self.assertFalse(alerts.audio._coin_thread.is_alive())
            self.assertEqual(captured, [alerts.audio.coin_wave()]*3)
            self.assertEqual(len(warnings), 1)
            self.assertIn('custom chime', warnings[0])

    def test_original_cue_is_short_nonclipping_pcm_with_an_impact_and_tail(self):
        alerts, _, _, _, _ = make_scan()
        with wave.open(BytesIO(alerts.audio.coin_wave()), 'rb') as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 44100))
            self.assertEqual(wav.getnframes(), 12348)
            data = array('h', wav.readframes(wav.getnframes()))
        peak = max(map(abs, data))
        self.assertGreater(peak, 6000)
        self.assertLess(peak, 22000)
        self.assertGreater(max(map(abs, data[1764:3528])), 3000)  # second metallic strike
        self.assertLess(max(map(abs, data[-441:])), 150)
        self.assertEqual(data[-1], 0)

    def test_play_queues_only_one_coin_while_the_native_reaction_runs_independently(self):
        alerts, pc, _, _, _ = make_scan()
        entered, complete, reaction = Event(), Event(), []

        def backend(data):
            self.assertEqual(data[:4], b'RIFF')
            entered.set()
            complete.wait(3)

        alerts.audio._output = backend
        alerts.audio.play_reaction = reaction.append
        try:
            alerts.audio.play(pc)
            self.assertTrue(entered.wait(1))
            self.assertEqual(reaction, [pc])
            self.assertFalse(alerts.audio.play_coin())
        finally:
            complete.set()
            if worker := getattr(alerts.audio, '_coin_thread', None):
                worker.join(1)

    def test_unavailable_output_reports_on_poll_without_suppressing_reaction(self):
        alerts, pc, _, _, warnings = make_scan()

        def backend(_):
            raise RuntimeError('output device missing')

        alerts.audio._output = backend
        alerts.audio.play_reaction = lambda _: True
        self.assertTrue(alerts.audio.play(pc))
        alerts.audio._coin_thread.join(3)
        self.assertFalse(alerts.audio._coin_thread.is_alive())
        self.assertEqual(warnings, [])
        alerts.audio.poll()
        self.assertEqual(len(warnings), 1)
        self.assertIn('output device missing', warnings[0])
