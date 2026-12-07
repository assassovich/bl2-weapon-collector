import ast
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import patch

HERE=Path(__file__).resolve().parents[2] / "pickup_as_trash_vendor"

def load_bulk(*, engine_lan=False):
    text=(HERE/'bulk.py').read_text(encoding='utf-8') if (HERE/'bulk.py').exists() else ''
    assert text, 'No Q-hold batch implementation'
    from importlib.util import spec_from_file_location,module_from_spec
    pkg=ModuleType('trash_suite');pkg.__path__=[str(HERE)]
    mods=ModuleType('mods_base'); mods.BoolOption=mods.SliderOption=lambda *a,**kw:NS(value=a[1]);mods.get_pc=lambda **kw: None
    mods.hook=lambda *a,**kw:lambda f:f
    ui=ModuleType('ui_utils');ui.show_hud_message=lambda *a:None
    unreal=ModuleType('unrealsdk');unreal.logging=NS(warning=lambda s:None)
    settings=NS(bIsLanMatch=engine_lan)
    unreal.find_all=lambda *_args,**_kw:[NS(Name='Steamworks',GameInterfaceImpl=NS(GetGameSettings=lambda name:settings if name=='Game' else None))]
    hooks=ModuleType('unrealsdk.hooks');hooks.Type=NS(PRE=1,POST=2,POST_UNCONDITIONAL=3)
    handles=ModuleType('unrealsdk.unreal');handles.WeakPointer=lambda obj:lambda:obj
    with patch.dict(sys.modules,{'trash_suite':pkg,'mods_base':mods,'ui_utils':ui,'unrealsdk':unreal,'unrealsdk.hooks':hooks,'unrealsdk.unreal':handles}):
        spec=spec_from_file_location('trash_suite.bulk',HERE/'bulk.py');m=module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
    return m

class Drop:
    def __init__(self, uid, x, *, kind='WillowWeapon', mission=False, mark=1):
        self.Inventory=Inv(uid,kind,mark);self.Location=NS(X=x,Y=0,Z=0)
        self.bIsMissionItem=mission;self.bIsMissionDirector=False;self.Base=None;self.bPickupable=True
        self.bPickupAtRest=True;self.ImpactEffectPlayCount=1
    def _get_address(self):return id(self)

class Inv:
    def __init__(self, uid, kind='WillowWeapon', mark=1, *, value=20):
        self.Class=NS(Name=kind);self.DefinitionData=NS(UniqueId=uid, ItemDefinition=NS(bPlayerUseItemOnPickup=kind=='WillowUsableItem'));self.mark=mark;self.bReadied=False
        self.value=value
    def _get_address(self):return id(self)
    def SetMark(self,mark):self.mark=mark
    def GetMark(self):return self.mark
    def IsMissionWeapon(self):return False
    def CanInventoryBeDroppedByOwner(self):return True
    def GetMonetaryValueInCurrency(self, currency):return self.value if currency == 0 else 0

class Fixture:
    def __init__(self, drops, old=(), fail=(), capacity=8):
        self.drops=drops; self.fail=fail; self.Backpack=list(old); self.capacity=capacity
        self.Pawn=NS(Location=NS(X=0,Y=0,Z=0),Weapon=None)
        self.InventoryChain=self.ItemChain=None
    def GetWillowGlobals(self):return NS(PickupList=self.drops)
    def HasRoomInInventoryFor(self,drop):return len(self.Backpack)<self.capacity
    def RemoveInventoryFromBackpack(self,item):self.Backpack.remove(item)
    def AddBackpackInventory(self,item):self.Backpack.append(item)
    def UpdateBackpackInventoryCount(self):pass
    def PickupPickupable(self, drop, _):
        obj=drop.Inventory
        if obj.DefinitionData.UniqueId in self.fail:return
        self.Backpack.append(Inv(obj.DefinitionData.UniqueId,obj.Class.Name,obj.mark,value=obj.value))
        self.drops.remove(drop)

class Journal:
    def __init__(self, known=()):self.keys=set(known)
    def key(self,*p):return p
    def read(self):return self.keys.copy()
    def salvage_batch(self, known, discoveries, remove, restore):
        assert self.keys==known
        try:remove()
        except Exception:restore();raise
        new=discoveries-self.keys;self.keys.update(new);return len(new)

def workshop(parts):
    def ident(item):return item.DefinitionData.UniqueId
    return NS(inspect_weapon=lambda obj:(ident(obj), None, 1, 'model') if ident(obj) in parts else None,
              new_parts=lambda obj,c:[('barrel',p) for p in parts[ident(obj)] if c.key('model','barrel',p) not in c.read()],
              salvage=lambda pc,key,rows,c:())

class BulkContract(unittest.TestCase):
    def test_short_press_and_repeat_do_not_restart_hold_and_release_stops_waves(self):
        m=load_bulk(); g=m.Hold(); g.press('Q',0.0,'pawn'); g.press('Q',.31,'pawn')
        self.assertFalse(g.poll(.34,'pawn')); self.assertTrue(g.poll(.42,'pawn')); self.assertFalse(g.poll(.43,'pawn')); self.assertTrue(g.poll(1,'pawn'))
        g.release('Q');g.press('Q',2,'pawn');g.release('Q');self.assertFalse(g.poll(2.8,'pawn'))
        g.press('Q',3,'pawn');self.assertFalse(g.poll(3.6,'different pawn'));self.assertFalse(g.poll(4,'pawn'))

    def test_collect_only_nearby_eligible_and_keep_refused_pickup(self):
        m=load_bulk(); near=Drop(1,30); far=Drop(2,1800); mission=Drop(3,10,mission=True)
        ammo=Drop(4,20,kind='WillowUsableItem'); refused=Drop(5,40); named=Drop(6,50,mark=2)
        e=Fixture([far,mission,ammo,refused,near,named],fail=[5]); picked=m.collect(e,e,1200)
        self.assertEqual(picked,(1,)); self.assertEqual(e.Backpack[0].GetMark(),0)
        self.assertEqual(e.drops,[far,mission,ammo,refused,named]); self.assertEqual(refused.Inventory.GetMark(),1)

    def test_collect_marks_sellable_skin_but_leaves_non_sellable_pickups_alone(self):
        m = load_bulk()
        skin = Drop(10, 30, kind='WillowUsableCustomizationItem')
        no_value = Drop(11, 40, kind='WillowUsableCustomizationItem')
        no_value.Inventory.value = 0
        ammo = Drop(12, 20, kind='WillowUsableItem')
        favorite = Drop(13, 30, kind='WillowUsableCustomizationItem', mark=2)
        quest = Drop(14, 30, kind='WillowUsableCustomizationItem', mission=True)
        e = Fixture([no_value, ammo, favorite, quest, skin])
        self.assertEqual(m.collect(e, e, 1200), (10,))
        self.assertEqual([(m.uid(x), x.GetMark()) for x in e.Backpack], [(10, 0)])
        self.assertEqual(e.drops, [no_value, ammo, favorite, quest])

    def test_existing_trash_and_duplicate_ids_are_not_harvested(self):
        m=load_bulk(); old=Inv(10,mark=0); dup=Drop(10,20); new=Drop(11,10); e=Fixture([dup,new],[old]);
        self.assertEqual(m.collect(e,e,1500),(11,)); self.assertIs(e.Backpack[0],old); self.assertIn(dup,e.drops)

    def test_no_room_keeps_drops_and_their_marks(self):
        m=load_bulk(); drop=Drop(99,25); e=Fixture([drop], [Inv(n) for n in range(8)]);
        self.assertEqual(m.collect(e,e,1500),());self.assertEqual(drop.Inventory.GetMark(),1)

    def test_open_chest_collects_only_its_pickupable_attached_gear(self):
        m=load_bulk()
        def chest(x):return NS(Class=NS(Name='WillowInteractiveObject'), bInitialized=True, bDeleteMe=False,
                               Location=NS(X=x,Y=0,Z=0), _get_address=lambda:x)
        source, neighbor=chest(120),chest(230)
        loose, ready, second, locked, unrelated, quest, consumable= [Drop(i,40+i) for i in range(1,8)]
        for d in (ready,second,locked,quest,consumable):
            d.Base=source; d.bIsPickupAttachedToSomething=True;d.bPickupAtRest=False;d.ImpactEffectPlayCount=0
        locked.bPickupable=False;quest.bIsMissionItem=True;consumable.Inventory=Inv(7,'WillowUsableItem')
        unrelated.Base=neighbor;unrelated.bIsPickupAttachedToSomething=True
        f=Fixture([loose,ready,second,locked,unrelated,quest,consumable])
        finder=getattr(m,'chest_target',lambda *args:None)
        self.assertIs(finder(f,1500,None),source)
        self.assertIs(finder(f,1500,unrelated),neighbor)
        self.assertEqual(m.collect(f,f,1500,chest=source),(2,3))
        self.assertEqual(f.drops,[loose,locked,unrelated,quest,consumable])
        self.assertIs(finder(f,90,None),None)

    def test_salvage_only_touches_currently_marked_new_donors_even_with_known_parts(self):
        m=load_bulk(); old=Inv(1,mark=0); new=Inv(2,mark=0); no_new=Inv(3,mark=0); normal=Inv(4); unsupported=Inv(5,mark=0)
        e=Fixture([], [old,new,no_new,normal,unsupported]); known=('model','barrel','known'); c=Journal([known]); rt=workshop({1:['old'],2:['new'],3:['known'],4:['normal']})
        self.assertEqual(m.salvage_new(e,e,(2,3,4,5),rt,c),(2,1))
        self.assertEqual(e.Backpack,[old,normal,unsupported]);self.assertEqual(c.keys,{known,('model','barrel','new')})

    def test_auto_dismantle_leaves_marked_skin_in_backpack(self):
        m = load_bulk()
        skin = Inv(9, 'WillowUsableCustomizationItem', mark=0)
        gear = Inv(10, mark=0)
        e = Fixture([], [skin, gear])
        journal = Journal()
        runtime = workshop({9: ['skin'], 10: ['part']})
        self.assertEqual(m.salvage_new(e, e, (9, 10), runtime, journal), (1, 1))
        self.assertEqual(e.Backpack, [skin])
        self.assertEqual(skin.GetMark(), 0)
        self.assertEqual(journal.keys, {('model', 'barrel', 'part')})

    def test_only_confirmed_lan_host_has_chest_authority(self):
        m=load_bulk(engine_lan=True)
        host=NS(_get_address=lambda:10); guest=NS(_get_address=lambda:20)
        pc=NS(Pawn=NS(Class=NS(Name='WillowPlayerPawn')),Role=3,PlayerReplicationInfo=host,
              IsLocalPlayerController=lambda:True,IsInPublicOnlineGame=lambda:False,
              GetRestoreNetworkType=lambda settings:1,
              WorldInfo=NS(NetMode=2,GRI=NS(PRIArray=[guest,host],_get_address=lambda:30)))
        with patch.dict(sys.modules,{'weapon_collector':None}):
            initial=m.lan_chest_session(pc)
            self.assertIsNotNone(initial)  # Picking up in LAN must not require Weapon Collector.
            self.assertFalse(m.solo(pc))  # Shop and loose-loot authority must not expand.
            self.assertIsNone(load_bulk().lan_chest_session(pc))
            pc.IsInPublicOnlineGame=lambda:True
            self.assertIsNone(m.lan_chest_session(pc))
            pc.IsInPublicOnlineGame=lambda:False
            pc.WorldInfo.GRI=NS(PRIArray=[guest,host],_get_address=lambda:31)
            self.assertNotEqual(initial,m.lan_chest_session(pc))
            pc.Role=2;pc.WorldInfo.NetMode=3
            pc.GetServerNetworkAddress=lambda:'192.168.233.99:7777'
            self.assertIsNone(m.lan_chest_session(pc))  # No guest RPC in the release.

    def test_single_free_slot_is_reused_during_same_hold(self):
        m=load_bulk(); old=Inv(10,mark=0); e=Fixture([Drop(n,n) for n in (11,12,13)], [old], capacity=2)
        rt=workshop({11:['known'],12:['a'],13:['b']}); c=Journal([('model','barrel','known')]); h=m.Hold(); h.press('Q',0.0,'pawn')
        receipts=[]
        for t in (.2,.45,.80,1.15,1.5):
            if h.poll(t,'pawn'):
                p=m.collect(e,e,1500)
                if p:receipts.append((p,m.salvage_new(e,e,p,rt,c)))
        self.assertEqual(receipts,[((11,),(1,0)),((12,),(1,1)),((13,),(1,1))]); self.assertFalse(e.drops);self.assertEqual(e.Backpack,[old])


    def test_dismantle_rejects_unconfirmed_removal_and_keeps_catalog(self):
        m=load_bulk(); first=Inv(1,mark=0); stuck=Inv(2,mark=0); e=Fixture([], [first,stuck]); c=Journal(); rt=workshop({1:['first'],2:['stuck']})
        drop=e.RemoveInventoryFromBackpack;e.RemoveInventoryFromBackpack=lambda obj:drop(obj) if obj is first else None
        with self.assertRaises(RuntimeError):m.salvage_new(e,e,(1,2),rt,c)
        self.assertCountEqual(e.Backpack,[first,stuck]);self.assertFalse(c.keys)


    def test_holding_key_does_not_follow_a_replaced_backpack(self):
        m=load_bulk()
        inv=NS(_get_address=lambda:40)
        pc=NS(_get_address=lambda:10,Pawn=NS(_get_address=lambda:20),
              WorldInfo=NS(_get_address=lambda:30),GetPawnInventoryManager=lambda:inv)
        hold=m.Hold(); self.assertTrue(hold.press('q',0,m.context(pc)))
        inv=NS(_get_address=lambda:41)
        self.assertFalse(hold.poll(.5,m.context(pc)))
        self.assertIsNone(hold.key)


if __name__=='__main__':unittest.main()
