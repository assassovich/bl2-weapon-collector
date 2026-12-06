from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch

from test_workshop_polish import load_entry
from weapon_collector.loot_alerts import LootAlerts
from weapon_collector.loot_wishlist import Wishlist

PART = 'GD_Pistol.Grip.Part'
MODEL = 'gun|pistol|testing'


class CoopWishlist(TestCase):
    def setUp(self):
        d = TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.wishes = Wishlist(Path(d.name)/'wishes.json')

    def test_coop_inspector_exposes_f7_and_saves_then_removes_locked_wish(self):
        e = load_entry(); e.WISHLIST = self.wishes
        editor = lambda *a, **k: NS(**k,rows=[(PART,'locked')],slot='Grip',choice=NS(index=0),
                                    key='testkey',cancel_input=Mock(),render=Mock(),sync_focus=lambda:True,redraw_pending=False)
        item = NS(Class=NS(Name='WillowWeapon'), GetRarityLevel=lambda:3)
        pc=object(); session=NS(get=lambda:(pc,object()),actor=lambda key:(pc,item))
        e.get_pc.return_value=pc; m=NS(_get_address=lambda:10)
        e.slots_for=lambda _: {'Grip':'Grip'}; e.options_for=lambda *a:[object(),object()]
        e.Editor=editor; e.WeakPointer=lambda x:x; e._inspect=True; e.inspection_movie=lambda:m
        with patch.object(e._lan,'open_session',return_value=None), patch.object(e._public,'open_coop_session',return_value=session), \
             patch.object(e._lan,'slot_order',return_value=('Grip',)), patch.object(e._equipped,'capture',return_value=None), \
             patch.object(e._runtime,'scope',return_value=MODEL):
            e._editor=e.open_editor(m,'testkey')
            e.inspection_key(m,NS(ukey='F7',uevent=0),None,None)
            self.assertEqual(self.wishes.parts_for(MODEL,3,'Grip'),{PART.casefold()})
            self.assertEqual(e._editor.wished_rows('Grip'),{PART.casefold()})
            e.inspection_key(m,NS(ukey='F7',uevent=0),None,None)
            self.assertEqual(self.wishes.read(),set())

    def test_online_found_drop_uses_local_indicator_and_chime_only(self):
        self.wishes.toggle(MODEL,3,'Grip',PART)
        def pickup(addr,part):
            item=NS(_get_address=lambda:addr+10, GetRarityLevel=lambda:3, part=part, GetMark=lambda:0,
                    CanInventoryBeDroppedByOwner=lambda:True)
            return NS(_get_address=lambda:addr,bDeleteMe=False,Inventory=item)
        rows=[pickup(3,PART),pickup(4,'Other')]
        pc=NS(IsLocalPlayerController=lambda:True, IsInPublicOnlineGame=lambda:True,
              Pawn=NS(Class=NS(Name='WillowPlayerPawn')), WorldInfo=NS(NetMode=3,GRI=NS(PRIArray=[1,2]),
                    _get_address=lambda:9,GetStreamingPersistentMapName=lambda:'Map'),
              GetWillowGlobals=lambda:NS(PickupList=rows))
        rt=NS(scope=lambda _:MODEL,slots_for=lambda _:['Grip'],protected=lambda _:False,
              active_parts=lambda x:{'Grip':x.part},options_for=lambda x,s:{x.part:True,'More':True})
        shown=Mock(); a=LootAlerts(NS(logging=NS(warning=lambda s:self.fail(s))),lambda x:lambda:x,
                                   rt,NS(read=set),self.wishes,shown)
        a.audio.play=Mock(side_effect=AssertionError('network pawn dialogue')); a.audio.play_coin=Mock()
        a._marker=Mock(side_effect=AssertionError('network actor spawn')); a._apply_beam=Mock()
        a.scan(pc,1); a.scan(pc,2)
        self.assertEqual(set(a.signals),{3}); shown.assert_called_once(); a.audio.play_coin.assert_called_once()
        a._apply_beam.assert_called_with(rows[0],a.signals[3]); a._marker.assert_not_called(); a.audio.play.assert_not_called()
        pc.IsLocalPlayerController=lambda:False
        a.scan(pc,3)
        self.assertFalse(a.signals)
        shown.assert_called_once()
