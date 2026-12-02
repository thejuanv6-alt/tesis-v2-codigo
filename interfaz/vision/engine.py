"""Captura e inferencia independientes; intercambio de un solo fotograma reciente."""
import threading
import time
from datetime import datetime
from pathlib import Path
import cv2
import numpy as np
from .geometry import annotate, transform
from .roi import prepare, overlay
from .settings import NAMES, DEFAULT
from .storage import Recorder


def camera_open(index):

    for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
        cap = cv2.VideoCapture(index,backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE,1)
            return cap
        cap.release()
    raise OSError(f'No se pudo abrir la cámara {index}')


def scan_cameras(limit=8):
    found=[]
    for i in range(limit):
        try:
            cap=camera_open(i)
            try:
                ok,frame=cap.read()
                if ok and frame is not None: found.append(i)
            finally: cap.release()
        except Exception: pass
    return found

class Engine:
    def __init__(self):
        self.lock=threading.RLock(); self.quit=threading.Event()
        self.cfg=DEFAULT.copy(); self.rev=0; self.gen=0; self.seq=0
        self.source_id=None; self.frame=None; self.packet=None; self.capture=None; self.capture_stop=None
        self.request_model=None; self.loaded=''; self.loading=False
        self.mode='preview'; self.source_state='Sin fuente'; self.status='Listo'; self.error=''; self.error_id=0
        self.record=False; self.record_path=''; self.gpu=''; self.vram=None
        self.worker=threading.Thread(target=self._infer, name='inferencia',daemon=True); self.worker.start()

    def fail(self, exc):
        with self.lock: self.error=str(exc); self.error_id+=1; self.status='Error'

    def update(self,cfg):
        with self.lock:
            new=cfg.copy()
            if new != self.cfg: self.cfg=new; self.rev+=1

    def load(self,path):
        with self.lock:
            if self.loading: return
            if path==self.loaded: self.status='Modelo ya cargado'; return
            self.request_model=path; self.loading=True; self.mode='preview'; self.record=False; self.rev+=1
            self.status='Cargando modelo…'

    def set_mode(self,mode):
        with self.lock:
            if mode=='detect' and (not self.loaded or self.loading): raise ValueError('Carga primero un modelo OBB.')
            if mode=='detect' and self.frame is None and (not self.capture or not self.capture.is_alive()): raise ValueError('Abre una fuente primero.')
            self.mode=mode; self.rev+=1
            if mode!='detect': self.record=False
            self.status={'detect':'Detectando','pause':'Detección pausada','preview':'Vista previa'}[mode]

    def start_source(self,kind,value):
        with self.lock:
            if self.capture and self.capture.is_alive(): raise ValueError('Detén la fuente anterior y espera su liberación.')
            self.gen+=1; g=self.gen; self.source_id=(kind,value); self.frame=None; self.packet=None; self.rev+=1
            self.source_state='Abriendo…'; self.status='Abriendo fuente'; self.mode='preview'; self.record=False; self.capture_stop=threading.Event()
            self.capture=threading.Thread(target=self._capture,args=(g,kind,value,self.capture_stop),daemon=True,name='captura')
            self.capture.start()

    def stop(self):
        with self.lock:
            if self.capture_stop: self.capture_stop.set()
            self.gen+=1; self.frame=None; self.packet=None; self.mode='preview'; self.record=False; self.rev+=1
            self.source_state='Deteniendo…' if self.capture and self.capture.is_alive() else 'Sin fuente'; self.status='Detenido'

    def _publish(self,g,frame):
        with self.lock:
            if g!=self.gen: return
            self.seq+=1; self.frame=(self.seq,frame,datetime.now().isoformat(timespec='milliseconds'))

    def _capture(self,g,kind,value,stop):
        cap=None
        try:
            if kind=='Imagen':
                img=cv2.imdecode(np.fromfile(value,dtype=np.uint8),cv2.IMREAD_COLOR)
                if img is None: raise OSError('Imagen ilegible')
                self._publish(g,img)
                with self.lock:
                    if g==self.gen:
                        self.source_state='Imagen cargada'
                        if self.mode=='preview': self.status='Vista previa'
                return
            cap=camera_open(int(value)) if kind=='Cámara' else cv2.VideoCapture(str(value))
            if not cap.isOpened(): raise OSError('No se pudo abrir la fuente')
            fps=cap.get(cv2.CAP_PROP_FPS); fps=fps if 1<=fps<=240 else 30
            with self.lock:
                if g==self.gen:
                    self.source_state='Cámara activa' if kind=='Cámara' else 'Video activo'
                    if self.mode=='preview': self.status='Vista previa'
            failures=0; target=time.monotonic()
            while not stop.is_set() and not self.quit.is_set():
                with self.lock: paused=self.mode=='pause'
                if kind=='Video' and paused:
                    stop.wait(.03); target=time.monotonic(); continue
                ok,img=cap.read()
                if not ok or img is None:
                    if kind=='Video':
                        with self.lock:
                            if g==self.gen: self.source_state='Fin del video'
                        break
                    failures+=1
                    if failures>=10: raise OSError('Cámara desconectada o sin fotogramas')
                    stop.wait(.05); continue
                failures=0; self._publish(g,img)
                if kind=='Video':
                    target+=1/fps; stop.wait(max(0,target-time.monotonic()))
        except Exception as exc:
            with self.lock:
                if g==self.gen: self.source_state='Error de fuente'; self.mode='preview'; self.record=False; self.rev+=1; self.fail(exc)
        finally:
            if cap is not None: cap.release()
            with self.lock:
                if stop.is_set() or self.quit.is_set(): self.source_state='Sin fuente'

    def _infer(self):
        model=None; rec=None; last=None; prev=None; fps=0.; last_metric=0; metric_device=None
        try:
            import torch
            from ultralytics import YOLO
            with self.lock:
                self.gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CUDA no disponible'
        except Exception as exc: self.fail(exc); return
        try:
            while not self.quit.is_set():
                with self.lock:
                    path=self.request_model; self.request_model=None
                    cfg=self.cfg.copy(); mode=self.mode; frame=self.frame; g=self.gen; rev=self.rev; record=self.record; loaded=self.loaded; state=self.source_state; source_id=self.source_id
                if path is not None:
                    try:
                        if not Path(path).is_file(): raise FileNotFoundError(path)
                        candidate=YOLO(path)
                        if candidate.task!='obb': raise ValueError('El archivo no es un modelo OBB.')
                        if dict(candidate.names)!=NAMES: raise ValueError(f'Clases incompatibles: {candidate.names}')
                        model=candidate; candidate=None; metric_device=None
                        with self.lock: self.loaded=path; self.status='Modelo cargado'; self.rev+=1
                    except Exception as exc: self.fail(exc)
                    finally:
                        candidate=None
                        with self.lock: self.loading=False
                    continue
                if not record or mode!='detect' or state in ('Fin del video','Error de fuente','Sin fuente'):
                    if rec: rec.close(); rec=None
                    if record:
                        with self.lock: self.record=False
                if mode=='pause' or frame is None:
                    prev=None; fps=0.; self.quit.wait(.015); continue
                seq,raw,ts=frame; key=(g,seq,rev)
                if key==last:
                    self.quit.wait(.01); continue
                last=key
                try:
                    original=transform(raw,cfg['mirror'],cfg['rotation'])
                    img=original; rows=[]; ms=None; device='—'; predicted=False
                    if mode=='detect' and model is not None:
                        device=cfg['device']
                        if device=='0' and not torch.cuda.is_available(): raise RuntimeError('CUDA no disponible. Selecciona CPU.')
                        if metric_device!=device:

                            model.predictor=None; metric_device=device
                        predicted=True
                        if cfg['classes']:
                            input_img,offset,roi=prepare(original,cfg)
                            result=model.predict(source=input_img,conf=cfg['conf'],iou=cfg['iou'],imgsz=cfg['imgsz'],device=device,
                                                 classes=cfg['classes'],half=False,verbose=False,save=False,show=False)[0]
                            img,rows=annotate(original,result,cfg,offset,roi); ms=result.speed.get('inference'); predicted=True
                        if device=='0' and time.monotonic()-last_metric>1:
                            try:
                                free,total=torch.cuda.mem_get_info(0)
                                with self.lock: self.vram=((total-free)/2**30,total/2**30)
                            except Exception:
                                with self.lock: self.vram=None
                            last_metric=time.monotonic()
                    clean=img
                    img=overlay(img,cfg)
                    now=time.monotonic()
                    if prev is not None and prev[0]!=seq and prev[2]==mode:
                        inst=1/max(now-prev[1],1e-6); fps=inst if not fps else .2*inst+.8*fps
                    elif prev is None or prev[2]!=mode: fps=0.
                    prev=(seq,now,mode)
                    packet=dict(source_id=source_id,seq=seq,time=ts,original=raw,image=img,clean=clean,transformed=original,rows=rows,ms=ms,fps=fps,device=device,model=loaded if predicted else '',
                                mirror=cfg['mirror'],rotation=cfg['rotation'],resolution=f'{original.shape[1]} × {original.shape[0]}',mode=mode,wall=now,roi_config={k:cfg[k] for k in ('roi_enabled','roi_points','roi_crop','roi_center','roi_overlap','size_filter','min_length','max_length','process_zoom','roi_show','view_zoom','view_roi')})
                    with self.lock:
                        valid=g==self.gen and rev==self.rev and mode==self.mode
                        if valid: self.packet=packet
                        record=self.record and valid
                    if record and mode=='detect' and state not in ('Fin del video','Error de fuente'):
                        try:
                            if rec is None:
                                rec=Recorder(packet,max(1,min(60,fps or 20)))
                                with self.lock: self.record_path=str(rec.folder)
                            rec.add(packet)
                        except Exception as exc:
                            if rec: rec.close(); rec=None
                            with self.lock: self.record=False; self.fail(exc)
                except Exception as exc:
                    with self.lock:
                        if g==self.gen: self.mode='preview'; self.record=False; self.rev+=1; self.fail(exc)
                    prev=None; fps=0
        finally:
            if rec: rec.close()
            model=None

    def recording(self,on):
        with self.lock:
            if on and (self.mode!='detect' or self.source_state not in ('Cámara activa','Video activo')): raise ValueError('Inicia detección en una fuente de video activa.')
            self.record=on; self.rev+=1

    def inspect(self):
        with self.lock:
            return dict(packet=self.packet,loaded=self.loaded,loading=self.loading,mode=self.mode,source=self.source_state,
                        status=self.status,error=self.error,error_id=self.error_id,record=self.record,record_path=self.record_path,
                        gpu=self.gpu,vram=self.vram,busy=bool(self.capture and self.capture.is_alive()))

    def close(self):
        self.stop(); self.quit.set()
        if self.capture: self.capture.join(timeout=.1)
        self.worker.join(timeout=.1)

    def alive(self):
        return self.worker.is_alive() or bool(self.capture and self.capture.is_alive())
