import unittest
from unittest.mock import patch
import test_lan_workshop as lab
import test_visual_mouse as mouse
from test_swap_retention import ns


class PublicGuest(unittest.TestCase):
    setUp=lab.LanWorkshop.setUp
    add=lab.LanWorkshop.add
    remove=lab.LanWorkshop.remove

    def opening(self):
        from weapon_collector import public_preview
        return public_preview.open_session(self.pc,lambda:self.current)

    def test_public_host_cannot_mutate_even_before_someone_joins(self):
        self.pc.WorldInfo.NetMode=2
        self.pc.WorldInfo.GRI.PRIArray=[self.pc.PlayerReplicationInfo]
        self.pc.IsInPublicOnlineGame=lambda:True
        with self.assertRaises(ValueError):self.rt.inventory(self.pc)

    def test_guest_only_and_session_refuses_changed_world_and_roster(self):
        self.pc.IsInPublicOnlineGame=lambda:True
        s=self.opening(); self.assertIsNotNone(s)
        self.assertIs(s.actor(self.rt.inspect_weapon(self.w))[1],self.w)
        self.pc.WorldInfo.GRI.PRIArray=(*self.ids,object())
        with self.assertRaises(ValueError):s.actor(self.rt.inspect_weapon(self.w))
        self.pc.WorldInfo.GRI.PRIArray=self.ids
        self.pc.WorldInfo.NetMode=2
        self.assertIsNone(self.opening())
        self.pc.WorldInfo.NetMode=3
        self.pc.IsInPublicOnlineGame=lambda:False
        self.assertIsNone(self.opening())

    def test_candidate_only_initializes_as_local_non_colliding_actor(self):
        self.pc.IsInPublicOnlineGame=lambda:True
        spawned=[]
        spawn=self.pawn.Spawn
        def local(*args):
            clone=spawn(*args); clone.Role,clone.RemoteRole=3,2
            clone.SetCollision=lambda a,b:setattr(clone,'collision',(a,b))
            orig=clone.InitializeFromDefinitionData
            def init(*xyz):
                self.assertEqual((clone.RemoteRole,clone.collision),(0,(False,False)))
                return orig(*xyz)
            clone.InitializeFromDefinitionData=init
            spawned.append(clone); return clone
        self.pawn.Spawn=local
        s=self.opening(); key=self.rt.inspect_weapon(self.w)
        result=s.preview(key,'Grip',self.w.other.path,self.w.grip.path,self.catalog)
        self.assertIs(spawned[0],result)
        self.assertIs(result.DefinitionData.GripPartDefinition,self.w.other)
        self.assertEqual((self.inv.Backpack,self.log),([self.w],[]))
        self.assertEqual(self.catalog.path.read_bytes(),self.catalog_path)
        self.w.bReadied=True
        with self.assertRaises(ValueError):s.preview(key,'Grip',self.w.other.path,self.w.grip.path,self.catalog)
        self.assertEqual(len(spawned),1)


class PublicControls(unittest.TestCase):
    setUp=mouse.EditorMouse.setUp
    point=mouse.EditorMouse.point
    event=mouse.EditorMouse.event
    click=mouse.EditorMouse.click
    apply=mouse.EditorMouse.apply

    def test_enter_double_click_and_button_never_install_in_preview_mode(self):
        e=self.editor; e.read_only=True
        self.click(1); self.now+=.1; self.click(1,press=3)
        self.assertIn('open',self.previews)
        self.assertTrue(e.key_event('Enter',0))
        self.point(e.layout.install); self.event(0); self.event(1)
        e.apply_choice()
        self.assertEqual(self.applied,[])
