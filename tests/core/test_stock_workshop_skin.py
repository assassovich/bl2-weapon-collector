import importlib
import unittest
from test_visual_mouse import ui

class StockSkin(unittest.TestCase):
    def test_uses_part_not_weapon_brand_and_handles_tediore_alias(self):
        for path,want in (
            ('GD_Weap_Pistol.Sight.Pistol_Sight_Tedior','tediore'),
            ('GD_Weap_Pistol.Barrel.Pistol_Barrel_Dahl','dahl'),
            ('GD_Shields.Battery.Battery4_Dahl','dahl'),
            ('GD_Shields.Capacitor.Capacitor8_Pangolin','pangolin'),
            ('GD_Weap_SMG.Sight.SMG_Sight_None',None),
            ('GD_Manufacturers.Dahl.Variant_Grade3',None),
            ('GD_Artifacts.Upgrade.Upgrade_Grade13',None),
        ):
            self.assertEqual(ui.brand_for(path),want)
        self.assertIsNone(ui.brand_for(None))

    def test_frame_footprint_and_logo_fit_support_more_than_eight_rows(self):
        from weapon_collector.visual_model import layout
        for aspect in (4/3,16/9,21/9):
            for rows in (8,14,27):
                plan=layout(1280,720,aspect,rows,5)
                for rect in plan.rows:
                    tw=min(110,rect.w*.44)
                    x,y,w,h=ui.logo_region(rect,tw)
                    self.assertGreater(w,0); self.assertGreater(h,0)
                    self.assertGreaterEqual(x,rect.x); self.assertGreaterEqual(y,rect.y)
                    self.assertLessEqual(x+w,rect.x+rect.w-tw)
                    self.assertLessEqual(y+h,rect.y+rect.h)

    def test_stock_mark_waits_for_timeline_without_hiding_label_early(self):
        from unittest.mock import Mock, patch
        editor=ui.Editor.__new__(ui.Editor)
        from types import SimpleNamespace
        mark=object(); label=Mock()
        def clip(children): return SimpleNamespace(GetObject=children.get)
        surface=clip({'carrier':clip({'manufacturer':mark}), 'label':label})
        root=clip({ui.PANEL_NAME:clip({'view1':clip({'controls':surface})})})
        editor._view_name='view1'
        editor._movie_ref=lambda: SimpleNamespace(GetVariableObject=lambda _:root)
        editor.brand_jobs=[('carrier','label','dahl',(1,2,100,25),0xA4E8F3)]
        editor.brand_deadline=5.4
        with patch.object(ui,'set_stock_logo',side_effect=[None,True],create=True):
            ui.Editor.finish_branding(editor,5.0)
            self.assertEqual(len(editor.brand_jobs),1)
            label.SetVisible.assert_not_called()
            ui.Editor.finish_branding(editor,5.1)
        self.assertEqual(editor.brand_jobs,[])
        label.SetVisible.assert_called_once_with(False)

    def test_stock_frame_keeps_controls_inset_and_reserves_hint_line(self):
        from weapon_collector.visual_model import layout
        for aspect in (4/3,16/9):
            panel=layout(1280,720,aspect,8,3)
            for box in (*panel.tabs,*panel.rows,panel.install):
                self.assertGreaterEqual(box.x,18)
                self.assertLessEqual(box.x+box.w,panel.w-18)
            self.assertLessEqual(panel.install.y+panel.install.h,panel.h-37)
            self.assertLess(panel.footer_y+32,panel.install.y)
