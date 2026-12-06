"""LAN workshop scenarios against a strict disposable inventory adapter."""
import importlib
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from test_swap_retention import Weapon, add_fixture, ns
from weapon_collector.catalog import Catalog
from weapon_collector.rules import PISTAL


class LanWorkshop(unittest.TestCase):
    def setUp(self):
        pkg = ns(WrappedStruct=lambda _type, **fields:ns(**fields))
        with patch.dict(sys.modules,{'unrealsdk.unreal':pkg}):
            self.rt=importlib.import_module('weapon_collector.runtime')
            self.lan=importlib.import_module('weapon_collector.lan_workshop')
        hooks=patch.dict(sys.modules,{'unrealsdk.hooks':ns(prevent_hooking_direct_calls=nullcontext)})
        hooks.start(); self.addCleanup(hooks.stop)
        folder=tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.catalog=Catalog(Path(folder.name)/'parts.json')
        self.w=Weapon()
        d = self.w.DefinitionData
        d.PrefixPartDefinition = d.TitlePartDefinition = None
        names = tuple(n for n in vars(d) if n != '_type')
        d._type = ns(_properties=lambda: tuple(ns(Name=n) for n in names))
        self.catalog.salvage(PISTAL,'Grip',self.w.other.path,lambda:True)
        self.catalog_path=self.catalog.path.read_bytes()
        self.ids=(object(),object())
        self.pawn=ns(Class=ns(Name='WillowPlayerPawn'),Weapon=None,_get_address=lambda:21)
        self.pc=ns(Pawn=self.pawn,WorldInfo=ns(NetMode=3,GRI=ns(PRIArray=self.ids),_get_address=lambda:11),
                   _get_address=lambda:5,Role=2,PlayerReplicationInfo=self.ids[0],
                   IsLocalPlayerController=lambda:True,IsInPublicOnlineGame=lambda:False,
                   GetServerNetworkAddress=lambda:'192.168.233.99:7777',ValidateWeaponDefinition=lambda _:True)
        self.inv=ns(Backpack=[self.w],GetEmptyBackpackSlots=lambda:1,_get_address=lambda:31)
        self.inv.UpdateBackpackInventoryCount=lambda:None
        self.pc.GetPawnInventoryManager=lambda:self.inv
        self.current=self.pc
        add_fixture(self.pc,self.inv,self.w)
        self.log=[]
        self.inv.ClientAddWeaponToBackpack=self.add
        self.inv.RemoveInventoryFromBackpack=self.remove
        self.on_add=lambda:None
        self.endpoint = lambda: '192.168.233.99:7777'
        self.pc.GetNetworkType = lambda: 1
        opt = patch.object(self.lan, 'is_system_link', side_effect=lambda pc: pc.GetNetworkType() == 1)
        opt.start(); self.addCleanup(opt.stop)

    def add(self,data,mark,ready,location):
        self.assertEqual((ready,location),(False,14))
        self.log.append('add')
        self.inv.AddBackpackWeaponFromDefinitionData(data)
        self.inv.Backpack[-1].SetMark(mark)
        self.on_add()

    def remove(self,item):
        self.log.append('remove-original' if item is self.w else 'remove-staged')
        self.inv.Backpack.remove(item)

    def run_swap(self,session=None):
        if session is None:session=self.lan.open_session(self.pc,lambda:self.current,self.endpoint)
        return self.lan.install(session,self.rt.inspect_weapon(self.w),self.w.other.path,
                                self.catalog,'Grip',self.w.grip.path)

    def unchanged(self):
        self.assertEqual(self.inv.Backpack,[self.w]); self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)

    def test_explicit_private_guest_only_does_not_change_stock_solo_guard(self):
        self.assertTrue(self.lan.open_session(self.pc,lambda:self.current,self.endpoint))
        with self.assertRaises(ValueError): self.rt.inventory(self.pc)
        self.assertIsNone(self.lan.open_session(self.pc,lambda:self.current,lambda:None))
        self.pc.IsInPublicOnlineGame=lambda:True
        self.assertIsNone(self.lan.open_session(self.pc,lambda:self.current,self.endpoint))

    def test_full_refuses_without_engine_or_catalog_write(self):
        self.inv.GetEmptyBackpackSlots=lambda:0
        with self.assertRaises(ValueError):self.run_swap()
        self.unchanged();self.assertEqual(self.log,[])

    def test_exact_native_swap_updates_catalog_only_after_old_actor_removed(self):
        out=self.run_swap()
        self.assertIsNot(out,self.w);self.assertEqual(out.DefinitionData.GripPartDefinition,self.w.other)
        self.assertEqual(out.DefinitionData.UniqueId,42);self.assertEqual(out.GetMark(),2)
        self.assertEqual(self.log,['add','remove-original']);self.assertEqual(self.inv.Backpack,[out]);
        self.assertTrue(self.catalog.has(PISTAL,'Grip',self.w.grip.path))

    def test_disconnect_before_confirm_refuses_pending_editor(self):
        session=self.lan.open_session(self.pc,lambda:self.current,self.endpoint)
        self.pc.WorldInfo.NetMode=2
        with self.assertRaises(ValueError):self.run_swap(session)
        self.unchanged();self.assertEqual(self.log,[])

    def test_lost_peer_after_stage_removes_only_staged_actor(self):
        self.on_add=lambda:setattr(self.pc.WorldInfo.GRI,'PRIArray',self.ids[:1])
        with self.assertRaises(ValueError):self.run_swap()
        self.unchanged();self.assertEqual(self.log,['add','remove-staged'])

    def test_world_replaced_after_stage_never_touches_new_backpack(self):
        self.on_add=lambda:setattr(self,'current',None)
        with self.assertRaises((ValueError,RuntimeError)):self.run_swap()
        self.assertEqual(self.log,['add']);self.assertIn(self.w,self.inv.Backpack)
        self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)

    def test_catalog_commit_failure_restores_exact_old_grip(self):
        with patch('weapon_collector.catalog.os.replace',side_effect=OSError('unwritable')):
            with self.assertRaises(OSError):self.run_swap()
        old,=self.inv.Backpack
        self.assertEqual(old.DefinitionData.GripPartDefinition,self.w.grip)
        self.assertEqual(old.DefinitionData.UniqueId,42); self.assertEqual(old.GetMark(),2)
        self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)
        self.assertEqual(self.log,['add','remove-original','add','remove-staged'])
