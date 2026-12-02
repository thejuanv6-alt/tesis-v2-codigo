import unittest,math
from vision import scara_math as s
class TestScara(unittest.TestCase):
    def setUp(self):self.c=s.DEFAULT.copy()
    def test_transform(self):self.assertEqual(s.belt(self.c,0,0),(190,155));self.assertEqual(s.belt(self.c,10,20),(200,135))
    def test_rotation(self):
        self.c['rotation']=90; x,y=s.belt(self.c,10,20);self.assertAlmostEqual(x,210);self.assertAlmostEqual(y,165)
    def test_round_trip(self):
        for sign1 in (-1,1):
            for sign2 in (-1,1):
                self.c.update(sign1=sign1,sign2=sign2)
                for q1 in (0,30,90,175):
                    for q2 in (-150,-90,-20,0):
                        xy=s.fk(self.c,q1,q2)[1];_,sol=s.ik(self.c,*xy)
                        self.assertTrue(sol,(q1,q2,sign1,sign2,xy));self.assertTrue(any(math.dist((q1,q2),a[:2])<1e-5 for a in sol))
    def test_outside(self):self.assertFalse(s.ik(self.c,1000,0)[1]);self.assertFalse(s.ik(self.c,0,0)[1])
    def test_joint_limit(self):
        c={**self.c,'offset1':0,'offset2':0};self.assertFalse(s.ik(c,0,-364.5)[1])
    def test_z(self):self.assertEqual(s.z_top(self.c,14),(50,True));self.assertEqual(s.z_top(self.c,70),(-6,False))
    def test_wrist(self):
        c={**self.c,'offset1':0,'offset2':0};self.assertEqual(s.wrist(c,0,0,45),[45]);self.assertFalse(s.wrist(c,0,0,170))
    def test_validation(self):
        with self.assertRaises(ValueError):s.validate({**self.c,'sign1':0})
if __name__=='__main__':unittest.main()
