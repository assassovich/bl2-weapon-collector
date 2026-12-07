"""Field Storage for BL2: the bank and shared stash with no startup load."""
from mods_base import EInputEvent, Game, ModType, ObjectFlags, build_mod, get_pc, hook, keybind
from unrealsdk import find_all, find_object, load_package, logging
from unrealsdk.hooks import Type

from . import i18n
from .storage import BANK, STASH, CALL_ERRORS, StorageAccess, gameplay_identity

TAG = '[Field Storage]'
_pending = None
_locale = 'en'


def _warn(message):
    logging.warning(f'{TAG} {message}')


def _player():
    return get_pc(possibly_loading=True)


def _game_settings():
    try:
        interfaces = [x.GameInterfaceImpl for x in find_all('OnlineSubsystemSteamworks', exact=True)
                      if not str(x.Name).startswith('Default__') and x.GameInterfaceImpl]
        if len(interfaces) == 1:
            return interfaces[0].GetGameSettings('Game')
    except CALL_ERRORS:
        # Steam Game settings can be absent while the native online status is
        # known. Missing settings still fail the System Link check.
        pass
    return None


def _context():
    try:
        pc = _player()
        settings = None
        if pc and pc.Pawn and pc.WorldInfo:
            world = pc.WorldInfo
            remote = int(world.NetMode) == 3
            joined = (int(world.NetMode) == 2 and world.GRI
                      and len(world.GRI.PRIArray) > 1)
            if remote or joined:
                settings = _game_settings()
        return gameplay_identity(pc, settings)
    except CALL_ERRORS:
        return None


def _definition(path):
    try:
        return find_object('GFxMovieDefinition', path)
    except ValueError:
        return None


def _load(package):
    logging.info(f'{TAG} Preparing native storage resources ({package})')
    load_package(package, 0)


def _pin(definition):
    # Pin only the two UI definitions and their outers, not a loaded map.
    obj = definition
    while obj:
        obj.ObjectFlags = int(obj.ObjectFlags) | int(ObjectFlags.KEEP_ALIVE)
        obj = obj.Outer


def _play(expected, path):
    pc = _player()
    if _context() != expected:
        raise RuntimeError('The player or active window changed')
    pc.PlayGfxMovieDefinition(path)


_access = StorageAccess(_context, _definition, _load, _pin, _play, _warn)


def _queue(kind):
    global _pending
    if _pending is None and not _access.busy:
        active = _context()
        if active is not None:
            _pending = (kind, active)


def _clear():
    global _pending
    _pending = None


@keybind('Open bank', 'F10', event_filter=EInputEvent.IE_Pressed,
         display_name=i18n.text('key.bank'), description=i18n.text('help.bank'))
def bank_shortcut():
    _queue(BANK)


@keybind('Open shared stash', 'F11', event_filter=EInputEvent.IE_Pressed,
         display_name=i18n.text('key.stash'), description=i18n.text('help.stash'))
def stash_shortcut():
    _queue(STASH)


def refresh_language(owner):
    global _locale
    try:
        code = str(owner.GetLanguage()).strip()
    except CALL_ERRORS:
        return False
    if not code or code.casefold() == 'none':
        return False
    _locale = i18n.locale_for(code)
    mod.name = i18n.text('mod.name', _locale)
    mod.description = i18n.text('mod.description', _locale)
    for kind, binding in ((BANK, bank_shortcut), (STASH, stash_shortcut)):
        binding.display_name = i18n.text(f'key.{kind}', _locale)
        binding.description_title = binding.display_name
        binding.description = i18n.text(f'help.{kind}', _locale)
    return True


@hook('WillowGame.FrontendGFxMovie:Start', Type.POST_UNCONDITIONAL,
      immediately_enable=True)
def _frontend_language(movie, *_):
    refresh_language(movie)


@hook('WillowGame.WillowGameViewportClient:Tick', Type.POST_UNCONDITIONAL,
      immediately_enable=True)
def _first_language_frame(*_):
    # The SDK may import after the first Frontend Start. Wait for a real
    # controller and a frontend or pawn; do not query objects during import.
    try:
        pc = _player()
        if pc and pc.GFxUIManager and (pc.GetFrontendMovie() or pc.Pawn) and refresh_language(pc):
            _first_language_frame.disable()
    except CALL_ERRORS:
        pass


def _show_failure(expected, reason):
    try:
        pc = _player()
        if _context() != expected:
            return
        hud = pc.GetHUDMovie()
        if hud:
            refresh_language(pc)
            message = i18n.text(reason, _locale)
            hud.ShowWorldDiscovery('', i18n.hud_text(message, _locale), False, False)
    except CALL_ERRORS:
        pass


@hook('WillowGame.WillowGameViewportClient:Tick', Type.POST_UNCONDITIONAL)
def process_shortcut(*_):
    if _pending is None:
        return
    kind, expected = _pending
    _clear()
    result = _access.open(kind, expected)
    if result == 'unavailable_asset':
        _warn('The stock storage definitions are unavailable in this session.')
        _show_failure(expected, 'error.assets')
    elif result == 'open_failed':
        _show_failure(expected, 'error.open')


mod = build_mod(
    name=i18n.text('mod.name'),
    description=i18n.text('mod.description'),
    supported_games=Game.BL2,
    mod_type=ModType.Standard,
    auto_enable=True,
    keybinds=[bank_shortcut, stash_shortcut],
    hooks=[process_shortcut],
    on_disable=_clear,
)
