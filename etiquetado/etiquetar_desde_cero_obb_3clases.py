from pathlib import Path
import csv, shutil, math
import cv2
import numpy as np

ORIGEN = Path(r"D:\tesis_baterias\desde zero")
SALIDA = Path(r"D:\tesis_baterias\dataset_desde_cero_obb")
IMAGES_OUT = SALIDA / "images" / "etiquetadas"
LABELS_OUT = SALIDA / "labels" / "etiquetadas"
REGISTRO = SALIDA / "registro.csv"

CARPETAS = {
    "baterías de litio": (0, "baterias_litio"),
    "cilindricas": (1, "cilindricas"),
    "cuadrada": (2, "cuadrada"),
}
NOMBRES = {0:"baterias_litio", 1:"cilindricas", 2:"cuadrada"}
EXTS = {".jpg",".jpeg",".png",".bmp",".webp"}

VIEW_W, VIEW_H = 960, 650
PANEL_W = 370
CANVAS_W, CANVAS_H = VIEW_W + PANEL_W, VIEW_H
WINDOW = "Etiquetado OBB desde cero - YOLO11"
MIN_SIZE = 5.0

imagen_original = None
escala = 1.0
offset_x = offset_y = 0
cajas = []
edit_box = None
selected_idx = None
drawing = False
draw_start = draw_current = None
drag_mode = None
last_mouse_img = None
current_default_class = 0

def preparar_salida():
    IMAGES_OUT.mkdir(parents=True, exist_ok=True)
    LABELS_OUT.mkdir(parents=True, exist_ok=True)
    if not REGISTRO.exists():
        with REGISTRO.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerow(["origen","archivo_salida","carpeta_origen","clase_carpeta","objetos"])

def listar_imagenes():
    items=[]
    for carpeta,(cid,cname) in CARPETAS.items():
        ruta=ORIGEN/carpeta
        if not ruta.exists():
            print("ADVERTENCIA: no existe:", ruta); continue
        for p in ruta.rglob("*"):
            if p.is_file() and p.suffix.lower() in EXTS:
                items.append({"path":p,"folder":carpeta,"class_id":cid,"class_name":cname})
    return sorted(items,key=lambda x:(x["class_id"],str(x["path"]).lower()))

def nombre_salida(item):
    return f"{item['class_name']}__{item['path'].stem}{item['path'].suffix.lower()}"

def ruta_img_salida(item): return IMAGES_OUT/nombre_salida(item)
def ruta_label_salida(item): return LABELS_OUT/(Path(nombre_salida(item)).stem+".txt")
def ya_guardada(item): return ruta_img_salida(item).exists() and ruta_label_salida(item).exists()

def copiar_box(b):
    return {"cx":float(b["cx"]),"cy":float(b["cy"]),"w":float(b["w"]),"h":float(b["h"]),"angle":float(b["angle"]),"cls":int(b["cls"])}

def clamp_box(b):
    h,w=imagen_original.shape[:2]
    b["cx"]=float(np.clip(b["cx"],0,w-1)); b["cy"]=float(np.clip(b["cy"],0,h-1))
    b["w"]=float(np.clip(b["w"],MIN_SIZE,max(MIN_SIZE,w))); b["h"]=float(np.clip(b["h"],MIN_SIZE,max(MIN_SIZE,h)))
    while b["angle"]>=180: b["angle"]-=360
    while b["angle"]<-180: b["angle"]+=360

def rect_points(b):
    return cv2.boxPoints(((float(b["cx"]),float(b["cy"])),(float(b["w"]),float(b["h"])),float(b["angle"]))).astype(np.float32)

def img_to_view(x,y):
    return int(round(x*escala+offset_x)), int(round(y*escala+offset_y))

def view_to_img(x,y):
    return (x-offset_x)/escala,(y-offset_y)/escala

def points_view(b):
    return np.array([img_to_view(x,y) for x,y in rect_points(b)],dtype=np.int32)

def point_in_box(ix,iy,b):
    return cv2.pointPolygonTest(rect_points(b),(float(ix),float(iy)),False)>=0

def center_view(b): return img_to_view(b["cx"],b["cy"])

def near_center(vx,vy,b,threshold=16):
    cx,cy=center_view(b); return math.hypot(vx-cx,vy-cy)<=threshold

def nearest_corner(vx,vy,b,threshold=16):
    pts=points_view(b); ds=[math.hypot(vx-x,vy-y) for x,y in pts]
    i=int(np.argmin(ds)); return i if ds[i]<=threshold else None

def box_from_two_points(x1,y1,x2,y2,cls_id):
    xa,xb=sorted((x1,x2)); ya,yb=sorted((y1,y2))
    if xb-xa<MIN_SIZE or yb-ya<MIN_SIZE: return None
    return {"cx":(xa+xb)/2,"cy":(ya+yb)/2,"w":xb-xa,"h":yb-ya,"angle":0.0,"cls":int(cls_id)}

def resize_from_mouse(b,ix,iy,corner_index):
    """
    Redimensiona desde UNA esquina manteniendo fija la esquina opuesta.
    A diferencia de la version anterior, el centro se desplaza y el lado
    contrario NO se estira.
    """
    a=math.radians(b["angle"])
    ux=np.array([math.cos(a),math.sin(a)],dtype=float)
    uy=np.array([-math.sin(a),math.cos(a)],dtype=float)

    pts=rect_points(b)
    dragged=pts[corner_index].astype(float)
    opposite=pts[(corner_index+2)%4].astype(float)


    rel=dragged-np.array([b["cx"],b["cy"]],dtype=float)
    sx=1.0 if float(np.dot(rel,ux))>=0 else -1.0
    sy=1.0 if float(np.dot(rel,uy))>=0 else -1.0

    mouse=np.array([ix,iy],dtype=float)
    d=mouse-opposite


    new_w=max(MIN_SIZE, sx*float(np.dot(d,ux)))
    new_h=max(MIN_SIZE, sy*float(np.dot(d,uy)))


    new_center=opposite + 0.5*(sx*new_w*ux + sy*new_h*uy)

    b["cx"]=float(new_center[0])
    b["cy"]=float(new_center[1])
    b["w"]=float(new_w)
    b["h"]=float(new_h)
    clamp_box(b)

def preparar_view(img):
    global escala,offset_x,offset_y
    h,w=img.shape[:2]
    escala=min(VIEW_W/w,VIEW_H/h,1.0)
    nw,nh=max(1,int(round(w*escala))),max(1,int(round(h*escala)))
    shown=cv2.resize(img,(nw,nh),interpolation=cv2.INTER_AREA) if (nw,nh)!=(w,h) else img.copy()
    view=np.full((VIEW_H,VIEW_W,3),24,dtype=np.uint8)
    offset_x=(VIEW_W-nw)//2; offset_y=(VIEW_H-nh)//2
    view[offset_y:offset_y+nh,offset_x:offset_x+nw]=shown
    return view

def color_clase(c):
    return [(255,190,40),(50,230,50),(220,80,220)][c]

def dibujar_box(view,b,editing=False):
    pts=points_view(b); color=(0,255,255) if editing else color_clase(b["cls"])
    cv2.polylines(view,[pts],True,color,2,cv2.LINE_AA)
    cx,cy=center_view(b); cv2.circle(view,(cx,cy),6,(0,0,255),-1,cv2.LINE_AA)
    for x,y in pts:
        cv2.circle(view,(int(x),int(y)),6,(255,255,255),-1,cv2.LINE_AA)
        cv2.circle(view,(int(x),int(y)),6,color,2,cv2.LINE_AA)
    cv2.putText(view,NOMBRES[b["cls"]],(int(pts[0][0]),max(20,int(pts[0][1])-8)),
                cv2.FONT_HERSHEY_SIMPLEX,0.55,color,2,cv2.LINE_AA)

def dibujar_draft(view):
    if drawing and draw_start and draw_current:
        b=box_from_two_points(*draw_start,*draw_current,current_default_class)
        if b is not None:
            cv2.polylines(view,[points_view(b)],True,(0,255,255),3,cv2.LINE_AA)

def put_line(canvas,text,y,scale=.50,bold=False):
    cv2.putText(canvas,text,(VIEW_W+16,y),cv2.FONT_HERSHEY_SIMPLEX,scale,(240,240,240),2 if bold else 1,cv2.LINE_AA)

def render(item,idx,total):
    view=preparar_view(imagen_original)
    for b in cajas: dibujar_box(view,b,False)
    dibujar_draft(view)
    if edit_box is not None: dibujar_box(view,edit_box,True)
    canvas=np.full((CANVAS_H,CANVAS_W,3),18,dtype=np.uint8); canvas[:,:VIEW_W]=view
    cv2.line(canvas,(VIEW_W,0),(VIEW_W,CANVAS_H),(90,90,90),1)
    counts={0:0,1:0,2:0}
    for b in cajas: counts[b["cls"]]+=1
    estado=f"EDITANDO: {NOMBRES[edit_box['cls']]}" if edit_box is not None else ("CREANDO CAJA..." if drawing else "LISTO")
    lines=[
        (f"{idx+1} / {total}",30,.68,True),
        (item["path"].name[:38],58,.45,False),
        (f"Carpeta: {item['folder']}",84,.45,False),
        (f"Clase base: {item['class_name']}",108,.45,False),
        (f"Estado: {estado}",140,.52,True),
        ("OBJETOS ACEPTADOS",178,.52,True),
        (f"Litio: {counts[0]}",204,.50,False),
        (f"Cilindricas: {counts[1]}",228,.50,False),
        (f"Cuadrada: {counts[2]}",252,.50,False),
        ("MOUSE",292,.52,True),
        ("Arrastra vacio: crear caja",316,.50,False),
        ("La caja se ve mientras arrastras",340,.45,False),
        ("Click caja: seleccionar",364,.50,False),
        ("Centro rojo: mover",388,.50,False),
        ("Esquinas: ajustar; opuesta fija",412,.47,False),
        ("TECLADO",452,.52,True),
        ("J/L girar -1/+1 | U/O -5/+5",476,.46,False),
        ("Rueda: girar +/-2",500,.50,False),
        ("1/2/3: cambiar clase",524,.50,False),
        ("A aceptar | R cancelar | X borrar",548,.46,False),
        ("S guardar | K saltar | Q salir",580,.48,True),
        ("La seleccion amarilla NO se pierde",616,.44,True),
    ]
    for t,y,s,b in lines: put_line(canvas,t,y,s,b)
    return canvas

def mouse_callback(event,x,y,flags,param):
    global drawing,draw_start,draw_current,edit_box,selected_idx,drag_mode,last_mouse_img
    if imagen_original is None or x>=VIEW_W: return
    ix,iy=view_to_img(x,y); h,w=imagen_original.shape[:2]
    ix=float(np.clip(ix,0,w-1)); iy=float(np.clip(iy,0,h-1))

    if event==cv2.EVENT_LBUTTONDOWN:
        last_mouse_img=(ix,iy)
        if edit_box is not None:
            corner=nearest_corner(x,y,edit_box)
            if corner is not None: drag_mode=f"resize{corner}"; return
            if near_center(x,y,edit_box) or point_in_box(ix,iy,edit_box):
                drag_mode="move"; return
            return

        hit=None
        for i in range(len(cajas)-1,-1,-1):
            if point_in_box(ix,iy,cajas[i]): hit=i; break
        if hit is not None:
            selected_idx=hit; edit_box=copiar_box(cajas[hit]); drag_mode=None; return

        drawing=True; draw_start=(ix,iy); draw_current=(ix,iy); drag_mode="draw"; selected_idx=None

    elif event==cv2.EVENT_MOUSEMOVE:
        if drawing and (flags & cv2.EVENT_FLAG_LBUTTON):
            draw_current=(ix,iy); return
        if edit_box is not None and (flags & cv2.EVENT_FLAG_LBUTTON):
            if last_mouse_img is None: last_mouse_img=(ix,iy)
            if drag_mode=="move":
                edit_box["cx"]+=ix-last_mouse_img[0]; edit_box["cy"]+=iy-last_mouse_img[1]
                clamp_box(edit_box); last_mouse_img=(ix,iy); return
            if drag_mode and drag_mode.startswith("resize"):
                corner=int(drag_mode[-1])
                resize_from_mouse(edit_box,ix,iy,corner)
                last_mouse_img=(ix,iy)
                return

    elif event==cv2.EVENT_LBUTTONUP:
        if drawing and draw_start is not None:
            draw_current=(ix,iy)
            nueva=box_from_two_points(*draw_start,*draw_current,current_default_class)
            if nueva is not None:
                edit_box=nueva
                selected_idx=None
        drawing=False; draw_start=None; draw_current=None; drag_mode=None; last_mouse_img=None

    elif event==cv2.EVENT_MOUSEWHEEL and edit_box is not None:
        edit_box["angle"] += 2.0 if flags>0 else -2.0
        clamp_box(edit_box)

def guardar(item):
    if edit_box is not None:
        print("NO SE GUARDO: pulsa A para aceptar la caja amarilla, o R para cancelarla."); return False
    if not cajas:
        print("NO SE GUARDO: no hay OBB aceptadas."); return False
    h,w=imagen_original.shape[:2]
    lines=[]
    for b in cajas:
        pts=rect_points(b)
        pts[:,0]=np.clip(pts[:,0],0,w-1); pts[:,1]=np.clip(pts[:,1],0,h-1)
        vals=[]
        for px,py in pts: vals += [float(px)/w,float(py)/h]
        lines.append(str(int(b["cls"]))+" "+" ".join(f"{v:.6f}" for v in vals))
    out_img=ruta_img_salida(item); out_lab=ruta_label_salida(item)
    tmp=out_lab.with_suffix(".tmp"); tmp.write_text("\n".join(lines)+"\n",encoding="utf-8"); tmp.replace(out_lab)
    shutil.copy2(item["path"],out_img)
    with REGISTRO.open("a",newline="",encoding="utf-8-sig") as f:
        csv.writer(f).writerow([str(item["path"]),out_img.name,item["folder"],item["class_name"],len(cajas)])
    print(f"GUARDADO: {out_img.name} | objetos={len(cajas)}")
    return True

def tecla(key):
    global edit_box,selected_idx,current_default_class
    if key in (ord("q"),ord("Q")): return "quit"

    if edit_box is not None:
        if key==ord("1"): edit_box["cls"]=0
        elif key==ord("2"): edit_box["cls"]=1
        elif key==ord("3"): edit_box["cls"]=2
        elif key in (ord("j"),ord("J")): edit_box["angle"]-=1
        elif key in (ord("l"),ord("L")): edit_box["angle"]+=1
        elif key in (ord("u"),ord("U")): edit_box["angle"]-=5
        elif key in (ord("o"),ord("O")): edit_box["angle"]+=5
        elif key in (ord("+"),ord("=")): edit_box["w"]*=1.03; edit_box["h"]*=1.03
        elif key in (ord("-"),ord("_")): edit_box["w"]*=.97; edit_box["h"]*=.97
        elif key in (ord("f"),ord("F")): edit_box["w"]*=.97
        elif key in (ord("g"),ord("G")): edit_box["w"]*=1.03
        elif key in (ord("c"),ord("C")): edit_box["h"]*=.97
        elif key in (ord("v"),ord("V")): edit_box["h"]*=1.03
        elif key in (ord("a"),ord("A")):
            clamp_box(edit_box)
            if selected_idx is None: cajas.append(copiar_box(edit_box))
            else: cajas[selected_idx]=copiar_box(edit_box)
            edit_box=None; selected_idx=None
            return "continue"
        elif key in (ord("r"),ord("R")):
            edit_box=None; selected_idx=None; return "continue"
        elif key in (ord("x"),ord("X")):
            if selected_idx is not None and 0<=selected_idx<len(cajas): cajas.pop(selected_idx)
            edit_box=None; selected_idx=None; return "continue"
        clamp_box(edit_box); return "continue"

    if key==ord("1"): current_default_class=0
    elif key==ord("2"): current_default_class=1
    elif key==ord("3"): current_default_class=2
    elif key in (ord("z"),ord("Z")):
        if cajas: cajas.pop()
    elif key in (ord("s"),ord("S")): return "save"
    elif key in (ord("k"),ord("K")): return "skip"
    return "continue"

def main():
    global imagen_original,cajas,edit_box,selected_idx,current_default_class
    global drawing,draw_start,draw_current,drag_mode,last_mouse_img

    preparar_salida()
    items=listar_imagenes()
    if not items: raise SystemExit("No se encontraron imagenes.")
    pendientes=[x for x in items if not ya_guardada(x)]

    print("="*72)
    print("ETIQUETADOR OBB DESDE CERO - V2")
    print("V3: la caja se ve al arrastrar y la esquina opuesta queda fija al redimensionar.")
    print("="*72)
    print("Total:",len(items),"| Guardadas:",len(items)-len(pendientes),"| Pendientes:",len(pendientes))

    if not pendientes: return

    cv2.namedWindow(WINDOW,cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW,CANVAS_W,CANVAS_H)
    cv2.setMouseCallback(WINDOW,mouse_callback)

    i=0
    while i<len(pendientes):
        item=pendientes[i]
        img=cv2.imread(str(item["path"]))
        if img is None:
            print("ERROR:",item["path"]); i+=1; continue
        imagen_original=img
        cajas=[]; edit_box=None; selected_idx=None
        drawing=False; draw_start=draw_current=None; drag_mode=None; last_mouse_img=None
        current_default_class=item["class_id"]

        while True:
            cv2.imshow(WINDOW,render(item,i,len(pendientes)))
            key=cv2.waitKeyEx(15)
            if key==-1: continue
            action=tecla(key & 0xFF)
            if action=="quit":
                cv2.destroyAllWindows(); return
            if action=="skip":
                print("SALTADA:",item["path"].name); i+=1; break
            if action=="save" and guardar(item):
                i+=1; break

    cv2.destroyAllWindows()
    print("ETIQUETADO TERMINADO:",SALIDA)

if __name__=="__main__":
    main()
