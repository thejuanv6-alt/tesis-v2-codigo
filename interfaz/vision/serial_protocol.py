"""Protocolo de diagnóstico VIS1: coordenadas de imagen, nunca consignas."""
import math

def encode(seq, row, width, height):
    seq=int(seq); width=int(width); height=int(height)
    cid=int(row['clase_id']); x=float(row['x_px']); y=float(row['y_px']); c=float(row['confianza'])
    a=row['angulo_deg']
    if not (1<=seq<=2147483647 and 1<=width<=32767 and 1<=height<=32767 and cid in (0,1,2)):
        raise ValueError('Identificador, clase o resolución inválidos')
    if not (math.isfinite(x) and math.isfinite(y) and 0<=x<width and 0<=y<height and 0<=c<=1):
        raise ValueError('Centro o confianza fuera de rango')
    if a is not None and not (math.isfinite(a) and 0<=a<180): raise ValueError('Ángulo inválido')

    xp=min(round(x*10),width*10-1); yp=min(round(y*10),height*10-1)
    ap=-1 if a is None else round(a*10)%1800
    return f'VIS1,{seq},{cid},{xp},{yp},{ap},{round(c*1000)},{width},{height}\n'.encode('ascii')

def reply_matches(line, expected):
    return line.strip().split(',') == expected.strip().split(',')

def encode_cm(seq,row,xy,length,width):
    seq=int(seq); cid=int(row['clase_id']); x,y=map(float,xy); c=float(row['confianza'])
    if not (1<=seq<=2147483647 and cid in (0,1,2) and 0<length<=1000 and 0<width<=1000 and 0<=x<=length and 0<=y<=width and 0<=c<=1):raise ValueError('Coordenadas físicas fuera de rango')

    return f'CM1,{seq},{cid},{round(x*100)},{round(y*100)},-1,{round(c*1000)},{round(length*100)},{round(width*100)}\n'.encode('ascii')
