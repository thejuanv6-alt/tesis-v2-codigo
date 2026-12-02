import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import math
import numpy as np
import cv2
from vision.geometry import axis, transform, annotate
from vision.storage import snapshot, Recorder

class Tensor:
    def __init__(self,data): self.data=np.asarray(data)
    def numpy(self): return self.data
class OBB:
    cls=Tensor([1,2]); conf=Tensor([.9,.8]); xywhr=Tensor([[50,40,40,10,0],[80,80,20,20,0]])
    xyxyxyxy=Tensor([[[30,35],[70,35],[70,45],[30,45]],[[70,70],[90,70],[90,90],[70,90]]])
    def cpu(self):return self
class Result:obb=OBB()

class Tests(unittest.TestCase):
    def test_axis(self):
        self.assertAlmostEqual(axis(40,10,math.pi/4),45)
        self.assertAlmostEqual(axis(10,40,math.pi/4),135)
        self.assertIsNone(axis(20,20,0))
        self.assertIsNone(axis(0,20,0))
        self.assertAlmostEqual(axis(40,10,-math.pi/4),135)
    def test_transform(self):
        x=np.arange(18,dtype=np.uint8).reshape(2,3,3)
        self.assertTrue(np.array_equal(transform(x,False,90),cv2.rotate(x,cv2.ROTATE_90_CLOCKWISE)))
        self.assertTrue(np.array_equal(transform(x,True,0),x[:,::-1]))
        self.assertTrue(np.array_equal(transform(x,False,180),x[::-1,::-1]))
        self.assertTrue(np.array_equal(transform(x,False,270),cv2.rotate(x,cv2.ROTATE_90_COUNTERCLOCKWISE)))
    def packet(self):
        from vision.settings import DEFAULT
        frame=np.zeros((100,120,3),dtype=np.uint8)
        out,rows=annotate(frame,Result(),DEFAULT)
        self.assertEqual(len(rows),2); self.assertEqual(rows[0]['x_px'],50); self.assertIsNone(rows[1]['angulo_deg']); self.assertTrue(out.any()); self.assertFalse(frame.any())
        return dict(original=frame,image=out,rows=rows,seq=1,time='2026-01-01T00:00:00',model='test.pt',device='cpu',mirror=False,rotation=0,resolution='120 × 100')
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d, patch('vision.storage.OUTPUT',Path(d)):
            folder=snapshot(self.packet()); self.assertTrue((folder/'original.png').exists()); self.assertTrue((folder/'procesada.png').exists()); self.assertIn('cilindricas',(folder/'detecciones.csv').read_text(encoding='utf-8-sig'))
    def test_filter(self):
        from vision.settings import DEFAULT
        _,rows=annotate(np.zeros((100,120,3),dtype=np.uint8),Result(),{**DEFAULT,'classes':[2]});self.assertEqual([x['clase_id'] for x in rows],[2])
    def test_record(self):
        with tempfile.TemporaryDirectory() as d, patch('vision.storage.OUTPUT',Path(d)):
            p=self.packet(); rec=Recorder(p,10); rec.add(p); rec.add(p); rec.close(); cap=cv2.VideoCapture(str(rec.folder/'procesado.mp4')); ok,frame=cap.read(); cap.release(); self.assertTrue(ok);self.assertEqual(frame.shape,p['image'].shape)

if __name__=='__main__':unittest.main()
