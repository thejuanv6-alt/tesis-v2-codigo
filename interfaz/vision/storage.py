import csv
import json
from datetime import datetime
from pathlib import Path
import cv2
from .settings import OUTPUT

FIELDS = ['fecha','fotograma','modelo','dispositivo','espejo','rotacion','resolucion','roi_config','id','clase_id','clase','confianza','x_px','y_px','ancho_px','alto_px','angulo_deg']

def stamp():
    return datetime.now().strftime('%Y%m%d_%H%M%S_%f')

def image_write(path, image):
    ok, data = cv2.imencode('.png',image)
    if not ok: raise OSError('No se pudo codificar la imagen')
    Path(path).write_bytes(data.tobytes())

def csv_write(writer, packet):
    base = dict(fecha=packet['time'],fotograma=packet['seq'],modelo=packet['model'],dispositivo=packet['device'],
                espejo=packet['mirror'],rotacion=packet['rotation'],resolucion=packet['resolution'], roi_config=json.dumps(packet.get('roi_config',{}),ensure_ascii=False,separators=(',',':')))
    for row in packet['rows'] or [{}]:
        writer.writerow({**base, **row})

def snapshot(packet, include_csv=True):
    folder = OUTPUT / 'capturas' / stamp(); folder.mkdir(parents=True)
    image_write(folder/'original.png',packet['original'])
    image_write(folder/'procesada.png',packet['image'])
    if include_csv:
        with (folder/'detecciones.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=FIELDS); writer.writeheader(); csv_write(writer,packet)
    return folder

class Recorder:
    """Video de fotogramas procesados; CSV con tiempo real de adquisición."""
    def __init__(self, packet, fps):
        self.folder = OUTPUT/'videos'/stamp(); self.folder.mkdir(parents=True)
        h,w = packet['image'].shape[:2]
        self.size=(w,h)
        self.video = cv2.VideoWriter(str(self.folder/'procesado.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps,self.size)
        self.file = None
        try:
            if not self.video.isOpened(): raise OSError('Códec MP4 no disponible')
            self.file = (self.folder/'detecciones.csv').open('w',encoding='utf-8-sig',newline='')
            self.writer = csv.DictWriter(self.file,fieldnames=FIELDS); self.writer.writeheader()
        except Exception:
            self.close(); raise
    def add(self, packet):
        img = packet['image']
        if (img.shape[1],img.shape[0]) != self.size:
            raise ValueError('Cambió la resolución; inicia una nueva grabación.')
        self.video.write(img); csv_write(self.writer,packet)
    def close(self):
        self.video.release()
        if self.file: self.file.close(); self.file=None
