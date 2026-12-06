import unittest
from shop_logic import can_route
import shop_logic

class FooterContract(unittest.TestCase):
    def test_preserves_all_vanilla_controls_and_adds_exactly_one_hint(self):
        hint=getattr(shop_logic,'with_purchase_hint',lambda text,key,label:text)
        self.assertEqual(hint(hint('[Enter] Приобрести    [Escape] Отмена','Q','Купить как мусор'),'Q','Купить как мусор'),
                         '[Enter] Приобрести    [Escape] Отмена    [Q] Купить как мусор')

    def test_modes_and_unusable_goods(self):
        self.assertTrue(all(can_route(1,k,'WillowShield',False) for k in (0,1,2)))
        self.assertFalse(can_route(1,1,'WillowUsableItem',False))
        self.assertFalse(can_route(1,0,'WillowWeapon',True))
        self.assertTrue(all(not can_route(k,0,'WillowWeapon',False) for k in (0,2,3)))
