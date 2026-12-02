from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QDoubleSpinBox,QMessageBox
from PySide6.QtCore import Qt
from .gui import VideoLabel
from .homography import build,check,save,signature,compatible,verified
import cv2, numpy as np

class ClickView(VideoLabel):
    def __init__(self,callback): super().__init__(); self.callback=callback
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            p=self.point(event)
            if p is not None:self.callback(p)

class CalibrationDialog(QDialog):
    def __init__(self,owner,packet):
        super().__init__(owner); self.owner=owner; self.packet=packet; self.sig=signature(packet); self.points=[]; self.cal=None; self.pending=None
        self.setWindowTitle('Homografía — plano de la banda'); self.resize(930,690)
        l=QVBoxLayout(self); note=QLabel('Marca P1 origen, P2 extremo +X, P3 extremo +X/+Y, P4 extremo +Y. Usa cuatro marcas coplanares, completamente visibles y medidas. Después verifica dos puntos independientes con una regla.'); note.setWordWrap(True); l.addWidget(note)
        h=QHBoxLayout(); self.length=self.spin(h,'Largo cm',56); self.width=self.spin(h,'Ancho cm',12.5); self.tol=self.spin(h,'Tolerancia cm',.5,.01,10); l.addLayout(h)
        self.view=ClickView(self.clicked); l.addWidget(self.view,1)
        h=QHBoxLayout(); self.button(h,'Nuevo / limpiar',self.reset); self.button(h,'Calcular H',self.calculate); self.button(h,'Actualizar imagen',self.refresh_frame); l.addLayout(h)
        h=QHBoxLayout(); self.x=self.spin(h,'X real cm',0,0); self.y=self.spin(h,'Y real cm',0,0); self.button(h,'Comprobar punto',self.verify); l.addLayout(h)
        self.info=QLabel(); self.info.setWordWrap(True); l.addWidget(self.info)
        h=QHBoxLayout(); self.button(h,'Guardar calibración',self.store); self.button(h,'Cerrar',self.reject); l.addLayout(h)
        if compatible(owner.calibration,packet):
            import copy
            self.cal=copy.deepcopy(owner.calibration); self.points=self.cal['points'].copy(); self.length.setValue(self.cal['length']); self.width.setValue(self.cal['width']); self.tol.setValue(self.cal['tolerance'])
        if self.cal is not None and not owner.calibration_confirmed: self.cal['checks']=[]
        self.tol.valueChanged.connect(self.tolerance_changed)
        self.paint_frame(); self.status()
    def tolerance_changed(self,value):
        if self.cal is not None:self.cal['tolerance']=value
        self.status()
    def spin(self,h,label,value,minimum=.01,maximum=1000):
        h.addWidget(QLabel(label)); s=QDoubleSpinBox(); s.setRange(minimum,maximum); s.setDecimals(2); s.setValue(value); h.addWidget(s); return s
    def button(self,h,label,fn):
        b=QPushButton(label); b.clicked.connect(fn); h.addWidget(b)
    def fail(self,e): QMessageBox.warning(self,'Homografía',str(e))
    def reset(self): self.points=[]; self.cal=None; self.pending=None; self.paint_frame(); self.status()
    def refresh_frame(self):
        p=self.owner.engine.inspect()['packet']
        if p is None or signature(p)!=self.sig: return self.fail('Fuente, resolución o giro cambiaron; cierra y calibra de nuevo.')
        self.packet=p; self.pending=None; self.paint_frame(); self.status()
    def clicked(self,p):
        w,h=self.sig[1:3]; xy=[p[0]*(w-1),p[1]*(h-1)]
        if self.cal is not None:self.pending=xy
        elif len(self.points)<4:self.points.append(xy)
        self.paint_frame(); self.status()
    def paint_frame(self):
        im=self.packet['transformed'].copy(); pts=np.rint(self.points).astype(np.int32)
        if len(pts)>1:cv2.polylines(im,[pts],len(pts)==4,(50,220,100),2)
        for i,(x,y) in enumerate(pts):
            cv2.circle(im,(x,y),5,(50,220,100),-1); cv2.putText(im,f'P{i+1}',(x+6,y-6),cv2.FONT_HERSHEY_SIMPLEX,.55,(50,220,100),2)
        if self.pending is not None:cv2.drawMarker(im,tuple(map(round,self.pending)),(0,220,255),cv2.MARKER_CROSS,18,2)
        self.view.show_frame(im)
    def calculate(self):
        try:self.cal=build(self.points,self.length.value(),self.width.value(),self.sig); self.cal['tolerance']=self.tol.value(); self.pending=None; self.status()
        except ValueError as e:self.fail(e)
    def dimensions_ok(self):return self.cal and self.cal['length']==self.length.value() and self.cal['width']==self.width.value()
    def verify(self):
        try:
            if not self.dimensions_ok() or self.pending is None:raise ValueError('Calcula H y haz clic en una marca de verificación.')
            self.cal['tolerance']=self.tol.value(); self.cal['checks'].append(check(self.cal,self.pending,(self.x.value(),self.y.value()))); self.pending=None; self.paint_frame(); self.status()
        except ValueError as e:self.fail(e)
    def status(self):
        if self.cal is None:self.info.setText(f'Puntos: {len(self.points)}/4. Calcula H al terminar.'); return
        text=' | '.join(f"Prueba {i+1}: estimado ({c['measured'][0]:.2f}, {c['measured'][1]:.2f}) cm; error {c['error']:.2f} cm" for i,c in enumerate(self.cal['checks']))
        self.info.setText(('Verificación local aprobada' if verified(self.cal) else 'Pendiente de verificación local')+' — '+text+ (' | Punto seleccionado' if self.pending else ''))
    def store(self):
        try:
            if not self.dimensions_ok():raise ValueError('Calcula H con las dimensiones actuales.')
            self.cal['tolerance']=self.tol.value(); save(self.cal); self.owner.calibration=self.cal; self.owner.calibration_confirmed=verified(self.cal); self.accept()
        except (ValueError,OSError) as e:self.fail(e)
