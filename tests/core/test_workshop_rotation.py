from contextlib import nullcontext
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

import test_safety_catalog


class InspectionRotationTests(unittest.TestCase):
    setUp = test_safety_catalog.SafetyMenuTests.setUp

    def prepare(self):
        e=self.entry
        pitch=NS(X=0.,Y=.2,Z=0.,W=.98)
        yaw=NS(X=0.,Y=0.,Z=-.35,W=.94)
        old=Mock(Rotation=NS(Pitch=-850,Yaw=5020,Roll=1600))
        new=Mock(Rotation=NS(Pitch=0,Yaw=0,Roll=0))
        old._get_address.return_value=1
        new._get_address.return_value=2
        movie=NS(MyInspectionMesh=old,MeshRotation=NS(Pitch=15,Yaw=4,Roll=2),
                 MeshRotationQuat=NS(X=0.,Y=0.,Z=.1,W=.99),
                 MeshRotationPitchQuat=pitch,MeshRotationYawQuat=yaw,CurrentItemScale=2.)
        def native_refresh(_):
            movie.MyInspectionMesh=new
            pitch.Y=0.;pitch.W=1.
            yaw.Z=0.;yaw.W=1.
            movie.MeshRotation.Pitch=0
            movie.MeshRotationQuat.Z=0.
            movie.CurrentItemScale=25.
        movie.InspectItem=Mock(side_effect=native_refresh)
        e.inspection_movie=lambda:movie
        e.prevent_hooking_direct_calls=nullcontext
        e.show_native_comparison=Mock()
        return e,movie,old,new

    def test_native_redraw_keeps_visible_and_input_rotation(self):
        e,movie,old,new=self.prepare()
        part,baseline,pc=object(),object(),object()
        e.render_inspection(part,baseline=baseline,pc=pc,keep_rotation=True)
        movie.InspectItem.assert_called_once_with(part)
        e.show_native_comparison.assert_called_once_with(movie,pc,part,baseline)
        old.DetachFromAny.assert_called_once_with()
        new.SetRotation.assert_called_once_with(old.Rotation)
        self.assertEqual((movie.MeshRotationPitchQuat.Y,movie.MeshRotationYawQuat.Z),(.2,-.35))
        self.assertEqual((movie.MeshRotation.Pitch,movie.MeshRotationQuat.Z),(15,.1))
        self.assertEqual(movie.CurrentItemScale,25.)

    def test_native_redraw_is_unchanged_outside_workshop(self):
        e,movie,_,new=self.prepare()
        e.render_inspection(object())
        new.SetRotation.assert_not_called()
        self.assertEqual((movie.MeshRotationPitchQuat.Y,movie.MeshRotationYawQuat.Z),(0.,0.))

    def test_missing_rotation_fields_do_not_prevent_native_refresh(self):
        e,movie,old,new=self.prepare()
        del movie.MeshRotationYawQuat
        part=object()
        e.render_inspection(part,keep_rotation=True)
        movie.InspectItem.assert_called_once_with(part)
        old.DetachFromAny.assert_called_once_with()
        new.SetRotation.assert_not_called()
        self.assertEqual(movie.MeshRotationPitchQuat.Y,0.)

    def test_no_old_mesh_does_not_restore_stale_movie_rotation(self):
        e,movie,_,new=self.prepare()
        movie.MyInspectionMesh=None
        e.render_inspection(object(),keep_rotation=True)
        new.SetRotation.assert_not_called()
        self.assertEqual(movie.MeshRotationPitchQuat.Y,0.)
