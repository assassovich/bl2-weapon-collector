import unittest
from unittest.mock import Mock, patch
import test_public_install as install_fixture
import test_safety_catalog as menu_fixture
from test_swap_retention import ns


class CoopWorkshop(unittest.TestCase):
    setUp = install_fixture.PublicInstall.setUp
    add = install_fixture.PublicInstall.add
    remove = install_fixture.PublicInstall.remove

    def swap(self):
        from weapon_collector import public_preview
        s = public_preview.open_coop_session(self.pc, lambda: self.current)
        self.assertIsNotNone(s, 'co-op inspector was refused')
        return s.install(self.rt.inspect_weapon(self.w), self.w.other.path,
                         self.catalog, 'Grip', self.w.grip.path)

    def test_invisible_server_address_is_not_a_coop_restriction(self):
        self.pc.GetServerNetworkAddress = lambda: ''
        with self.assertRaises(ValueError):
            self.rt.inventory(self.pc)  # general salvage/menu mutation remains gated
        self.assertIs(self.swap().DefinitionData.GripPartDefinition, self.w.other)

    def test_local_host_can_swap_only_its_own_backpack_item(self):
        self.pc.WorldInfo.NetMode = 2
        self.pc.Role = 3
        self.assertIs(self.swap().DefinitionData.GripPartDefinition, self.w.other)

    def test_unowned_controller_does_not_open(self):
        from weapon_collector import public_preview
        self.pc.IsLocalPlayerController = lambda: False
        self.assertIsNone(public_preview.open_coop_session(self.pc, lambda: self.current))

    def test_replace_replication_info_disallows_stale_confirmation(self):
        from weapon_collector import public_preview
        s = public_preview.open_coop_session(self.pc, lambda: self.current)
        self.assertIsNotNone(s)
        self.pc.WorldInfo.GRI = ns(PRIArray=self.ids)
        with self.assertRaises(ValueError):
            s.install(self.rt.inspect_weapon(self.w), self.w.other.path, self.catalog, 'Grip', self.w.grip.path)
        self.assertEqual(self.inv.Backpack, [self.w])
        self.assertEqual(self.log, [])


class CoopShortcut(unittest.TestCase):
    setUp = menu_fixture.SafetyMenuTests.setUp

    def test_coop_hud_key_previews_batch_and_only_removes_on_confirmation(self):
        e = self.entry
        self.pc.Pawn = ns(Class=ns(Name='WillowPlayerPawn'))
        self.pc.WorldInfo = ns(NetMode=3, GRI=ns(PRIArray=[object(), object()]))
        self.pc.GFxUIManager = ns(FindFocusMovie=lambda: None, GetPlayingMovie=lambda: None)
        self.pc.GetHUDMovie = lambda: object()
        session = object()
        plan = ns(entries=(1, 2), no_new=1, discoveries={1}, only_new=False)
        e.plan_trash = Mock(return_value=plan)
        e.salvage_trash = Mock(return_value=(2, 1))
        with patch.object(e._public, 'open_coop_session', return_value=session):
            e.quick_salvage_key()
            e.plan_trash.assert_called_once_with(self.pc, e.CATALOG, session=session)
            e.salvage_trash.assert_not_called()
            buttons = e.choose.call_args.args[2]
            self.assertIsNone(buttons[0][2])
            buttons[1][2]()
            e.salvage_trash.assert_called_once_with(self.pc, plan, e.CATALOG, session=session)
