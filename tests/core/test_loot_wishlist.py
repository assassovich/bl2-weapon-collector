import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from weapon_collector.loot_alerts import LootAlerts, Signal
from weapon_collector.loot_wishlist import Wishlist, LootSignature, classify


class WishlistTest(unittest.TestCase):
    def test_existing_legendary_wishes_share_stars_and_match_only_exact_parts(self):
        model = 'item|willowgrenademod|gm_fastball|grenademod_fastball|tediore'
        part = 'gd_grenademods.accessory.accessory_shock_grade2'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'wishlist.json'
            saved = json.dumps({'schema': 1, 'parts': [[model, 8, 'Delta', part]]}).encode()
            path.write_bytes(saved)
            wishes = Wishlist(path)
            for raw in (5, 7, 8, 9, 10):
                with self.subTest(raw=raw):
                    self.assertEqual(wishes.parts_for(model.upper(),raw,'Delta'), {part})
                    drop = LootSignature(model,raw,(('Delta',part),))
                    self.assertEqual(classify(drop,wishes.read(),set()).wanted, drop.parts)
            for drop in (LootSignature(model,6,(('Delta',part),)),
                         LootSignature(model,501,(('Delta',part),)),
                         LootSignature(model,9,(('Delta','gd_grenademods.accessory.accessory_explosive'),)),
                         LootSignature(model,9,(('Epsilon',part),)),
                         LootSignature(model+'-other',9,(('Delta',part),))):
                self.assertEqual(classify(drop,wishes.read(),set()).wanted, ())
            self.assertEqual(path.read_bytes(), saved)

    def test_unmarking_from_another_legendary_score_removes_legacy_aliases_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'wishlist.json'
            keep = [['model',6,'Delta','part'], ['model',8,'Delta','other']]
            path.write_text(json.dumps({'schema':1,'parts':keep+[['model',8,'Delta','part'],['model',10,'Delta','part']]}))
            wishes=Wishlist(path)
            self.assertFalse(wishes.toggle('MODEL',9,'Delta','PART'))
            self.assertEqual(json.loads(path.read_bytes())['parts'], keep)
            self.assertTrue(wishes.toggle('MODEL',9,'Delta','PART'))
            self.assertIn(['model',9,'Delta','part'], json.loads(path.read_bytes())['parts'])

    def test_ground_scan_accepts_an_exact_desired_part_at_another_legendary_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            wishes = Wishlist(Path(tmp)/'wishlist.json')
            wishes.toggle('Comet',8,'Delta','Shock')
            sdk = SimpleNamespace(logging=SimpleNamespace(warning=lambda msg: self.fail(msg)))
            rt = SimpleNamespace(slots_for=lambda _: {'Delta':'Element'}, scope=lambda _: 'Comet',
                                 protected=lambda _: False, active_parts=lambda x: {'Delta':x.part},
                                 options_for=lambda x,_: {x.part:object(), 'OtherCompatible':object()})
            def pickup(addr,raw,part):
                item = SimpleNamespace(_get_address=lambda: addr+10, GetRarityLevel=lambda: raw, part=part,
                                       GetMark=lambda: 0, CanInventoryBeDroppedByOwner=lambda: True)
                return SimpleNamespace(_get_address=lambda:addr,bDeleteMe=False,Inventory=item)
            rows=[pickup(2,9,'Shock'), pickup(3,9,'Explosive'), pickup(4,6,'Shock')]
            world = SimpleNamespace(_get_address=lambda:1,GetStreamingPersistentMapName=lambda:'TestMap')
            pc=SimpleNamespace(WorldInfo=world,GetWillowGlobals=lambda:SimpleNamespace(PickupList=rows))
            notices, played = [], []
            alerts=LootAlerts(sdk,lambda x:lambda:x,rt,SimpleNamespace(read=set),wishes,lambda *a:notices.append(a))
            alerts.solo_player=lambda _: True
            alerts._marker=lambda *_: None
            alerts._apply_beam=lambda *_: None
            alerts.audio.play=played.append
            alerts.scan(pc,10.0)
            alerts.scan(pc,12.0)
            self.assertEqual(set(alerts.signals),{2})
            self.assertEqual(played,[pc])
            self.assertEqual(len(notices),1)

    def test_exact_model_rarity_slot_and_part_and_shared_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'wishlist.json'
            wish=Wishlist(p)
            self.assertTrue(wish.toggle('ModelA',3,'Grip','Part.X'))
            same=LootSignature('modela',3,(('Grip','part.x'),))
            self.assertEqual(classify(same,Wishlist(p).read(),set()).wanted,(('Grip','part.x'),))
            for signature in (LootSignature('ModelA',4,same.parts), LootSignature('ModelB',3,same.parts), LootSignature('ModelA',3,(('Barrel','Part.X'),))):
                self.assertEqual(classify(signature,wish.read(),set()).wanted,())
            self.assertFalse(wish.toggle('modela',3,'Grip','part.x'))
            self.assertEqual(Wishlist(p).read(),set())

    def test_unlocked_parts_are_not_alerted_as_new_or_wanted(self):
        with tempfile.TemporaryDirectory() as tmp:
            wish=Wishlist(Path(tmp)/'wish.json')
            wish.toggle('ModelA',3,'Grip','X')
            drop=LootSignature('ModelA',3,(('Grip','X'),('Barrel','Y'),('Barrel','Y')))
            self.assertEqual(classify(drop,wish.read(),{('modela','Grip','x')}).new,(('Barrel','Y'),))
            self.assertEqual(classify(drop,wish.read(),{('modela','Grip','x')}).wanted,())

    def test_corrupt_wishlist_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'wish.json'; p.write_bytes(b'broken')
            with self.assertRaises(ValueError):
                Wishlist(p).toggle('ModelA',3,'Grip','X')
            self.assertEqual(p.read_bytes(),b'broken')


class WishlistLootBeamTest(unittest.TestCase):
    def test_only_height_changes_and_native_color_updates_survive_unmarking(self):
        sdk = SimpleNamespace(make_struct=lambda _, **v: SimpleNamespace(**v))
        weak = lambda value: lambda: value
        alerts = LootAlerts(sdk, weak, None, None, None, None)
        for color in ((0.1, 0.4, 1.0), (1.0, 0.45, 0.05)):
            with self.subTest(color=color):
                original = SimpleNamespace(X=1.5, Y=0.8, Z=1.2)
                parameter = SimpleNamespace(Name='RColor', Vector=SimpleNamespace(X=color[0],Y=color[1],Z=color[2]))
                writes = []
                ps = SimpleNamespace(Scale3D=original, InstanceParameters=[parameter],
                                     SetVectorParameter=lambda *args: writes.append(args))
                ps.SetScale3D = lambda scale: setattr(ps,'Scale3D',scale)
                pickup = SimpleNamespace(PickupParticleComponent=ps, bDeleteMe=False)
                sig = Signal(weak(pickup))
                alerts._apply_beam(pickup, sig)
                self.assertEqual((ps.Scale3D.X,ps.Scale3D.Y),(original.X,original.Y))
                self.assertAlmostEqual(ps.Scale3D.Z, original.Z * 2.0)
                alerts._apply_beam(pickup, sig)
                self.assertAlmostEqual(ps.Scale3D.Z, original.Z * 2.0)
                parameter.Vector.X = .75  # engine updated the real color while tracked
                alerts._restore_beam(sig)
                self.assertEqual(ps.Scale3D, original)
                self.assertEqual(parameter.Vector.X, .75)
                self.assertEqual(writes, [])
