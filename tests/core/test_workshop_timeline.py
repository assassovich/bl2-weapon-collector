import unittest
from unittest.mock import patch
import test_workshop_redraw as fixture

ui=fixture.ui


class InvalidNativeWrapper(BaseException):
    """Model the SDK's native fault, not a recoverable Python exception."""


class DeadClip:
    def __getattr__(self, attr):
        raise InvalidNativeWrapper(attr)


class TimelineTests(unittest.TestCase):
    setUp=fixture.PanelLifecycle.setUp

    def test_preview_redraw_resolves_panel_from_current_movie_even_without_focus_event(self):
        ed=self.editor
        old_panel=self.root.GetObject(ui.PANEL_NAME)
        old_view=ed.clip
        # Native InspectItem can change the timeline before render() runs.
        new_root=fixture.Clip()
        new_panel=new_root.CreateEmptyMovieClip(ui.PANEL_NAME,ui.PANEL_DEPTH)
        class Tombstone(fixture.Clip):
            def CreateEmptyMovieClip(self,*_):
                raise InvalidNativeWrapper('CreateEmptyMovieClip')
            def SetVisible(self,*_):
                raise InvalidNativeWrapper('SetVisible')
        def preview(*_):
            old_panel.__class__=Tombstone
            old_view.__class__=Tombstone
            ed.movie.GetVariableObject=lambda *_:new_root
        ed.preview=preview
        try:
            ed.pick(1)
        except InvalidNativeWrapper as e:
            self.fail(f'dereferenced invalidated Scaleform wrapper: {e}')
        self.assertIs(ed.clip.parent,new_panel)
        self.assertEqual(ed.choice.index,1)
        self.assertTrue(ed.clip.visible)

    def test_missing_current_root_is_retried_without_touching_old_view(self):
        ed=self.editor
        old=ed.clip
        old_panel=self.root.GetObject(ui.PANEL_NAME)
        class Tombstone(fixture.Clip):
            def CreateEmptyMovieClip(self,*_): raise InvalidNativeWrapper('CreateEmptyMovieClip')
        old_panel.__class__=Tombstone
        ed.movie.GetVariableObject=lambda *_:None
        try:
            ed.pick(1)
        except InvalidNativeWrapper as e:
            self.fail(f'dereferenced invalidated Scaleform wrapper: {e}')
        self.assertTrue(ed.redraw_pending)
        new_root=fixture.Clip()
        ed.movie.GetVariableObject=lambda *_:new_root
        ed.retry_render(now=1e9)
        self.assertFalse(ed.redraw_pending)
        self.assertIsNot(ed.clip,old)
        self.assertEqual(ed.choice.index,1)

    def test_logo_retry_does_not_invoke_retired_children(self):
        ed=self.editor
        with patch.object(ui.Editor,'_draw_contents',return_value=[('logo-name','label-name','torgue',(0,0,20,20),0)]):
            ed.render()
        ed.movie.GetVariableObject=lambda *_:fixture.Clip()
        with patch.object(ui,'set_stock_logo',side_effect=InvalidNativeWrapper('stale logo')):
            try:
                ed.finish_branding()
            except InvalidNativeWrapper as e:
                self.fail(f'branding ran against a missing view: {e}')
        self.assertEqual(ed.brand_jobs,[])
