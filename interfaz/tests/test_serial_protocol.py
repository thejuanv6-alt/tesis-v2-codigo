import unittest
from vision.serial_protocol import encode,reply_matches
class Protocol(unittest.TestCase):
    def setUp(self):self.row=dict(clase_id=1,x_px=320.5,y_px=180.2,angulo_deg=35.2,confianza=.937)
    def test_encode(self):self.assertEqual(encode(7,self.row,640,480),b'VIS1,7,1,3205,1802,352,937,640,480\n')
    def test_no_angle(self):self.row['angulo_deg']=None; self.assertIn(b',-1,',encode(7,self.row,640,480))
    def test_bad_center(self):self.row['x_px']=640; self.assertRaises(ValueError,encode,7,self.row,640,480)
    def test_ack(self):self.assertTrue(reply_matches('ACK1,7,1','ACK1,7,1'));self.assertFalse(reply_matches('ACK1,8,1','ACK1,7,1'))
