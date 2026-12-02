import unittest
import numpy as np
from vision.homography import build,locate,project,check,verified,compatible
from vision.serial_protocol import encode_cm
class Homography(unittest.TestCase):
    def setUp(self):
        self.sig=[['Cámara',0],640,480,False,0]; self.pts=[[50,100],[580,110],[550,350],[70,330]]; self.cal=build(self.pts,56,12.5,self.sig)
    def test_corners(self):
        for p,expected in zip(self.pts,[(0,0),(56,0),(56,12.5),(0,12.5)]): np.testing.assert_allclose(project(self.cal['H'],p),expected,atol=1e-6)
    def test_interior(self):
        p=project(np.linalg.inv(self.cal['H']),(28,6.25)); np.testing.assert_allclose(locate(self.cal,p),(28,6.25))
    def test_outside(self):self.assertIsNone(locate(self.cal,(0,0)))
    def test_crossed(self):self.assertRaises(ValueError,build,[self.pts[i] for i in [0,2,1,3]],56,12.5,self.sig)
    def test_signature(self):
        p=dict(source_id=('Cámara',0),transformed=np.zeros((480,640,3)),mirror=False,rotation=0); self.assertTrue(compatible(self.cal,p));p['mirror']=True; self.assertFalse(compatible(self.cal,p))
    def test_check(self):
        for known in [(10,3),(40,9)]:
            p=project(np.linalg.inv(self.cal['H']),known);self.cal['checks'].append(check(self.cal,p,known))
        self.assertTrue(verified(self.cal));self.cal['checks'][0]['error']=1;self.assertFalse(verified(self.cal))
    def test_independent(self):self.assertRaises(ValueError,check,self.cal,self.pts[0],(0,0))
    def test_cm(self):self.assertEqual(encode_cm(7,dict(clase_id=1,confianza=.937),(28,6.25),56,12.5),b'CM1,7,1,2800,625,-1,937,5600,1250\n')
    def test_cm_range(self):self.assertRaises(ValueError,encode_cm,7,dict(clase_id=1,confianza=.937),(57,6),56,12.5)
