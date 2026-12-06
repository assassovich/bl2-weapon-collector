import importlib, sys, types, unittest
from unittest.mock import patch
from weapon_collector.visual_model import Choice, layout

with patch.dict(sys.modules, {"unrealsdk": types.SimpleNamespace(make_struct=None)}):
    ui = importlib.import_module("weapon_collector.visual_ui")

class EditorMouse(unittest.TestCase):
    def setUp(self):
        e = self.editor = ui.Editor.__new__(ui.Editor)
        e.hwnd = None
        e.layout = layout(1280, 720, 16 / 9, 3, 2)
        e.rows = (("original", "installed"), ("open", "unlocked"), ("closed", "locked"))
        e.slots = (("Grip", "Grip"), ("Sight", "Sight"))
        e.slot_idx = 0
        e.key = ("item",)
        e.current = "original"
        e.choice = Choice()
        e.left_pressed = False
        e.row_press = e.last_row_click = None
        self.now = 10.0
        self.pos = (0, 0)
        self.applied = []
        self.previews = []
        root = types.SimpleNamespace(GetFloat=lambda name: self.pos[0 if name == "_xmouse" else 1])
        e._movie_ref = lambda: types.SimpleNamespace(GetVariableObject=lambda _: root)
        e.preview = lambda _, slot, part, current: self.previews.append(part)
        e.apply = self.apply
        e.render = lambda: None
        e.rows_for = lambda *_: (e.rows, e.current)

    def apply(self, key, slot, part, current):
        self.applied.append((key, slot, part, current))
        return key

    def point(self, rect):
        g = self.editor.layout
        self.pos = (g.x + rect.x + rect.w / 2, g.y + rect.y + rect.h / 2)

    def event(self, kind):
        with patch.object(ui, 'monotonic', return_value=self.now, create=True):
            return self.editor.key_event("LeftMouseButton", kind)

    def click(self, row, press=0):
        self.point(self.editor.layout.rows[row])
        self.assertTrue(self.event(press))
        self.assertTrue(self.event(1))

    def test_single_previews_double_applies_once(self):
        self.click(1)
        self.assertEqual(self.previews, ["open"])
        self.assertEqual(self.applied, [])
        self.now += .16
        self.click(1)
        self.assertEqual(self.applied, [(('item',), 'Grip', 'open', 'original')])
        self.now += .16
        self.click(1)
        self.assertEqual(len(self.applied), 1)

    def test_native_double_click_event_works_but_requires_first_click(self):
        self.click(1, press=3)
        self.assertEqual(self.applied, [])
        self.now += .6
        self.click(1)
        self.now += .17
        self.click(1, press=3)
        self.assertEqual(len(self.applied), 1)

    def test_locked_and_installed_are_never_applied(self):
        for row in (2, 0):
            self.click(row)
            self.now += .12
            self.click(row)
            self.assertEqual(self.applied, [])
        self.assertIn("closed", self.previews)

    def test_slow_or_different_rows_do_not_apply(self):
        self.click(1)
        self.now += .85
        self.click(1)
        self.now += .13
        self.click(2)
        self.now += .13
        self.click(1)
        self.assertEqual(self.applied, [])

    def test_drag_or_outside_click_breaks_pair(self):
        self.click(1)
        self.now += .1
        self.point(self.editor.layout.rows[1]); self.event(0)
        self.pos = (20, 30); self.event(1)
        self.click(1)
        self.assertEqual(self.applied, [])
        self.pos = (20, 30)
        self.assertFalse(self.event(0))
        self.assertFalse(self.event(1))
        self.click(1)
        self.assertEqual(self.applied, [])

    def test_switch_slot_or_keyboard_cancels_pending_click(self):
        self.click(1)
        self.editor.key_event('Right', 0)
        self.click(1)
        self.assertEqual(self.applied, [])
        self.editor.key_event('Up', 0)
        self.click(1)
        self.assertEqual(self.applied, [])
        self.editor.key_event('Enter', 0)
        self.assertEqual(len(self.applied), 1)

    def test_tab_changes_on_release_not_while_native_button_is_captured(self):
        self.point(self.editor.layout.tabs[1])
        self.assertTrue(self.event(0))
        self.assertEqual(self.editor.slot, 'Grip')
        self.assertTrue(self.event(1))
        self.assertEqual(self.editor.slot, 'Sight')

    def test_lost_release_at_tab_does_not_consume_next_row_click(self):
        self.point(self.editor.layout.tabs[1])
        self.assertTrue(self.event(0))
        self.click(1)
        self.assertEqual(self.previews[-1], 'open')
        self.assertEqual(self.applied, [])
        self.assertFalse(self.editor.left_pressed)

    def test_editor_enables_native_mouse_and_restores_on_close(self):
        for previous in (True, False):
            movie = types.SimpleNamespace(bIsUsingFlashMouse=previous, SendMousePos=lambda: None,
                                          GetVariableObject=lambda _name: object(),
                                          GetVariableNumber=lambda name: 1280 if name.endswith("width") else 720)
            with patch.object(ui.Editor, 'render'), patch.object(ui, 'viewport_aspect', return_value=16/9):
                editor = ui.Editor(movie, ('item',), (('Grip','Grip'),),
                                   lambda *args: ((), 'orig'), None, None, None)
            self.assertTrue(movie.bIsUsingFlashMouse)
            editor.dispose()
            self.assertIs(movie.bIsUsingFlashMouse, previous)

    def test_window_cursor_maps_to_scaleform_stage_not_outer_window(self):
        e = self.editor
        e.hwnd = 73
        e.sw, e.sh = 1280, 720
        with patch.object(ui, 'client_cursor', return_value=(1200, 448, 1600, 896), create=True):
            self.assertEqual(e.pointer(), (960, 360))
        with patch.object(ui, 'client_cursor', return_value=(-1, 330, 1600, 896), create=True):
            self.assertIsNone(e.pointer())
        with patch.object(ui, 'client_cursor', return_value=(1600, 896, 1600, 896), create=True):
            self.assertIsNone(e.pointer())
