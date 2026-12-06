import importlib,sys,types,unittest
from unittest.mock import Mock,patch
from weapon_collector.visual_model import layout



# Execute the actual entry point with only the SDK adapters replaced.
def load_entry():
    from pathlib import Path
    path=Path(__file__).resolve().parents[2].joinpath('weapon_collector')/'__init__.py'
    fake=lambda **kw:types.SimpleNamespace(**kw)
    decorate=lambda *a,**k:lambda f:f
    settings=types.ModuleType('mods_base.settings');settings.SETTINGS_DIR=Path('.')
    sdk=fake(ButtonOption=Mock(),build_mod=Mock(),command=decorate,get_pc=Mock(),hook=decorate,
             keybind=lambda *a,**k:fake(key=a[1],callback=a[2]))
    stubs={'mods_base':sdk,'mods_base.settings':settings,
           'ui_utils':fake(OptionBox=Mock(side_effect=AssertionError('unexpected dialog')),OptionBoxButton=Mock(),show_hud_message=Mock()),
           'unrealsdk':fake(logging=Mock(),make_struct=None,find_object=lambda *a:fake(GetLanguage=lambda:'RUS')),
           'unrealsdk.hooks':fake(Block=object,Type=fake(POST=1,POST_UNCONDITIONAL=2),prevent_hooking_direct_calls=None),
           'unrealsdk.unreal':fake(WeakPointer=None,WrappedStruct=None)}
    spec=importlib.util.spec_from_file_location('weapon_collector.test_entry',path)
    mod=importlib.util.module_from_spec(spec);mod.__package__='weapon_collector'
    with patch.dict(sys.modules,stubs):spec.loader.exec_module(mod)
    return mod


class WorkshopPolish(unittest.TestCase):
    def test_maliwan_shield_elements_are_clear_and_visually_distinct(self):
        entry=load_entry()
        base='GD_Shields.Capacitor.Capacitor5_Maliwan_'
        self.assertEqual([entry.label(base+x) for x in ('FireRes','ShockRes','CorrosiveRes','ShockRes_Legendary')],
                         ['Защита от огня','Защита от шока','Защита от коррозии','Защита от шока · легенд.'])
        from weapon_collector.part_names import element_color
        self.assertEqual(len({element_color(base+x) for x in ('FireRes','ShockRes','CorrosiveRes')}),3)

    def test_numbers_keep_distinct_element_and_fuse_variants(self):
        entry=load_entry()
        self.assertEqual(entry.label('GD_GrenadeMods.Accessory.Accessory_Shock_Grade3'),'Шок III')
        self.assertEqual(entry.label('GD_GrenadeMods.Accessory.Accessory_Slag_Grade3'),'Шлак III')
        self.assertEqual(entry.label('GD_GrenadeMods.Delivery.Delivery_LongBow_Sticky'),'Телепорт · липкая')
        self.assertEqual(entry.label('GD_GrenadeMods.Trigger.Trigger_Grade5'),'Запал V')
        self.assertEqual(entry.label('GD_Weap_Pistol.Barrel.Pistol_Barrel_Maliwan_Rubi'),'Маливан · Руби')
        self.assertEqual(entry.label('GD_Weap_Pistol.Sight.Pistol_Sight_Tedior'),'Тедиор')
        self.assertEqual(entry.label('GD_Weap_SMG.Sight.SMG_Sight_None'),'Без детали')
        self.assertEqual(entry.label('GD_Test.QuietBeam.UnknownEffect_Grade27'),'Ступень 27')

    def test_f8_acts_once_in_play_and_does_not_open_a_dialog(self):
        entry=load_entry(); pc=Mock(); pc.Pawn.Class.Name='WillowPlayerPawn'; pc.WorldInfo=types.SimpleNamespace(NetMode=0,GRI=None); pc.IsInPublicOnlineGame.return_value=False
        pc.GFxUIManager.FindFocusMovie.return_value=None;pc.GFxUIManager.GetPlayingMovie.return_value=None
        entry.get_pc.return_value=pc
        entry.plan_trash=Mock(return_value=types.SimpleNamespace(entries=(1,2)))
        entry.salvage_trash=Mock(return_value=(2,3))
        entry.workshop_key.callback()
        entry.salvage_trash.assert_called_once_with(pc,entry.plan_trash.return_value,entry.CATALOG)
        self.assertIn('Разобрано предметов: 2. Получено компонентов: 3.',entry.show_hud_message.call_args.args)
        entry.OptionBox.assert_not_called()

    def test_f8_leaves_repeated_use_and_active_menu_safe(self):
        entry=load_entry(); pc=Mock(); pc.Pawn.Class.Name='WillowPlayerPawn'; pc.WorldInfo=types.SimpleNamespace(NetMode=0,GRI=None); pc.IsInPublicOnlineGame.return_value=False; entry.get_pc.return_value=pc
        pc.GFxUIManager.FindFocusMovie.return_value=types.SimpleNamespace(Class=types.SimpleNamespace(Name='PauseGFxMovie'))
        entry.plan_trash=Mock(return_value=types.SimpleNamespace(entries=()))
        entry.salvage_trash=Mock()
        entry.workshop_key.callback(); entry.plan_trash.assert_not_called()
        pc.GFxUIManager.FindFocusMovie.return_value=None;pc.GFxUIManager.GetPlayingMovie.return_value=None
        entry.workshop_key.callback(); entry.plan_trash.assert_called_once(); entry.salvage_trash.assert_not_called()
        self.assertIn('Разобрано предметов: 0. Получено компонентов: 0.',entry.show_hud_message.call_args.args)
        entry.OptionBox.assert_not_called()

    def test_footer_has_only_the_install_control(self):
        panel=layout(1280,720,16/9,8,4)
        b=panel.install; x=panel.x+b.x+b.w/2; y=panel.y+b.y+b.h/2
        self.assertEqual(panel.hit(x,y),('install',0))
        self.assertIsNone(panel.hit(panel.x+panel.w-30,y))
