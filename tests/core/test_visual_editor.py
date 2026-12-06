import unittest
from weapon_collector import visual_model as m

class VisualEditorTest(unittest.TestCase):
    def test_all_rows_fit_in_both_aspect_ratios(self):
        for aspect in (4/3, 16/9, 21/9):
            for n in (1,8,9,13,24):
                layout=m.layout(1280,720,aspect,n)
                self.assertEqual(len(layout.rows),n)
                self.assertGreaterEqual(layout.x,820)
                self.assertLessEqual(layout.x+layout.w,1280)
                for i,rect in enumerate(layout.rows):
                    self.assertGreaterEqual(rect.h,22)
                    self.assertLessEqual(rect.y+rect.h,layout.footer_y)
                    self.assertEqual(layout.hit(layout.x+rect.x+rect.w/2,layout.y+rect.y+rect.h/2),('row',i))
                self.assertIsNone(layout.hit(layout.x-5,layout.y+10))

    def test_locked_parts_preview_but_cannot_queue_install(self):
        rows=[('installed-sight','installed'),('known-sight','unlocked'),('new-sight','locked')]
        state=m.Choice()
        self.assertEqual(state.choose(rows,2),'new-sight')
        self.assertIsNone(state.installable(rows))
        self.assertEqual(state.choose(rows,1),'known-sight')
        self.assertEqual(state.installable(rows),'known-sight')
        self.assertIsNone(state.choose(rows,0))
        self.assertIsNone(state.installable(rows))

    def test_keyboard_reaches_last_row_without_page_or_wrap(self):
        rows=[(str(i),'locked') for i in range(9)]
        state=m.Choice()
        self.assertEqual(state.move(rows,1),'0')
        for _ in range(30): state.move(rows,1)
        self.assertEqual(state.index,8)
        for _ in range(30): state.move(rows,-1)
        self.assertEqual(state.index,0)
