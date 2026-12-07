"""Contracts for the BL2 storage adapter without the engine."""
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

# Execute the actual source without importing the game's SDK entry point.
spec = spec_from_file_location('field_storage_logic', Path(__file__).resolve().parents[2]/'field_storage/storage.py')
storage = module_from_spec(spec)
spec.loader.exec_module(storage)
BANK, STASH, DEFINITIONS, GAME_ASSETS, StorageAccess = (getattr(storage, key) for key in ('BANK','STASH','DEFINITIONS','GAME_ASSETS','StorageAccess'))


class Engine:
    def __init__(self):
        self.calls = []
        self.definitions = {}
        self.materialize_on = GAME_ASSETS[-1]
        self.active_world = ('pc1', 'world1', 'pawn1')
        self.during_load = lambda: None
        self.fail_load = False
        self.fail_open = False
        self.access = StorageAccess(self.context, self.find, self.load, self.pin, self.play)

    def context(self):
        return self.active_world

    def find(self, path):
        self.calls.append(('find', path))
        return self.definitions.get(path)

    def load(self, package):
        self.calls.append(('load', package))
        self.during_load()
        if self.fail_load:
            raise RuntimeError('Native package could not load')
        if package == self.materialize_on:
            self.definitions.update((p, object()) for p in DEFINITIONS.values())

    def pin(self, definition):
        self.calls.append(('pin', definition))

    def play(self, context, path):
        self.calls.append(('play', context, path))
        if self.fail_open:
            raise RuntimeError('Native movie could not launch')

    def events(self, event):
        return [r[1:] for r in self.calls if r[0] == event]


class StorageContract(unittest.TestCase):
    def test_menu_request_never_probes_or_loads_resources(self):
        e = Engine()
        e.active_world = None
        self.assertEqual(e.calls, [])
        self.assertEqual(e.access.open(BANK), 'unavailable')
        self.assertEqual(e.calls, [])

    def test_native_bank_definition_skips_all_map_loads(self):
        e = Engine()
        e.definitions[DEFINITIONS[BANK]] = object()
        self.assertEqual(e.access.open(BANK), 'requested')
        self.assertEqual(e.events('load'), [])
        self.assertEqual(e.events('play'), [(e.active_world, DEFINITIONS[BANK])])

    def test_native_stash_definition_skips_all_map_loads(self):
        e = Engine()
        e.definitions[DEFINITIONS[STASH]] = object()
        self.assertEqual(e.access.open(STASH), 'requested')
        self.assertEqual(e.events('load'), [])
        self.assertEqual(e.events('play'), [(e.active_world, DEFINITIONS[STASH])])

    def test_first_call_loads_once_and_reuses_definitions_for_both_screens(self):
        e = Engine()
        self.assertEqual(e.access.open(BANK), 'requested')
        self.assertEqual(e.access.open(STASH), 'requested')
        self.assertEqual(e.events('load'), [(x,) for x in GAME_ASSETS])
        self.assertEqual([x[-1] for x in e.events('play')], [DEFINITIONS[BANK], DEFINITIONS[STASH]])
        self.assertEqual(Counter(x[0] for x in e.events('pin')), Counter(e.definitions.values()))

    def test_missing_asset_is_not_loaded_again_in_the_same_world(self):
        e = Engine()
        e.materialize_on = None
        self.assertEqual(e.access.open(BANK), 'unavailable_asset')
        self.assertEqual(e.access.open(STASH), 'unavailable_asset')
        self.assertEqual(e.events('play'), [])
        self.assertEqual(e.events('load'), [(x,) for x in GAME_ASSETS])
        e.active_world = ('pc1', 'world2', 'pawn2')
        e.materialize_on = GAME_ASSETS[-1]
        self.assertEqual(e.access.open(STASH), 'requested')

    def test_world_change_during_load_never_opens_storage_on_new_world(self):
        e = Engine()
        changed = ('pc2', 'world2', 'pawn2')
        e.during_load = lambda: setattr(e, 'active_world', changed)
        self.assertEqual(e.access.open(BANK), 'unavailable')
        self.assertEqual(e.events('load'), [(GAME_ASSETS[0],)])
        self.assertEqual(e.events('play'), [])

    def test_reentrant_keypress_never_reenters_native_loader(self):
        e = Engine()
        denied = []
        e.during_load = lambda: denied.append(e.access.open(STASH))
        self.assertEqual(e.access.open(BANK), 'requested')
        self.assertEqual(denied, ['busy'] * len(GAME_ASSETS))
        self.assertEqual(len(e.events('play')), 1)

    def test_loader_exception_is_contained_without_repeated_calls(self):
        e = Engine()
        e.fail_load = True
        self.assertEqual(e.access.open(BANK), 'unavailable_asset')
        self.assertEqual(e.access.open(BANK), 'unavailable_asset')
        self.assertEqual(e.events('load'), [(GAME_ASSETS[0],)])
        self.assertEqual(e.events('play'), [])

    def test_open_error_does_not_leave_the_adapter_busy(self):
        e = Engine()
        e.definitions[DEFINITIONS[BANK]] = object()
        e.fail_open = True
        self.assertEqual(e.access.open(BANK), 'open_failed')
        e.fail_open = False
        self.assertEqual(e.access.open(BANK), 'requested')

    def test_package_preparation_stops_as_soon_as_native_definitions_exist(self):
        e = Engine()
        e.materialize_on = GAME_ASSETS[0]
        self.assertEqual(e.access.open(STASH), 'requested')
        self.assertEqual(e.events('load'), [(GAME_ASSETS[0],)])

    def test_repeated_keypress_does_not_retry_a_failed_native_load(self):
        e = Engine()
        e.materialize_on = None
        self.assertEqual(e.access.open(BANK), 'unavailable_asset')
        self.assertEqual(e.access.open(BANK), 'unavailable_asset')
        self.assertEqual(len(e.events('load')), len(GAME_ASSETS))


def player(mode=2, *, public=False, guest=False, focus=None, loading=False,
           dead=False, paused=False, cinematic=False, stash=True, hud=None,
           local=True, role=3, mapname='Fridge_P', remote_mode=0):
    remote = NS(_get_address=lambda: 99)
    pri = NS(_get_address=lambda: 5)
    roster = [pri, remote] if guest else [pri]
    world = NS(NetMode=mode, GRI=NS(PRIArray=roster, _get_address=lambda: 6),
               GetStreamingPersistentMapName=lambda: mapname, _get_address=lambda: 2)
    pawn = NS(Class=NS(Name='WillowPlayerPawn'), GetHealth=lambda: 0 if dead else 10, _get_address=lambda: 3)
    focus = NS(Class=NS(Name=focus)) if focus else None
    manager = NS(FindFocusMovie=lambda: focus, GetPlayingMovie=lambda: None)
    inv = NS(TheBank=object(), TheStash=object() if stash else None, _get_address=lambda: 4)
    return NS(Pawn=pawn, WorldInfo=world, PlayerReplicationInfo=pri, Role=role,
              IsPaused=lambda: paused, IsLoadingMoviePlaying=lambda: loading,
              bCinematicMode=cinematic, IsLocalPlayerController=lambda: local,
              IsInPublicOnlineGame=lambda: public, GFxUIManager=manager,
              GetHUDMovie=lambda: hud, GetPawnInventoryManager=lambda: inv, GetRestoreNetworkType=lambda settings: remote_mode,
              _get_address=lambda: 1)


class ReadinessContract(unittest.TestCase):
    def test_ready_local_character_does_not_require_a_hud_movie(self):
        # A local shot of the Southern Shelf fixture had populated native
        # storage, no interactive movie, but GetHUDMovie() returned None.
        self.assertEqual(storage.gameplay_identity(player()), (1, 2, 3, 4, 5))

    def test_refuses_unclassified_online_or_non_gameplay_states(self):
        for values in ({'mode':3}, {'guest':True}, {'mode':0, 'public':True}, {'focus':'PauseGFxMovie'},
                       {'focus':'BankGFxMovie'}, {'loading':True}, {'dead':True},
                       {'paused':True}, {'cinematic':True}, {'stash':False}):
            with self.subTest(values=values):
                self.assertIsNone(storage.gameplay_identity(player(**values)))
        self.assertIsNone(storage.gameplay_identity(None))

    def test_confirmed_listen_host_can_open_with_a_guest(self):
        pc = player(mode=2, guest=True, role=3, remote_mode=1)
        self.assertIsNotNone(storage.gameplay_identity(pc, NS(bIsLanMatch=True)))

    def test_listen_host_requires_confirmed_lan_with_a_consistent_roster(self):
        lan = NS(bIsLanMatch=True)
        pc = player(mode=2, guest=True, role=3, remote_mode=1)
        self.assertIsNone(storage.gameplay_identity(pc))
        self.assertIsNone(storage.gameplay_identity(pc, NS(bIsLanMatch=False)))
        pc.GetRestoreNetworkType = lambda _: 0
        self.assertIsNone(storage.gameplay_identity(pc, lan))
        pc.GetRestoreNetworkType = lambda _: 1
        pc.WorldInfo.GRI.PRIArray.append(pc.PlayerReplicationInfo)
        self.assertIsNone(storage.gameplay_identity(pc, lan))

    def test_listen_host_queued_request_is_invalidated_by_guest_departure(self):
        pc = player(mode=2, guest=True, role=3, remote_mode=1)
        e = Engine()
        e.access.context = lambda: storage.gameplay_identity(pc, NS(bIsLanMatch=True))
        identity = e.access.context()
        self.assertIsNotNone(identity)
        pc.WorldInfo.GRI.PRIArray.pop()
        self.assertIsNotNone(e.access.context())  # Now solo, but not the same request.
        self.assertEqual(e.access.open(BANK, identity), 'unavailable')
        self.assertEqual(e.calls, [])

    def test_confirmed_lan_guest_can_open_stock_storage_without_hud(self):
        pc = player(mode=3, guest=True, role=2, remote_mode=1)
        self.assertIsNotNone(storage.gameplay_identity(pc, NS(bIsLanMatch=True)))

    def test_native_public_lobby_allows_local_host_and_guest_in_gameplay(self):
        for kwargs in ({'mode':2}, {'mode':2, 'guest':True}, {'mode':3, 'guest':True, 'role':2}):
            for settings in (None, NS(bIsLanMatch=False)):
                with self.subTest(kwargs=kwargs, settings=settings):
                    pc = player(public=True, **kwargs)
                    e = Engine()
                    e.access.context = lambda: storage.gameplay_identity(pc, settings)
                    self.assertEqual(e.access.open(BANK), 'requested')
                    self.assertEqual(e.access.open(STASH), 'requested')
                    self.assertEqual([x[-1] for x in e.events('play')], [DEFINITIONS[BANK], DEFINITIONS[STASH]])

    def test_public_does_not_override_contradictory_lan_or_readiness_guards(self):
        for context in ({'role':3}, {'guest':False}, {'focus':'LobbyGFxMovie'},
                        {'mapname':'Loader'}, {'local':False}, {'stash':False},
                        {'dead':True}, {'loading':True}):
            with self.subTest(context=context):
                pc = player(**({'mode':3, 'role':2, 'guest':True, 'public':True} | context))
                self.assertIsNone(storage.gameplay_identity(pc, NS(bIsLanMatch=False)))
        self.assertIsNone(storage.gameplay_identity(player(public=True), NS(bIsLanMatch=True)))

    def test_public_request_cannot_follow_session_or_roster_change(self):
        pc = player(mode=2, guest=True, public=True)
        e = Engine()
        e.access.context = lambda: storage.gameplay_identity(pc)
        old = e.access.context()
        self.assertIsNotNone(old)
        pc.WorldInfo.GRI.PRIArray.pop()  # A still-open public host, but different roster.
        self.assertIsNotNone(e.access.context())
        self.assertEqual(e.access.open(BANK, old), 'unavailable')
        old = e.access.context()
        pc.IsInPublicOnlineGame = lambda: False
        self.assertIsNotNone(e.access.context())
        self.assertEqual(e.access.open(STASH, old), 'unavailable')
        self.assertEqual(e.calls, [])

    def test_requires_native_lan_classification_and_live_roster_not_merely_client_mode(self):
        for kwargs, settings in (
            ({'guest': True, 'role': 2, 'remote_mode': 1}, None),
            ({'guest': True, 'role': 2, 'remote_mode': 0}, NS(bIsLanMatch=True)),
            ({'guest': True, 'role': 2, 'remote_mode': 1}, NS(bIsLanMatch=False)),
            ({'guest': True, 'role': 3, 'remote_mode': 1}, NS(bIsLanMatch=True)),
            ({'guest': False, 'role': 2, 'remote_mode': 1}, NS(bIsLanMatch=True)),
            ({'guest': True, 'role': 2, 'remote_mode': 1, 'public': True}, NS(bIsLanMatch=True)),
            ({'guest': True, 'role': 2, 'remote_mode': 1, 'local': False}, NS(bIsLanMatch=True)),
            ({'guest': True, 'role': 2, 'remote_mode': 1, 'focus': 'LobbyGFxMovie'}, NS(bIsLanMatch=True)),
        ):
            with self.subTest(kwargs=kwargs):
                self.assertIsNone(storage.gameplay_identity(player(mode=3, **kwargs), settings))

    def test_lan_queued_request_cannot_follow_a_replaced_peer_or_game_replication_info(self):
        local = player(mode=3, guest=True, role=2, remote_mode=1)
        e = Engine()
        e.access.context = lambda: storage.gameplay_identity(local, NS(bIsLanMatch=True))
        identity = e.access.context()
        self.assertIsNotNone(identity)
        local.WorldInfo.GRI.PRIArray[1] = NS(_get_address=lambda: 100)
        self.assertEqual(e.access.open(BANK, identity), 'unavailable')
        identity = e.access.context()
        local.WorldInfo.GRI._get_address = lambda: 7
        self.assertEqual(e.access.open(BANK, identity), 'unavailable')
        self.assertEqual(e.calls, [])


if __name__ == '__main__':
    unittest.main()
