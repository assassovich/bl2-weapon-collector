"""Release LAN policy: only a pinned, explicitly enabled LAN guest."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import test_lan_workshop


class OptIn(unittest.TestCase):
    setUp = test_lan_workshop.LanWorkshop.setUp
    add = test_lan_workshop.LanWorkshop.add
    remove = test_lan_workshop.LanWorkshop.remove

    def check(self, text=None, address='192.168.233.99:7777', net=1):
        with TemporaryDirectory() as d:
            path = Path(d) / 'weapon_collector_lan.json'
            if text is not None:
                path.write_text(text, encoding='utf-8')
            self.pc.GetServerNetworkAddress = lambda: address
            self.pc.GetNetworkType = lambda: net
            return self.lan.open_session(self.pc, lambda: self.current,
                                         lambda: self.lan.read_endpoint(path))

    def test_requires_explicit_opt_in(self):
        for text in (None, '{}', '[]', '{broken',
                     '{"enabled":false,"host":"192.168.233.99:7777"}',
                     '{"enabled":1,"host":"192.168.233.99:7777"}'):
            self.assertIsNone(self.check(text), text)
        self.assertIsNotNone(self.check('{"enabled":true,"host":"192.168.233.99:7777"}'))

    def test_only_private_ipv4_with_an_explicit_valid_port(self):
        for address in ('8.8.8.8:7777', 'host.example:7777', '127.0.0.1:7777',
                        '192.168.233.99', '192.168.233.99:0', '192.168.233.99:65536',
                        '192.168.233.99:+7777', '192.168.233.99:07777', 'fe80::1'):
            t = '{"enabled":true,"host":"'+address+'"}'
            self.assertIsNone(self.check(t,address), address)

    def test_other_mode_or_port_is_not_the_user_selected_lan_host(self):
        t = '{"enabled":true,"host":"192.168.233.99:7777"}'
        for n in (0,2,3,None):
            self.assertIsNone(self.check(t, net=n))
        self.assertIsNone(self.check(t,address='192.168.233.98:7777'))
        self.assertIsNone(self.check(t,address='192.168.233.99:7778'))
        self.assertIsNotNone(self.check(t,address='192.168.233.99'))
        self.assertIsNone(self.check(t.replace('7777','7778'),address='192.168.233.99'))

    def test_live_opt_out_invalidates_pending_session(self):
        self.pc.GetNetworkType=lambda:1
        host=['192.168.233.99:7777']
        self.pc.GetServerNetworkAddress=lambda:host[0]
        session=self.lan.open_session(self.pc,lambda:self.current,lambda:host[0])
        self.assertIsNotNone(session)
        host[0]=None
        with self.assertRaises(ValueError):
            session.get()
        self.assertEqual(self.inv.Backpack,[self.w])
