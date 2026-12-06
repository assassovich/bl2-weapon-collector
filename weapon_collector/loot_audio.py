"""Local wishlist chime and active-character BL2 loot dialogue."""
from functools import lru_cache
from io import BytesIO
from math import exp, sin, tau
from struct import pack
from threading import Thread
import wave


def _strike(t, modes):
    if t < 0:
        return 0.0
    return sum(gain * exp(-t / decay) * sin(tau * hz * t) for hz, decay, gain in modes)


_IMPACT = ((1240, .027, .18), (2510, .038, .22), (4140, .018, .15), (6460, .007, .11))
_RING = ((1840, .047, .25), (3230, .036, .17), (5470, .018, .12))
MAX_CUE_BYTES = 350_000
MAX_CUE_SECONDS = 1.7


class LootAudio:
    def __init__(self, warn):
        self.warn = warn
        self.cue_path = None
        self._coin_thread = None
        self._coin_error = None
        self._cue_error = None

    @staticmethod
    def _output(data):
        import winsound

        # SND_MEMORY is synchronous in CPython. Never block a viewport tick.
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)

    def poll(self):
        if self._cue_error is not None:
            err, self._cue_error = self._cue_error, None
            self.warn('custom chime', err)
        if self._coin_error is not None:
            err, self._coin_error = self._coin_error, None
            self.warn('coin sound', err)

    def _load_cue(self):
        if self.cue_path is not None:
            try:
                with self.cue_path.open('rb') as f:
                    data = f.read(MAX_CUE_BYTES + 1)
                if len(data) > MAX_CUE_BYTES:
                    raise ValueError('WAV file is too large')
                with wave.open(BytesIO(data), 'rb') as wav:
                    rate, frames = wav.getframerate(), wav.getnframes()
                    if not (wav.getnchannels() in (1, 2) and wav.getsampwidth() == 2
                            and rate in (22050, 44100, 48000) and 0 < frames <= rate * MAX_CUE_SECONDS):
                        raise ValueError('Expected a short 16-bit PCM WAV (mono or stereo)')
                    if len(wav.readframes(frames)) != frames * wav.getnchannels() * 2:
                        raise ValueError('Truncated WAV data')
                return data
            except FileNotFoundError:
                pass
            except (OSError, EOFError, ValueError, wave.Error) as err:
                self._cue_error = err
        return self.coin_wave()

    def _coin(self):
        try:
            self._output(self._load_cue())
        except (ImportError, OSError, RuntimeError) as err:
            # Only the main thread should report through the engine logger.
            self._coin_error = err

    def play_coin(self):
        self.poll()
        if self._coin_thread is not None and self._coin_thread.is_alive():
            return False
        self._coin_thread = Thread(target=self._coin, name='Weapon Collector coin', daemon=True)
        self._coin_thread.start()
        return True

    @staticmethod
    @lru_cache(maxsize=1)
    def coin_wave():
        """An original double strike with inharmonic metallic modes, not a game sample."""
        rate, frames = 44100, 12348
        pcm = []
        for i in range(frames):
            t = i / rate
            sample = _strike(t, _IMPACT) + _strike(t - .043, _RING)
            tail = min(1., (frames - 1 - i) / 441.)
            pcm.append(round(32767 * sample * tail))
        out = BytesIO()
        with wave.open(out, 'wb') as wav:
            wav.setparams((1, 2, rate, frames, 'NONE', 'not compressed'))
            wav.writeframes(pack(f'<{frames}h', *pcm))
        return out.getvalue()

    @staticmethod
    def play_reaction(pc):
        pawn = pc.Pawn
        if not pawn:
            return False
        # Native tag: GD_Dialog_Player.VOBD_PL_Events.VOBD_PL_UI_Equip_Powerful_Loot.
        # Let the current pawn's dialog groups select the class and voice language.
        globals_ = pawn.GetDialogGlobals()
        component = pawn.GetDialogComponent()
        tag = globals_.DET_RareWeaponEquipped if globals_ else None
        return bool(tag and component and component.TriggerEvent(tag, None, None, None))

    def play(self, pc):
        try:
            self.play_coin()
        except (OSError, RuntimeError) as err:
            self.warn('coin sound', err)
        return self.play_reaction(pc)
