from unittest.mock import patch
import unittest
import test_visual_mouse as mouse
import test_workshop_redraw as redraw
ui=mouse.ui


class WindowFocusTests(unittest.TestCase):
    apply=mouse.EditorMouse.apply
    point=mouse.EditorMouse.point
    event=mouse.EditorMouse.event
    click=mouse.EditorMouse.click
    def setUp(self):
        mouse.EditorMouse.setUp(self)
        self.editor.hwnd=73
        self.editor.pointer=lambda:self.pos
        self.editor.last_focus_tick=None
        self.editor.focus_state='active'
        self.editor.focus_since=None
        self.editor.focus_frames=0
        self.editor._retry_after=None
        self.foreground=True
        p=patch.object(ui,'game_window_foreground',side_effect=lambda _:self.foreground,create=True)
        p.start();self.addCleanup(p.stop)

    def switch_focus(self,foreground,now):
        self.foreground=foreground
        tick=getattr(self.editor,'sync_focus',lambda *args,**kwargs:True)
        return tick(now=now)

    def test_partial_double_click_does_not_cross_windows(self):
        e=self.editor
        self.click(1); self.now+=.1
        self.point(e.layout.rows[1]); self.event(0)
        self.assertFalse(self.switch_focus(False,self.now))
        self.assertFalse(e.left_pressed)
        self.assertIsNone(e.last_row_click)
        self.assertFalse(self.switch_focus(True,self.now+.08))
        self.event(1)
        self.assertEqual(self.applied,[])
        self.assertEqual(self.previews,['open'])

    def test_background_injected_navigation_does_not_touch_the_panel(self):
        self.foreground=False
        e=self.editor
        self.point(e.layout.tabs[1]);self.event(0);self.event(1)
        e.key_event('Right',0)
        self.assertEqual(e.slot,'Grip')
        self.assertEqual(self.previews,[])


class FocusRedrawTests(unittest.TestCase):
    setUp=redraw.PanelLifecycle.setUp
    def test_reactivation_rebinds_root_only_after_settling(self):
        ed=self.editor
        ed.hwnd=92
        recovered=type(self.root)()
        old=ed.clip
        with patch.object(ui,'game_window_foreground',side_effect=[False,True,True,True],create=True):
            sync=getattr(ed,'sync_focus',lambda *args,**kwargs:True)
            self.assertFalse(sync(now=1.0,frame=True));self.assertIs(ed.clip,old)
            self.assertFalse(sync(now=1.1,frame=True));self.assertIs(ed.clip,old)
            self.assertFalse(sync(now=1.15,frame=True));self.assertIs(ed.clip,old)
            ed.movie.GetVariableObject=lambda _:recovered
            self.assertTrue(sync(now=1.4,frame=True));self.assertIs(ed.root,recovered)
            self.assertIsNot(ed.clip,old);self.assertEqual(ed.slot,'Barrel')
