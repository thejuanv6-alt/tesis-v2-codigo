"""Cinemática estática de simulación; no controla hardware. Unidades mm y grados."""
import math
import json
from .settings import ROOT
PATH = ROOT / 'config' / 'scara_sim.json'
DEFAULT = dict(dx=190.,dy=155.,length=560.,width=125.,rotation=0.,mirror_y=-1.,l1=228.,l2=136.5,offset1=45.,offset2=27.5,sign1=1.,sign2=1.,gap=64.,zmax=175.,offset3=0.,sign3=1.)
LIMITS=((0.,175.),(-150.,0.),(0.,160.))

def validate(c):
    c={k:float(c[k]) for k in DEFAULT}
    if not all(math.isfinite(v) for v in c.values()): raise ValueError('Parámetros no finitos')
    if any(c[k]<=0 for k in ('length','width','l1','l2')) or not 0<=c['gap']<=1000 or not 0<=c['zmax']<=175: raise ValueError('Dimensiones o Z inválidos')
    if any(c[k] not in (-1,1) for k in ('mirror_y','sign1','sign2','sign3')): raise ValueError('Sentidos deben ser +1 o -1')
    return c

def load():
    try: return validate({**DEFAULT,**json.loads(PATH.read_text(encoding='utf-8'))})
    except (OSError,ValueError,TypeError,KeyError): return DEFAULT.copy()

def save(c):
    c=validate(c); PATH.parent.mkdir(parents=True,exist_ok=True); tmp=PATH.with_suffix('.tmp'); tmp.write_text(json.dumps(c,indent=2),encoding='utf-8'); tmp.replace(PATH)

def belt(c,x,y):
    a=math.radians(c['rotation']); y*=c['mirror_y']; return (c['dx']+x*math.cos(a)-y*math.sin(a),c['dy']+x*math.sin(a)+y*math.cos(a))

def fk(c,q1,q2):
    a=math.radians(c['offset1']+c['sign1']*q1); b=a+math.radians(c['offset2']+c['sign2']*q2)
    elbow=(c['l1']*math.cos(a),c['l1']*math.sin(a)); tip=(elbow[0]+c['l2']*math.cos(b),elbow[1]+c['l2']*math.sin(b)); return elbow,tip

def equivalents(angle,offset,sign,lim):
    low,high=lim; q=(angle-offset)/sign; q=(q-low)%360+low
    if abs(q-(low+360))<1e-8:q=low
    return [max(low,min(high,q))] if low-1e-8<=q<=high+1e-8 else []

def ik(c,x,y):
    if not all(map(math.isfinite,(x,y))): raise ValueError('Objetivo no finito')
    a,b=c['l1'],c['l2']; r=math.hypot(x,y); cos2=(r*r-a*a-b*b)/(2*a*b)
    if cos2 < -1-1e-9 or cos2 > 1+1e-9:return 'Fuera del alcance radial',[]
    t=math.acos(max(-1,min(1,cos2))); out=[]
    for beta in (t,-t):
        alpha=math.atan2(y,x)-math.atan2(b*math.sin(beta),a+b*math.cos(beta))
        for q1 in equivalents(math.degrees(alpha),c['offset1'],c['sign1'],LIMITS[0]):
            for q2 in equivalents(math.degrees(beta),c['offset2'],c['sign2'],LIMITS[1]):
                err=math.dist(fk(c,q1,q2)[1],(x,y))
                if err<1e-5 and not any(math.dist((q1,q2),s[:2])<1e-6 for s in out):out.append((q1,q2,err))
    out.sort(key=lambda s:abs(s[0])+abs(s[1]))
    return ('XY factible (modelo)' if out else 'Sin solución dentro de límites articulares'),out

def wrist(c,q1,q2,axis):
    absolute=c['offset1']+c['sign1']*q1+c['offset2']+c['sign2']*q2
    return sorted(set(q for a in (axis,axis+180) for q in equivalents(a-absolute,c['offset3'],c['sign3'],LIMITS[2])))

def z_top(c,height):
    z=c['gap']-height
    return z,0<=height and 0<=z<=c['zmax']
