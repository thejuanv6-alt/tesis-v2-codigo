"""Geometría exclusivamente en el plano de imagen (píxeles)."""
import math
import cv2
import numpy as np
from .settings import NAMES
from .roi import accepts, polygon as roi_polygon

COLORS = {0:(255,200,30), 1:(80,220,80), 2:(65,145,255)}

def transform(frame, mirror, rotation):
    if rotation:
        frame = cv2.rotate(frame, {90:cv2.ROTATE_90_CLOCKWISE, 180:cv2.ROTATE_180, 270:cv2.ROTATE_90_COUNTERCLOCKWISE}[rotation])
    return cv2.flip(frame, 1) if mirror else frame

def axis(w, h, radians, threshold=1.15):
    """Eje sin polaridad, horario desde +X, [0,180); None si casi cuadrado."""
    if min(w,h) <= 0 or max(w,h)/min(w,h) < threshold:
        return None
    return (math.degrees(radians) + (90 if h > w else 0)) % 180

def annotate(frame, result, cfg, offset=(0,0), roi=None):
    output = frame.copy()
    rows = []
    if roi is None: roi=roi_polygon(cfg,frame.shape)
    if result.obb is None:
        raise ValueError('El resultado no contiene OBB; comprueba los pesos.')
    obb = result.obb.cpu()
    for cid, conf, rect, polygon in zip(obb.cls.numpy(), obb.conf.numpy(), obb.xywhr.numpy(), obb.xyxyxyxy.numpy()):
        cid = int(cid)
        if cid not in cfg['classes']:
            continue
        x,y,w,h,r = map(float, rect)
        x+=offset[0]; y+=offset[1]
        polygon=np.asarray(polygon,np.float32)+np.asarray(offset,np.float32)
        if not accepts((x,y),polygon,roi,cfg): continue
        a = axis(w,h,r)
        name = NAMES.get(cid, str(cid))
        rows.append(dict(id=len(rows)+1, clase_id=cid, clase=name, confianza=float(conf), x_px=x, y_px=y,
                         ancho_px=w, alto_px=h, angulo_deg=a))
        color = COLORS.get(cid,(255,255,255))
        pts = np.rint(polygon).astype(np.int32)
        cv2.polylines(output,[pts],True,color,cfg['thickness'],cv2.LINE_AA)
        p = (round(x),round(y))
        if cfg['center']:
            cv2.drawMarker(output,p,color,cv2.MARKER_CROSS,16,2)
        if cfg['angle'] and a is not None:
            rad = math.radians(a); l = max(w,h)/2
            dx,dy = math.cos(rad)*l,math.sin(rad)*l
            cv2.line(output,(round(x-dx),round(y-dy)),(round(x+dx),round(y+dy)),color,2,cv2.LINE_AA)
        parts = []
        if cfg['labels']: parts.append(name)
        if cfg['confidence']: parts.append(f'{conf:.0%}')
        if cfg['center']: parts.append(f'({x:.0f}, {y:.0f})')
        if cfg['angle']: parts.append(f'{a:.1f} deg' if a is not None else 'Ang: N/D')
        if parts:
            text = ' | '.join(parts)
            (tw,th), baseline = cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.45,1)
            tx = max(0,min(int(pts[:,0].min()),frame.shape[1]-tw-6))
            ty = max(th+5,min(int(pts[:,1].min())-5,frame.shape[0]-baseline-2))
            cv2.rectangle(output,(tx,ty-th-4),(tx+tw+5,ty+baseline),color,-1)
            cv2.putText(output,text,(tx+2,ty),cv2.FONT_HERSHEY_SIMPLEX,.45,(10,15,20),1,cv2.LINE_AA)
    return output,rows
