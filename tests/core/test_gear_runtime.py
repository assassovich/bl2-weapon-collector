import importlib, sys, types, unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from test_swap_retention import Part, Weapon, ns, add_fixture
from weapon_collector.catalog import Catalog
from weapon_collector.visual_model import layout

class GearItem(Weapon):
    def __init__(self, model='GD_Shield.Fast_Recharge', manufacturer='GD.Maliwan', cls='WillowShield'):
        super().__init__(); self.Class.Name=cls; self.Quantity=1; self.mark=0; self.valid=True
        self.first=Part('GD_Shield.Battery.Anshin'); self.second=Part('GD_Shield.Battery.Pangolin'); self.foreign=Part('GD_Shield.Battery.Foreign')
        self.cat=Part(model); self.d=Part('GD_Shield.Def.Fast'); self.brand=Part(manufacturer)
        def row(part, manufacturers=()): return ns(Part=part,Manufacturers=[ns(Manufacturer=Part(m)) for m in manufacturers])
        self.d.BetaParts=ns(WeightedParts=[row(self.first),row(self.second),row(self.foreign,['GD.Other'])])
        self.cat.PartListCollection=ns(BetaPartData=ns(bEnabled=False,WeightedParts=[]))
        self.cat.InventoryDefinition=self.d
        fields=ns(UniqueId=17,GameStage=20,BalanceDefinition=self.cat,ItemDefinition=self.d,ManufacturerDefinition=self.brand,BetaItemPartDefinition=self.first,PrefixItemNamePartDefinition=None)
        fields._type=ns(_properties=lambda:[ns(Name=n) for n in vars(fields) if n!='_type'])
        self.DefinitionData=fields
    def CanInventoryBeDroppedByOwner(self):return True
    def InitializeFromDefinitionData(self,d,pc,relabel):self.DefinitionData.__dict__.update(vars(d))
    def StaticCalculateItemRarityLevel(self, data):return (3,data)
    def ValidateDefinitions(self):return self.valid

class GearRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sdk=types.ModuleType('unrealsdk.unreal'); sdk.WrappedStruct=lambda _,**fields:ns(**fields)
        with patch.dict(sys.modules,{'unrealsdk.unreal':sdk}):cls.wc=importlib.import_module('weapon_collector.runtime')

    def test_shield_native_fallback_and_manufacturer_filter(self):
        w=GearItem(); self.assertEqual(set(self.wc.options_for(w,'Beta')),{w.first.path,w.second.path})
        w.cat.PartListCollection.BetaPartData=ns(bEnabled=True,WeightedParts=[])
        self.assertEqual(self.wc.options_for(w,'Beta'),{})

    def test_shield_donor_only_unlocks_for_exact_model_and_maker(self):
        with tempfile.TemporaryDirectory() as d:
            c=Catalog(Path(d)/'parts.json'); x=GearItem(); y=GearItem(); alt=GearItem(model='GD_Shield.Other'); other=GearItem(manufacturer='GD.Hyperion')
            y.DefinitionData.UniqueId=55; y.DefinitionData.BetaItemPartDefinition=y.second
            inv=ns(Backpack=[x,y], UpdateBackpackInventoryCount=lambda:None); inv.RemoveInventoryFromBackpack=inv.Backpack.remove; inv.AddBackpackInventory=inv.Backpack.append
            pc=ns(Pawn=ns(Class=ns(Name='WillowPlayerPawn')),WorldInfo=ns(NetMode=0,GRI=None),GetPawnInventoryManager=lambda:inv)
            key=self.wc.inspect_weapon(y); self.assertEqual(self.wc.salvage(pc,key,[('Beta',y.second.path)],c),[('Beta',y.second.path)])
            self.assertNotIn(y,inv.Backpack)
            add_fixture(pc,inv,x)
            x=self.wc.install(pc,self.wc.inspect_weapon(x),y.second.path,c,'Beta',expected=x.first.path)
            self.assertIn(x,inv.Backpack)
            self.assertEqual(x.DefinitionData.BetaItemPartDefinition.path,y.second.path)
            self.assertFalse(c.has(self.wc.inspect_weapon(alt)[3],'Beta',y.second.path))
            self.assertFalse(c.has(self.wc.inspect_weapon(other)[3],'Beta',y.second.path))
            self.assertTrue(c.has(key[3],'Beta',x.first.path))

    def test_item_without_specific_override_does_not_use_generic_grenade_options(self):
        w=GearItem(cls='WillowGrenadeMod'); self.assertEqual(self.wc.options_for(w,'Beta'),{})

    def test_all_item_tabs_and_all_options_fit_without_overlap(self):
        p=layout(1280,720,16/9,15,8)
        self.assertEqual(len(p.tabs),8)
        self.assertEqual(len(set((b.x,b.y) for b in p.tabs)),8)
        self.assertGreater(p.tabs[4].y,p.tabs[0].y)
        self.assertTrue(all(0<=b.x<b.x+b.w<p.w for b in p.tabs))
        self.assertLessEqual(max(b.y+b.h for b in p.tabs),min(b.y for b in p.rows))
