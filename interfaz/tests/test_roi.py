import unittest
import numpy as np
import cv2
from vision.settings import DEFAULT
from vision.roi import polygon, validate, prepare, accepts, visual, overlay
from vision.geometry import annotate
from test_vision import Result

class TestROI(unittest.TestCase):
    def setUp(self):
        self.frame=np.full((100,120,3),220,np.uint8)
        self.cfg={**DEFAULT,'roi_enabled':True,'roi_points':[[.2,.2],[.6,.2],[.6,.6],[.2,.6]]}
        self.pts=polygon(self.cfg,self.frame.shape)
    def test_validity(self):
        self.assertTrue(validate(self.cfg['roi_points']))
        self.assertFalse(validate([[0,0],[1,1],[0,1],[1,0]]))
        self.assertFalse(validate([[0,0],[.5,.5],[1,1]]))
    def test_crop_and_offset(self):
        img,(x,y),pts=prepare(self.frame,self.cfg)
        self.assertEqual((x,y),(23,19)); self.assertLess(img.shape[1],120)
        self.assertEqual(tuple(pts.shape),(4,2))
    def test_crop_zoom(self):
        a,_,_=prepare(self.frame,self.cfg)
        b,_,_=prepare(self.frame,{**self.cfg,'process_zoom':2})
        self.assertAlmostEqual(a.shape[1]/b.shape[1],2,delta=.1)
    def test_polygon_mask(self):
        cfg={**self.cfg,'roi_points':[[.1,.1],[.9,.1],[.5,.9]]}
        img,_,_=prepare(self.frame,cfg)
        self.assertTrue(np.any(img==114)); self.assertTrue(np.any(img==220))
    def test_reject_large_center_inside(self):
        box=np.array([[0,30],[119,30],[119,50],[0,50]],np.float32)
        self.assertFalse(accepts((50,40),box,self.pts,self.cfg))
        self.assertTrue(accepts((50,40),box,None,DEFAULT))
        self.assertFalse(accepts((50,40),box,None,{**DEFAULT,'size_filter':True,'min_length':10,'max_length':100}))
    def test_reject_outside(self):
        _,rows=annotate(self.frame,Result(),self.cfg)
        self.assertEqual([r['clase_id'] for r in rows],[1])
    def test_offset_full_coordinates(self):
        _,rows=annotate(self.frame,Result(),DEFAULT,(10,5))
        self.assertEqual((rows[0]['x_px'],rows[0]['y_px']),(60,45))
        self.assertEqual(rows[0]['ancho_px'],40)
    def test_visual_independent(self):
        img=visual(self.frame,{**self.cfg,'view_zoom':2})
        self.assertEqual(img.shape[:2],(50,60))
        self.assertEqual(prepare(self.frame,self.cfg)[0].shape,prepare(self.frame,{**self.cfg,'view_zoom':2})[0].shape)
        self.assertTrue(np.all(self.frame==220)); self.assertLess(overlay(self.frame,self.cfg)[0,0,0],220)
    def test_disabled_roi_full_frame(self):
        cfg={**self.cfg,'roi_enabled':False}
        img,offset,pts=prepare(self.frame,cfg)
        self.assertEqual(img.shape,self.frame.shape);self.assertEqual(offset,(0,0));self.assertIsNone(pts)
if __name__=='__main__':unittest.main()
