"""ROI convexa normalizada, recortes y filtros en coordenadas de imagen."""
import cv2
import numpy as np


def polygon(cfg, shape):
    if not cfg.get('roi_enabled'): return None
    h,w=shape[:2]
    try:
        pts=np.asarray(cfg.get('roi_points',[]),np.float32).reshape(-1,2)
        if len(pts)<3 or not np.isfinite(pts).all() or np.any(pts<0) or np.any(pts>1): return None
        pts=pts*np.array([w-1,h-1],np.float32)
        if not cv2.isContourConvex(pts) or cv2.contourArea(pts)<4: return None
        return pts
    except (ValueError, TypeError, cv2.error): return None


def validate(points):
    return polygon({'roi_enabled':True,'roi_points':points},(1000,1000)) is not None


def bounds(shape, pts=None, zoom=1.):
    h,w=shape[:2]
    if pts is None: x,y,bw,bh=0,0,w,h
    else: x,y,bw,bh=cv2.boundingRect(pts)
    zoom=max(1.,float(zoom)); nw=max(1,round(bw/zoom)); nh=max(1,round(bh/zoom))
    x0=x+(bw-nw)//2; y0=y+(bh-nh)//2
    return x0,y0,min(w,x0+nw),min(h,y0+nh)


def prepare(frame,cfg):
    pts=polygon(cfg,frame.shape)
    use=pts if cfg.get('roi_crop') else None
    x,y,x1,y1=bounds(frame.shape,use,cfg.get('process_zoom',1.))
    image=frame[y:y1,x:x1].copy()
    if use is not None:
        mask=np.zeros(image.shape[:2],np.uint8)
        cv2.fillConvexPoly(mask,np.rint(use-[x,y]).astype(np.int32),255)
        image[mask==0]=114
    return image,(x,y),pts


def accepts(center, box, pts, cfg):
    box=np.asarray(box,np.float32)
    if not np.isfinite(box).all() or not np.isfinite(center).all(): return False
    area=cv2.contourArea(box)
    if area<=0: return False
    if cfg.get('size_filter'):
        long=max(float(np.linalg.norm(box[(i+1)%4]-box[i])) for i in range(4))
        if not cfg['min_length']<=long<=cfg['max_length']: return False
    if pts is not None:
        if cfg.get('roi_center') and cv2.pointPolygonTest(pts,tuple(map(float,center)),False)<0: return False
        overlap=float(cv2.intersectConvexConvex(box,pts)[0])
        if overlap<=0 or overlap/area+1e-6<cfg.get('roi_overlap',80)/100: return False
    return True


def overlay(frame,cfg):
    pts=polygon(cfg,frame.shape)
    if pts is None or not cfg.get('roi_show',True): return frame
    out=frame.copy(); p=np.rint(pts).astype(np.int32)
    mask=np.zeros(frame.shape[:2],np.uint8); cv2.fillConvexPoly(mask,p,255)
    out[mask==0]=(out[mask==0].astype(np.float32)*.45).astype(np.uint8)
    cv2.polylines(out,[p],True,(60,235,100),2,cv2.LINE_AA)
    return out


def visual(frame,cfg):
    pts=polygon(cfg,frame.shape) if cfg.get('view_roi') else None
    x,y,x1,y1=bounds(frame.shape,pts,cfg.get('view_zoom',1.))
    return frame[y:y1,x:x1]
