import sys
from pathlib import Path
import cv2, numpy as np, torch, torchvision, ultralytics, PySide6
from vision.settings import models, load, save, CONFIG

def main():
    print('Python:',sys.version, '\nEjecutable:',sys.executable)
    for name, module in [('OpenCV',cv2),('NumPy',np),('Ultralytics',ultralytics),('PyTorch',torch),('Torchvision',torchvision),('PySide6',PySide6)]:
        print(name,module.__version__)
    print('CUDA compilada:',torch.version.cuda)
    gpu=False
    try:
        if not torch.cuda.is_available(): raise RuntimeError('CUDA no disponible')
        print('GPU:',torch.cuda.get_device_name(0), 'CC:',torch.cuda.get_device_capability(0))
        print('Arquitecturas:',torch.cuda.get_arch_list())
        print('VRAM total GiB:',round(torch.cuda.get_device_properties(0).total_memory/2**30,2))
        x=torch.ones((1,1,16,16),device='cuda:0')
        y=torch.nn.functional.conv2d(x,torch.ones((1,1,3,3),device='cuda:0'))
        assert y[0,0,0,0].item()==9
        torchvision.ops.nms(torch.tensor([[0.,0.,3.,3.]],device='cuda:0'),torch.tensor([.9],device='cuda:0'),.5)
        torch.cuda.synchronize(); gpu=True; print('Pruebas CUDA y NMS: OK')
    except Exception as exc:
        print('AVISO: GPU no comprobada:',exc, '\nUsa CPU o actualiza el controlador NVIDIA.')
    if '--configure' in sys.argv:
        cfg=load()
        if not CONFIG.exists() or not gpu:
            cfg['device']='0' if gpu else 'cpu'; save(cfg)
    print('Modelos detectados:')
    for path in models(): print(' ',path)
    args=[x for x in sys.argv[1:] if x!='--configure']
    if args:
        from ultralytics import YOLO
        path=Path(args[0]); assert path.is_file(),path
        m=YOLO(str(path)); assert m.task=='obb'; print('Clases:',m.names)
        r=m.predict(np.zeros((320,320,3),dtype=np.uint8),imgsz=320,device=0 if gpu else 'cpu',half=False,verbose=False)[0]
        assert r.obb is not None
        print('Inferencia sintetica OK (no mide precision):',r.speed)
if __name__=='__main__': main()
