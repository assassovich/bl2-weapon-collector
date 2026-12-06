import importlib,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
from test_gear_runtime import GearItem
from test_swap_retention import ns, add_fixture
from weapon_collector.catalog import Catalog


class CometRefresh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stub=types.ModuleType('unrealsdk.unreal')
        stub.WrappedStruct=lambda _,**f:ns(**f)
        with patch.dict(sys.modules,{'unrealsdk.unreal':stub}):
            cls.rt=importlib.import_module('weapon_collector.runtime')

    def setUp(self):
        self.item=GearItem()
        self.item.DefinitionData.GameStage=12
        self.item.cat.InventoryDefinition.BetaParts.WeightedParts[-1].Manufacturers=[]
        self.item.rarity_by_part={self.item.first.path:9,self.item.second.path:9,self.item.foreign.path:8}
        self.item.CalculateItemRarityLevel=lambda:9
        self.item.StaticCalculateItemRarityLevel=lambda d:(self.item.rarity_by_part[d.BetaItemPartDefinition.path],d)
        self.inv=ns(Backpack=[self.item],UpdateBackpackInventoryCount=lambda:None)
        self.inv.AddBackpackInventory=self.inv.Backpack.append
        self.inv.RemoveInventoryFromBackpack=self.inv.Backpack.remove
        self.pc=ns(Pawn=ns(Class=ns(Name='WillowPlayerPawn')),WorldInfo=ns(NetMode=0,GRI=None),GetPawnInventoryManager=lambda:self.inv)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.cat=Catalog(Path(tmp.name)/'catalog.json')
        for p in (self.item.second,self.item.foreign):self.cat.salvage(self.rt.scope(self.item),'Beta',p.path,lambda:True)

    def test_change_in_native_rarity_is_filtered_even_for_unlocked_part(self):
        self.assertIn(self.item.second.path,self.rt.options_for(self.item,'Beta'))
        self.assertNotIn(self.item.foreign.path,self.rt.options_for(self.item,'Beta'))
        self.assertFalse(self.rt.install(self.pc,self.rt.inspect_weapon(self.item),self.item.foreign.path,self.cat,'Beta'))

    def test_successful_swap_uses_clean_actor_and_keeps_identity(self):
        add_fixture(self.pc,self.inv,self.item)
        original_id=self.item.DefinitionData.UniqueId
        before=self.item.first
        fresh=self.rt.install(self.pc,self.rt.inspect_weapon(self.item),self.item.second.path,self.cat,'Beta')
        self.assertIs(fresh,self.inv.Backpack[0])
        self.assertIsNot(fresh,self.item)
        self.assertIs(fresh.DefinitionData.BetaItemPartDefinition,self.item.second)
        self.assertIs(self.item.DefinitionData.BetaItemPartDefinition,before)
        self.assertEqual(fresh.DefinitionData.UniqueId,original_id)
        self.assertEqual(fresh.GetMark(),self.item.GetMark())

    def test_element_rows_use_icon_and_keep_grade(self):
        from weapon_collector import part_names
        renderer=getattr(part_names,'element_badge',lambda p:(None,part_names.label(p)))
        badges=[renderer('GD_GrenadeMods.Accessory.Accessory_'+kind+'_Grade3') for kind in ('Corrosive','Slag','Shock','Incendiary')]
        self.assertEqual([frame for frame,_ in badges],[3,5,1,2])
        self.assertEqual([grade for _,grade in badges],['III']*4)
