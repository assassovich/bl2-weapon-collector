from unittest import TestCase
from unittest.mock import Mock, patch
from weapon_collector import i18n, part_names as names


class LocalizedPartNames(TestCase):
    def tearDown(self):
        i18n.set_language('ru')

    def test_exact_name_and_dlc_twin_stay_distinct(self):
        i18n.set_language('ru')
        self.assertEqual(names.label('GD_Weap_Pistol.Barrel.Pistol_Barrel_Torgue_Calla'),'«Гарольд»')
        self.assertEqual(names.label('GD_Anemone_Weapons.Shotguns.SG_Barrel_Alien_Swordsplosion'),'«Единороговзрыв»')
        self.assertEqual(names.label('GD_Aster_Weapons.Shotguns.SG_Barrel_Alien_Swordsplosion'),'«Мечевзрыв»')

    def test_load_only_selected_locale_and_keep_fallbacks(self):
        data=names.lookup.__globals__
        current='GD_Aster_GrenadeMods.Delivery.Delivery_ChainLightning'
        data['_labels'].cache_clear()
        read=Mock(wraps=data['_read'])
        with patch.dict(data,{'_read':read}):
            i18n.set_language('fr')
            self.assertEqual(names.label(current),'Chaîne d’éclairs')
            self.assertEqual(names.label(current), 'Chaîne d’éclairs')
            self.assertEqual([x.args[0] for x in read.call_args_list],['fr'])
            self.assertEqual(names.label('GD_Weap_Pistol.Grip.Pistol_Grip_Hyperion'), 'Hyperion')
            self.assertEqual([x.args[0] for x in read.call_args_list],['fr'])
            i18n.set_language('ja')
            self.assertEqual(names.label(current),'連鎖雷撃')
            self.assertEqual([x.args[0] for x in read.call_args_list],['fr','ja'])
        data['_labels'].cache_clear()

    def test_missing_resource_uses_original_label(self):
        data=names.lookup.__globals__
        data['_labels'].cache_clear(); i18n.set_language('en')
        with patch.dict(data,{'_read':Mock(side_effect=FileNotFoundError)}):
            self.assertEqual(names.label('GD_Weap_Pistol.Grip.Pistol_Grip_Hyperion'),'Hyperion')
            self.assertFalse(names.label_override('GD_Weap_Pistol.Barrel.Pistol_Barrel_Torgue_Calla'))
        data['_labels'].cache_clear()

    def test_service_parts_keep_stock_label(self):
        i18n.set_language('ru')
        self.assertIsNone(names.label_override('GD_Lilac_SkillsBase.Buzzaxe.Claw_Buzzaxe'))

    def test_element_icon_preserves_approved_text_only_when_overridden(self):
        i18n.set_language('ru')
        self.assertEqual(names.icon_caption('GD_Shields.Accessory.Accessory6_Nova_Explosive_DeadlyBloom', 'fallback'), 'Нова · «Смертоцвет»')
        self.assertEqual(names.icon_caption('GD_GrenadeMods.Accessory.Accessory_Incendiary_Grade3','III'), 'III')
