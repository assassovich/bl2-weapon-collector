import types,unittest
from unittest.mock import patch
from test_visual_mouse import ui


class Clip:
    def __init__(self, parent=None, name='root'):
        self.parent,self.name=parent,name
        self.children={};self.visible=True;self.fail=0;self.creates=0

    def CreateEmptyMovieClip(self,name,depth):
        self.creates+=1
        if self.fail:
            self.fail-=1
            return None
        child=self.children[name]=Clip(self,name)
        return child

    def GetObject(self,name):return self.children.get(name)
    def GetFloat(self,name):return 12
    def SetBool(self,*_):pass
    def SetFloat(self,*_):pass
    def SetString(self,*_):pass
    def SetVisible(self,on):self.visible=on
    def SetPosition(self,*_):pass

    def remove(self):
        del self.parent.children[self.name]


class PanelLifecycle(unittest.TestCase):
    def setUp(self):
        self.root=Clip()
        movie=types.SimpleNamespace(bIsUsingFlashMouse=False, SendMousePos=lambda:None,
            GetVariableObject=lambda *_:self.root,GetVariableNumber=lambda k:1280 if k.endswith('width') else 720)
        def as_call(clip,fn,*args):
            if fn=='removeMovieClip':clip.remove()
            if fn in ('attachMovie','createTextField'):
                clip.CreateEmptyMovieClip(args[1] if fn=='attachMovie' else args[0],0)
        patcher=patch.object(ui,'as_call',as_call)
        patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(ui.Editor,'_draw_contents',lambda *_:[],create=True)
        patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(ui,'game_window',lambda:None)
        patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(ui,'viewport_aspect',return_value=16/9)
        patcher.start();self.addCleanup(patcher.stop)
        self.editor=ui.Editor(movie,('item',),(('Barrel','Ствол'),('Grip','Рукоять')),
                        lambda key,slot:(((slot,'installed'),(slot+'B','unlocked')),slot),
                        lambda x:x,lambda *a:None,lambda *a:None)

    def test_tab_changes_do_not_recreate_root_clip(self):
        ed=self.editor
        for index in (1,0,1,0,1):ed.switch(index)
        self.assertEqual(self.root.creates,1)
        self.assertTrue(ed.clip.visible)
        self.assertEqual(ed.current,'Grip')
        ed.dispose()
        self.assertEqual(self.root.children,{})

    def test_transient_child_failure_preserves_visible_view_then_recovers(self):
        ed=self.editor
        old=ed.clip
        (old.parent if old.parent is not self.root else self.root).fail=1
        ed.switch(1)
        self.assertIs(ed.clip,old)
        self.assertTrue(old.visible)
        self.assertTrue(ed.redraw_pending)
        ed.retry_render(now=1e9)
        self.assertIsNot(ed.clip,old)
        self.assertFalse(old.visible)
        self.assertTrue(ed.clip.visible)
        self.assertEqual(ed.current,'Grip')
        self.assertFalse(ed.redraw_pending)
