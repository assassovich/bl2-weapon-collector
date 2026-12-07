"""Guarded access to the game's real storage menus; no inventory edits."""

BANK = 'bank'
STASH = 'stash'
DEFINITIONS = {
    BANK: 'UI_TwoPanelInterface.BankDef',
    STASH: 'UI_TwoPanelInterface.StashDef',
}
# Verified on the BL2 build: this resource provides both definitions without
# loading Glacial_P, the native startup-crash path. Do not add a map fallback.
GAME_ASSETS = ('Glacial_Dynamic',)
CALL_ERRORS = (AttributeError, RuntimeError, TypeError, ValueError)
HUD_MOVIES = frozenset(('WillowHUDGFxMovie', 'EchoVersionGFxMovie'))


def gameplay_identity(pc, game_settings=None):
    """Accept solo, System Link, or a native public lobby for the local player."""
    if not pc or not pc.Pawn:
        return None
    pawn, world, player = pc.Pawn, pc.WorldInfo, pc.PlayerReplicationInfo
    if not (pawn.Class.Name == 'WillowPlayerPawn' and world and player and pawn.GetHealth() > 0
            and not pc.IsPaused() and not pc.IsLoadingMoviePlaying() and not pc.bCinematicMode
            and pc.IsLocalPlayerController()):
        return None
    mode, role = int(world.NetMode), int(pc.Role)
    if (mode, role) not in ((0, 3), (2, 3), (3, 2)):
        return None
    public = bool(pc.IsInPublicOnlineGame())
    session = ()
    gri = world.GRI if mode in (2, 3) else None
    roster = tuple(gri.PRIArray) if gri else ()
    if public:
        # Use the native public predicate, not an address or a Steam lobby ID.
        # A joining client may not have a Steamworks Game settings object yet.
        if mode not in (2, 3) or (game_settings and game_settings.bIsLanMatch):
            return None
        online_kind, minimum = 'public', 1 if mode == 2 else 2
    elif mode == 3 or (mode == 2 and roster != (player,)):
        # Preserve the System Link guard for non-public multiplayer.
        if not (game_settings and game_settings.bIsLanMatch and int(pc.GetRestoreNetworkType(game_settings)) == 1):
            return None
        online_kind, minimum = 'lan', 2
    else:
        online_kind, minimum = None, 0
    if online_kind:
        if str(world.GetStreamingPersistentMapName()).casefold() in ('','menumap','entry','exampleentry','loader'):
            return None
        if len(roster) < minimum or not all(roster) or sum(p == player for p in roster) != 1:
            return None
        peers = tuple(sorted(p._get_address() for p in roster))
        if len(set(peers)) != len(peers):
            return None
        session = (online_kind, mode, role, gri._get_address(), peers)
    manager = pc.GFxUIManager
    if not manager:
        return None
    focus, playing = manager.FindFocusMovie(), manager.GetPlayingMovie()
    if (focus and focus.Class.Name not in HUD_MOVIES) or (playing and playing.Class.Name not in HUD_MOVIES):
        return None
    inventory = pc.GetPawnInventoryManager()
    if not inventory or not inventory.TheBank or not inventory.TheStash:
        return None
    return tuple(x._get_address() for x in (pc, world, pawn, inventory, player)) + session


class StorageAccess:
    """Request a stock movie at most once per input; resolve engine objects lazily."""

    def __init__(self, context, find, load, pin, play, warn=lambda _: None):
        self.context, self.find, self.load, self.pin, self.play = context, find, load, pin, play
        self.warn = warn
        self.busy = False
        self._attempted = None

    def open(self, kind, expected=None):
        if self.busy:
            return 'busy'
        self.busy = True
        try:
            active = self.context()
            if active is None or (expected is not None and active != expected):
                return 'unavailable'
            path = DEFINITIONS[kind]
            definition = self.find(path)
            if not definition and self._attempted != active:
                self._attempted = active
                for package in GAME_ASSETS:
                    try:
                        self.load(package)
                    except CALL_ERRORS as exc:
                        self.warn(f'Could not load {package}: {exc}')
                        break
                    if self.context() != active:
                        return 'unavailable'
                    available = {name: self.find(name) for name in DEFINITIONS.values()}
                    for asset in available.values():
                        if asset:
                            self.pin(asset)
                    if available[path]:
                        definition = available[path]
                        break
            if not definition:
                return 'unavailable_asset'
            if self.context() != active:
                return 'unavailable'
            self.play(active, path)
            return 'requested'
        except CALL_ERRORS as exc:
            self.warn(f'Could not open stock storage: {exc}')
            return 'open_failed'
        finally:
            self.busy = False
