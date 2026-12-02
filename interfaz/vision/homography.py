"""Homografía de imagen transformada a plano de referencia, en cm."""
import math, json
import cv2
import numpy as np
from .settings import ROOT
PATH=ROOT/'config'/'homography.json'

def signature(p):
    h,w=p['transformed'].shape[:2]
    return [list(p['source_id']),w,h,bool(p['mirror']),int(p['rotation'])]

def project(H,xy):
    v=np.asarray(H,dtype=float)@np.array([*xy,1.],dtype=float)
    if not np.isfinite(v).all() or abs(v[2])<1e-10: raise ValueError('Punto no proyectable')
    return tuple((v[:2]/v[2]).tolist())

def build(points,length,width,sig):
    q=np.asarray(points,dtype=np.float32)
    if q.shape!=(4,2) or not np.isfinite(q).all() or not (0<length<=1000 and 0<width<=1000): raise ValueError('Cuatro puntos y dimensiones positivas requeridos')
    if not cv2.isContourConvex(q) or abs(cv2.contourArea(q))<100 or min(np.linalg.norm(q-np.roll(q,1,axis=0),axis=1))<5: raise ValueError('Puntos degenerados o cruzados; selecciona en orden')
    if np.any(q<0) or np.any(q[:,0]>sig[1]-1) or np.any(q[:,1]>sig[2]-1): raise ValueError('Puntos fuera de imagen')
    H=cv2.getPerspectiveTransform(q,np.float32([[0,0],[length,0],[length,width],[0,width]]))
    if not np.isfinite(H).all() or abs(np.linalg.det(H))<1e-12: raise ValueError('Homografía singular')
    return dict(points=q.tolist(),length=float(length),width=float(width),signature=sig,H=H.tolist(),checks=[],tolerance=.5)

def locate(cal,xy):
    if cv2.pointPolygonTest(np.float32(cal['points']),tuple(map(float,xy)),False)<0: return None
    x,y=project(cal['H'],xy)
    if not (-1e-4<=x<=cal['length']+1e-4 and -1e-4<=y<=cal['width']+1e-4): return None
    return max(0,min(cal['length'],x)),max(0,min(cal['width'],y))

def check(cal,xy,known):
    if not (0<=known[0]<=cal['length'] and 0<=known[1]<=cal['width']): raise ValueError('Referencia física fuera del rectángulo')
    measured=locate(cal,xy)
    if measured is None: raise ValueError('Punto fuera del rectángulo')
    if min(math.dist(xy,p) for p in cal['points'])<8: raise ValueError('Usa un punto independiente de las esquinas')
    if any(math.dist(xy,c['pixel'])<8 or math.dist(known,c['known'])<.5 for c in cal['checks']): raise ValueError('Usa una referencia distinta')
    return dict(pixel=list(xy),known=list(known),measured=list(measured),error=math.dist(measured,known))

def verified(cal):
    return len(cal['checks'])>=2 and all(c['error']<=cal['tolerance'] for c in cal['checks'])

def load():
    try:
        c=json.loads(PATH.read_text(encoding='utf-8')); new=build(c['points'],c['length'],c['width'],c['signature']); new['tolerance']=float(c['tolerance'])
        if not 0<new['tolerance']<=10: return None
        for r in c['checks']: new['checks'].append(check(new,r['pixel'],r['known']))
        return new
    except (OSError,ValueError,KeyError,TypeError,IndexError,cv2.error): return None

def save(cal):
    PATH.parent.mkdir(parents=True,exist_ok=True); tmp=PATH.with_suffix('.tmp'); tmp.write_text(json.dumps(cal,indent=2),encoding='utf-8'); tmp.replace(PATH)

def compatible(cal,p):
    return cal is not None and p is not None and cal['signature']==signature(p)
