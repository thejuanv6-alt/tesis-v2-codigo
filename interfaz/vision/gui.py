"""Ventana Qt. No ejecuta inferencias ni lecturas de cámara en el hilo gráfico."""
from pathlib import Path
import threading
import time
import cv2
import numpy as np
from .roi import validate, visual
from .geometry import transform
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (QMainWindow, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFormLayout,
 QGroupBox, QComboBox, QPushButton, QFileDialog, QCheckBox, QDoubleSpinBox, QSpinBox, QTableWidget,
 QTableWidgetItem, QHeaderView, QSplitter, QScrollArea, QMessageBox, QFrame, QSizePolicy)
from .settings import ROOT, MODELS, NAMES, DEFAULT, load, save, models
from .engine import Engine, scan_cameras
from .storage import snapshot
from .homography import load as load_calibration, compatible, locate

STYLE='''
QWidget { background:#101923; color:#e5edf5; font-family:Segoe UI; font-size:13px; }
QMainWindow,QScrollArea { background:#0b121b; }
QGroupBox { background:#152230; border:1px solid #2d4052; border-radius:7px; margin-top:13px; padding:12px 8px 8px 8px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; left:10px; padding:0 5px; color:#79ddeb; }
QPushButton { background:#22374a; border:1px solid #39566e; border-radius:5px; padding:7px 9px; font-weight:600; }
QPushButton:hover { background:#30536a; border-color:#49cddd; }
QPushButton:disabled { color:#617486; background:#19242e; border-color:#253340; }
QPushButton#primary { background:#087b8c; border-color:#19bfd0; color:white; }
QPushButton#danger { background:#57313b; border-color:#8d4353; }
QComboBox,QSpinBox,QDoubleSpinBox { background:#0d1722; border:1px solid #405467; padding:5px; border-radius:4px; }
QTableWidget { background:#101923; alternate-background-color:#192633; gridline-color:#2d4052; }
QHeaderView::section { background:#243748; color:#b8d9e6; padding:5px; border:0; }
QSplitter::handle { background:#243748; width:5px; }
QLabel#video { background:#080d13; border:1px solid #32485c; border-radius:6px; color:#88a4b8; }
QLabel#headline { font-size:23px; font-weight:700; color:#f0f6fc; }
QLabel#subtitle { color:#8eacbf; font-size:12px; }
QLabel#metric { font-size:23px; font-weight:700; color:#75e3ee; }
QStatusBar { background:#172431; color:#c6dbe6; }
QScrollArea { border:0; }
'''

class VideoLabel(QLabel):
    roi_done=Signal(object)
    roi_cancel=Signal()
    def __init__(self):
        super().__init__('Sin señal — selecciona una fuente'); self.setObjectName('video'); self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(300,230); self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored); self.image=None
        self.edit=None; self.points=[]; self.anchor=None; self.base=None
        self.setMouseTracking(True)
    def show_frame(self,frame):
        if self.edit: return
        self.render(frame)
    def render(self,frame):
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB); h,w=rgb.shape[:2]
        self.image=QImage(rgb.data,w,h,rgb.strides[0],QImage.Format.Format_RGB888).copy(); self.refresh()
    def refresh(self):
        if self.image is not None:
            self.setPixmap(QPixmap.fromImage(self.image).scaled(self.contentsRect().size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def resizeEvent(self,event):
        super().resizeEvent(event); self.refresh()
    def blank(self):
        self.cancel(False); self.image=None; self.clear(); self.setText('Sin señal — selecciona una fuente')
    def begin(self,frame,kind):
        self.edit=kind; self.base=frame.copy(); self.points=[]; self.anchor=None
        self.setCursor(Qt.CursorShape.CrossCursor); self.render(self.base)
    def cancel(self,notify=True):
        active=self.edit is not None; self.edit=None; self.base=None; self.points=[]; self.anchor=None; self.unsetCursor()
        if active and notify: self.roi_cancel.emit()
    def point(self,event,clamp=False):
        pix=self.pixmap(); r=self.contentsRect(); pw,ph=pix.width(),pix.height()
        if not pw or not ph:return None
        left=r.x()+(r.width()-pw)//2; top=r.y()+(r.height()-ph)//2
        x=(event.position().x()-left)/max(1,pw-1); y=(event.position().y()-top)/max(1,ph-1)
        if not clamp and not (0<=x<=1 and 0<=y<=1):return None
        return [min(1,max(0,x)),min(1,max(0,y))]
    def rectangle(self,p):
        x,y=self.anchor; a,b=p
        return [[min(x,a),min(y,b)],[max(x,a),min(y,b)],[max(x,a),max(y,b)],[min(x,a),max(y,b)]]
    def draw_edit(self,points,closed=False):
        img=self.base.copy(); h,w=img.shape[:2]
        if points:
            pts=np.rint(np.asarray(points)*[w-1,h-1]).astype(np.int32)
            if len(pts)>1:cv2.polylines(img,[pts],closed,(60,235,100),2,cv2.LINE_AA)
            for x,y in pts:cv2.circle(img,(int(x),int(y)),4,(60,235,100),-1)
        self.render(img)
    def finish(self,points):
        self.cancel(False); self.roi_done.emit(points)
    def mousePressEvent(self,event):
        if not self.edit:return super().mousePressEvent(event)
        if event.button()==Qt.MouseButton.RightButton:
            if self.edit=='polygon':self.finish(self.points.copy())
            else:self.cancel()
            return
        if event.button()!=Qt.MouseButton.LeftButton:return
        p=self.point(event)
        if p is None:return
        if self.edit=='rect':self.anchor=p
        else:self.points.append(p); self.draw_edit(self.points)
    def mouseMoveEvent(self,event):
        if self.edit=='rect' and self.anchor is not None:self.draw_edit(self.rectangle(self.point(event,True)),True)
        elif self.edit=='polygon' and self.points:
            p=self.point(event,True); self.draw_edit(self.points+[p])
        else:super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if self.edit=='rect' and self.anchor is not None and event.button()==Qt.MouseButton.LeftButton:self.finish(self.rectangle(self.point(event,True)))
        else:super().mouseReleaseEvent(event)

class Window(QMainWindow):
    cameras_found=Signal(object)
    saved=Signal(str)
    def __init__(self):
        super().__init__(); self.engine=Engine(); self.cfg=load(); self.packet=None; self.calibration=load_calibration(); self.calibration_confirmed=False; self.error_id=0; self.closing=False; self.scan_busy=False; self.save_busy=False
        self.setWindowTitle('Sistema de Visión Artificial para la Separación de Baterías'); self.resize(1280,720); self.setMinimumSize(950,600)
        self.setStyleSheet(STYLE); self.controls={}; self.buttons={}
        root=QWidget(); self.setCentralWidget(root); main=QVBoxLayout(root); main.setContentsMargins(14,12,14,8); main.setSpacing(10)
        header=QHBoxLayout(); titles=QVBoxLayout(); title=QLabel('Sistema de Visión Artificial para la Separación de Baterías'); title.setObjectName('headline')
        sub=QLabel('INSPECCIÓN ÓPTICA  /  YOLO11s-OBB  /  GTX 1050 / v1.6 · ROI + USB + SCARA'); sub.setObjectName('subtitle'); titles.addWidget(title); titles.addWidget(sub); header.addLayout(titles,1)
        self.badge=QLabel('● LISTO'); header.addWidget(self.badge); header.addWidget(self.btn('Pantalla completa',self.fullscreen)); main.addLayout(header)
        split=QSplitter(Qt.Orientation.Horizontal); main.addWidget(split,1)
        left=QWidget(); l=QVBoxLayout(left); l.setContentsMargins(0,0,5,0)
        g,f=self.group('01  /  MODELO'); self.model=QComboBox(); self.model.setMinimumContentsLength(12); f.addRow(self.model)
        f.addRow(self.pair(self.btn('Buscar .pt',self.browse_model),self.btn('Actualizar',self.refresh_models)))
        self.buttons['load']=self.btn('Cargar modelo',self.load_model,True); f.addRow(self.buttons['load']); self.model_info=QLabel('Sin modelo cargado'); self.model_info.setWordWrap(True); f.addRow(self.model_info); l.addWidget(g)
        g,f=self.group('02  /  FUENTE'); self.source=self.combo(['Cámara','Video','Imagen']); f.addRow('Tipo',self.source)
        self.camera=QComboBox(); self.camera.setEditable(True); self.camera.addItems(['0','1','2']); f.addRow('Índice cámara',self.camera); self.buttons['scan']=self.btn('Detectar cámaras',self.scan); f.addRow(self.buttons['scan'])
        self.file=QLabel('Sin archivo'); self.file.setWordWrap(True); f.addRow(self.file); self.buttons['file']=self.btn('Seleccionar archivo',self.browse_file); f.addRow(self.buttons['file'])
        self.buttons['source']=self.btn('Iniciar cámara / fuente',self.open_source); f.addRow(self.buttons['source']); self.source_info=QLabel('Sin fuente'); f.addRow(self.source_info)
        self.controls['mirror']=QCheckBox('Efecto espejo horizontal'); f.addRow(self.controls['mirror']); self.controls['rotation']=self.combo(['0','90','180','270']); f.addRow('Giro horario (°)',self.controls['rotation']); l.addWidget(g)
        g,f=self.group('03  /  INFERENCIA');
        for key,label in [('conf','Confianza'),('iou','IoU')]:
            w=QDoubleSpinBox(); w.setRange(.01,1); w.setDecimals(2); w.setSingleStep(.05); self.controls[key]=w; f.addRow(label,w)
        w=QSpinBox(); w.setRange(32,1920); w.setSingleStep(32); self.controls['imgsz']=w; f.addRow('imgsz (px)',w)
        self.controls['device']=self.combo(['CUDA:0','CPU']); f.addRow('Dispositivo',self.controls['device'])
        w=QSpinBox(); w.setRange(1,8); self.controls['thickness']=w; f.addRow('Grosor OBB',w)
        for key,label in [('labels','Nombre de clase'),('confidence','Confianza (%)'),('center','Centro y coordenadas'),('angle','Eje y ángulo')]:
            self.controls[key]=QCheckBox(label); f.addRow(self.controls[key])
        l.addWidget(g); g,f=self.group('04  /  FILTRO DE CLASES'); self.classes={}
        for k,n in NAMES.items():
            w=QCheckBox(n); w.setStyleSheet('color:'+['#50d7ff','#72e478','#ff9c66'][k]); self.classes[k]=w; f.addRow(w)
        l.addWidget(g)
        g,f=self.group('08  /  ZONA Y ZOOM')
        for key,label in [('roi_enabled','Activar ROI'),('roi_crop','Procesar solo ROI'),('roi_show','Mostrar zona y máscara'),('roi_center','Exigir centro dentro'),('size_filter','Filtrar tamaño de OBB'),('view_roi','Ajustar vista a ROI')]:
            self.controls[key]=QCheckBox(label); f.addRow(self.controls[key])
        for key,label,low,high in [('roi_overlap','Área dentro ROI (%)',0,100),('min_length','Lado largo mínimo (px)',1,4096),('max_length','Lado largo máximo (px)',1,4096)]:
            w=QSpinBox(); w.setRange(low,high); self.controls[key]=w; f.addRow(label,w)
        for key,label in [('view_zoom','Zoom visual'),('process_zoom','Zoom de inferencia')]:
            w=QDoubleSpinBox(); w.setRange(1,3); w.setDecimals(1); w.setSingleStep(.1); w.setSuffix('×'); self.controls[key]=w; f.addRow(label,w)
        l.addWidget(g); l.addWidget(self.btn('Restablecer parámetros',self.reset)); l.addStretch()
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(left); scroll.setMinimumWidth(260); split.addWidget(scroll)
        center=QWidget(); c=QVBoxLayout(center); c.setContentsMargins(5,0,5,0)
        head=QHBoxLayout(); head.addWidget(QLabel('MONITOR DE INSPECCIÓN'),1); self.resolution=QLabel('— px'); head.addWidget(self.resolution); c.addLayout(head)
        self.video=VideoLabel(); c.addWidget(self.video,1)
        self.video.roi_done.connect(self.roi_finish); self.video.roi_cancel.connect(self.roi_cancel)
        tools=QHBoxLayout(); tools.addWidget(self.btn('ROI rectangular',lambda:self.roi_begin('rect'))); tools.addWidget(self.btn('ROI poligonal',lambda:self.roi_begin('polygon'))); tools.addWidget(self.btn('Limpiar ROI',self.roi_clear)); tools.addWidget(self.btn('Vista 1×',self.zoom_reset)); c.addLayout(tools)
        self.roi_info=QLabel('ROI: sin definir'); self.roi_info.setWordWrap(True); self.roi_info.setObjectName('subtitle'); c.addWidget(self.roi_info)
        line=QHBoxLayout(); self.buttons['detect']=self.btn('Iniciar detección',lambda:self.mode('detect'),True); self.buttons['pause']=self.btn('Pausar',lambda:self.mode('pause')); self.buttons['stop']=self.btn('Detener',self.stop,danger=True)
        for k in ['detect','pause','stop']: line.addWidget(self.buttons[k]);
        c.addLayout(line); line=QHBoxLayout(); self.buttons['capture']=self.btn('Capturar imagen',lambda:self.store(False)); self.buttons['record']=self.btn('Grabar video',self.record); self.buttons['save']=self.btn('Guardar resultados',lambda:self.store(True))
        for k in ['capture','record','save']: line.addWidget(self.buttons[k]);
        c.addLayout(line); note=QLabel('Coordenadas de imagen: X → derecha, Y ↓ abajo. Sin calibración física.'); note.setObjectName('subtitle'); note.setWordWrap(True); c.addWidget(note); split.addWidget(center)
        right=QWidget(); r=QVBoxLayout(right); r.setContentsMargins(5,0,0,0); g,f=self.group('05  /  RENDIMIENTO'); self.metrics={}
        for k,label in [('fps','FPS procesados'),('ms','Inferencia (ms)'),('total','Objetos en fotograma')]:
            val=QLabel('—'); val.setObjectName('metric'); self.metrics[k]=val; f.addRow(label,val)
        for k,label in [('device','Dispositivo actual'),('gpu','GPU'),('vram','VRAM global')]:
            val=QLabel('—'); val.setWordWrap(True); self.metrics[k]=val; f.addRow(label,val)
        r.addWidget(g); g,f=self.group('06  /  CLASES · FOTOGRAMA ACTUAL'); self.counts={}
        for k,n in NAMES.items():
            val=QLabel('—'); val.setStyleSheet('font-weight:700;color:'+['#50d7ff','#72e478','#ff9c66'][k]); self.counts[k]=val; f.addRow(n,val)
        r.addWidget(g); g=QGroupBox('07  /  DETECCIONES INDIVIDUALES'); gl=QVBoxLayout(g); self.table=QTableWidget(0,8); self.table.setHorizontalHeaderLabels(['#','Clase','Conf.','X px','Y px','Áng.°','X cm est.','Y cm est.']); self.table.setAlternatingRowColors(True); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.table.verticalHeader().hide(); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents); gl.addWidget(self.table); r.addWidget(g,1)
        r.addWidget(self.btn('Calibrar homografía',self.calibrate,True)); r.addWidget(self.btn('Puente Arduino USB',self.serial_bridge,True)); r.addWidget(self.btn('Prueba ESP32 Wi-Fi',self.wifi_bridge,True)); r.addWidget(self.btn('Simulador SCARA',self.scara_simulator,True)); r.addWidget(self.btn('Abrir carpeta de resultados',self.open_results)); r.addWidget(self.btn('Salir',self.close)); right.setMinimumWidth(280); split.addWidget(right); split.setSizes([300,850,365]); split.setStretchFactor(1,1)
        self.statusBar().showMessage('Listo'); self.cameras_found.connect(self.scanned); self.saved.connect(self.saved_result)
        initial=self.cfg.copy(); self.applying=True; self.refresh_models(); self.cfg=initial.copy(); self.apply(initial); self.applying=False; self.signature=self.source_signature(); self.edit_mode=None
        self.source.currentIndexChanged.connect(self.source_changed); self.camera.currentTextChanged.connect(self.changed); self.model.currentIndexChanged.connect(self.changed)
        for w in self.controls.values():
            (w.toggled if isinstance(w,QCheckBox) else w.currentIndexChanged if isinstance(w,QComboBox) else w.valueChanged).connect(self.changed)
        for w in self.classes.values(): w.toggled.connect(self.changed)
        self.changed(); self.source_changed(); self.timer=QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.shortcut=QShortcut(QKeySequence('F11'),self); self.shortcut.activated.connect(self.fullscreen)
        self.escape=QShortcut(QKeySequence('Esc'),self); self.escape.activated.connect(self.escape_action)

    def calibrate(self):
        from .calibration_dialog import CalibrationDialog
        p=self.engine.inspect()['packet']
        if p is None: return self.safe(lambda:self.require(False,'Abre primero la cámara.'))
        CalibrationDialog(self,p).exec()
        self.packet=None
    def scara_simulator(self):
        from .scara_dialog import ScaraDialog
        ScaraDialog(self).exec()
    def wifi_bridge(self):
        from .serial_dialog import SerialDialog
        SerialDialog(self, wifi=True).exec()

    def serial_bridge(self):
        from .serial_dialog import SerialDialog
        SerialDialog(self).exec()
    def btn(self,text,action,primary=False,danger=False):
        b=QPushButton(text); b.clicked.connect(action)
        if primary: b.setObjectName('primary')
        if danger: b.setObjectName('danger')
        return b
    def combo(self,items):
        w=QComboBox(); w.addItems(items); return w
    def pair(self,*widgets):
        w=QWidget(); l=QHBoxLayout(w); l.setContentsMargins(0,0,0,0)
        for x in widgets:l.addWidget(x)
        return w
    def group(self,title):
        g=QGroupBox(title); f=QFormLayout(g); f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows); return g,f
    def apply(self,cfg):
        self.source.setCurrentText(cfg['source']); self.camera.setCurrentText(str(cfg['camera'])); self.file.setText(Path(cfg['file']).name if cfg['file'] else 'Sin archivo')
        for k,w in self.controls.items():
            if isinstance(w,QCheckBox): w.setChecked(cfg[k])
            elif k=='device': w.setCurrentText('CPU' if cfg[k]=='cpu' else 'CUDA:0')
            elif k=='rotation': w.setCurrentText(str(cfg[k]))
            else: w.setValue(cfg[k])
        for k,w in self.classes.items(): w.setChecked(k in cfg['classes'])
    def changed(self,*_):
        if getattr(self,'applying',False):return
        self.cfg['model']=self.model.currentData() or ''
        self.cfg['source']=self.source.currentText()
        try:self.cfg['camera']=int(self.camera.currentText())
        except ValueError:pass
        for k,w in self.controls.items():
            self.cfg[k]=w.isChecked() if isinstance(w,QCheckBox) else int(w.currentText()) if k=='rotation' else ('cpu' if w.currentText()=='CPU' else '0') if k=='device' else w.value()
        self.cfg['classes']=[k for k,w in self.classes.items() if w.isChecked()]
        sig=self.source_signature()
        if getattr(self,'signature',sig)!=sig:
            self.signature=sig; self.video.cancel(); self.cfg['roi_points']=[]; self.cfg['roi_enabled']=False
            self.controls['roi_enabled'].blockSignals(True); self.controls['roi_enabled'].setChecked(False); self.controls['roi_enabled'].blockSignals(False)
            self.persist()
        if self.cfg['roi_enabled'] and not validate(self.cfg['roi_points']):
            self.cfg['roi_enabled']=False; self.controls['roi_enabled'].blockSignals(True); self.controls['roi_enabled'].setChecked(False); self.controls['roi_enabled'].blockSignals(False)
        if self.cfg['min_length']>self.cfg['max_length']:
            self.cfg['max_length']=self.cfg['min_length']; self.controls['max_length'].blockSignals(True); self.controls['max_length'].setValue(self.cfg['max_length']); self.controls['max_length'].blockSignals(False)
        self.engine.update(self.cfg)
        if self.packet is not None and not self.video.edit:
            self.video.show_frame(visual(self.packet['image'],self.cfg))
    def source_signature(self):
        return (self.cfg['source'],self.cfg['camera'] if self.cfg['source']=='Cámara' else self.cfg['file'],self.cfg['mirror'],self.cfg['rotation'])
    def roi_begin(self,kind):
        if self.packet is None:return self.safe(lambda:self.require(False,'Abre una fuente primero.'))
        if self.video.edit:self.video.cancel()
        state=self.engine.inspect()
        if state['record']:return self.safe(lambda:self.require(False,'Finaliza la grabación antes de editar la ROI.'))
        self.edit_mode=state['mode']; self.engine.set_mode('pause')
        frame=transform(self.packet['original'],self.cfg['mirror'],self.cfg['rotation'])
        self.video.begin(frame,kind)
        self.roi_info.setText('Arrastra un rectángulo. Esc cancela.' if kind=='rect' else 'Marca 3 o más vértices convexos en orden. Clic derecho termina. Esc cancela.')
    def resume_edit(self):
        mode=self.edit_mode; self.edit_mode=None
        if mode in ('detect','preview'):self.safe(lambda:self.engine.set_mode(mode))
        if self.packet is not None:self.video.show_frame(visual(self.packet['image'],self.cfg))
    def roi_finish(self,points):
        if not validate(points):
            self.resume_edit(); return self.safe(lambda:self.require(False,'Zona inválida. Usa un rectángulo o polígono convexo sin cruces.'))
        self.cfg['roi_points']=points; self.controls['roi_enabled'].setChecked(True); self.changed(); self.persist(); self.resume_edit()
    def roi_cancel(self):self.resume_edit()
    def roi_clear(self):
        self.video.cancel(); self.cfg['roi_points']=[]; self.controls['roi_enabled'].setChecked(False); self.changed(); self.persist()
    def zoom_reset(self):
        self.controls['view_roi'].setChecked(False); self.controls['view_zoom'].setValue(1.)
    def escape_action(self):
        if self.video.edit:self.video.cancel()
        elif self.isFullScreen():self.showNormal()
    def refresh_models(self):
        previous=self.model.currentData() or self.cfg.get('model',''); self.model.blockSignals(True); self.model.clear()
        for p in models(): self.model.addItem(str(p.parent.parent.relative_to(MODELS)) if p.parent.name=='weights' else str(p.parent.relative_to(MODELS)),str(p))
        if previous and Path(previous).is_file() and self.model.findData(previous)<0:self.model.addItem('Manual / '+Path(previous).name+' · '+Path(previous).parent.name,previous)
        i=self.model.findData(previous); self.model.setCurrentIndex(i if i>=0 else (0 if self.model.count() else -1)); self.model.blockSignals(False)
        self.changed()
    def browse_model(self):
        p,_=QFileDialog.getOpenFileName(self,'Selecciona pesos confiables',str(MODELS),'Pesos YOLO (*.pt)')
        if p:
            i=self.model.findData(p)
            if i<0:self.model.addItem('Manual / '+Path(p).name+' · '+Path(p).parent.name,p); i=self.model.count()-1
            self.model.setCurrentIndex(i); self.changed()
    def safe(self,fn):
        try:fn()
        except Exception as e: QMessageBox.warning(self,'Visión artificial',str(e))
    def load_model(self):
        if not self.model.currentData():return self.safe(lambda: self.require(False,'Selecciona un archivo .pt.'))
        self.engine.load(self.model.currentData()); self.persist()
    @staticmethod
    def require(ok,msg):
        if not ok:raise ValueError(msg)
    def source_changed(self,*_):
        self.changed(); cam=self.source.currentText()=='Cámara'; self.camera.setEnabled(cam); self.buttons['file'].setEnabled(not cam)
    def browse_file(self):
        filt='Imágenes (*.png *.jpg *.jpeg *.bmp *.tif *.webp)' if self.source.currentText()=='Imagen' else 'Videos (*.mp4 *.avi *.mov *.mkv *.wmv)'
        p,_=QFileDialog.getOpenFileName(self,'Seleccionar fuente',str(ROOT.parent),filt)
        if p:self.cfg['file']=p; self.file.setText(Path(p).name); self.changed()
    def open_source(self):
        def run():
            self.changed(); kind=self.cfg['source']; value=int(self.camera.currentText()) if kind=='Cámara' else self.cfg['file']
            self.require(kind=='Cámara' and value>=0 or kind!='Cámara' and bool(value) and Path(value).is_file(),'Selecciona una fuente válida.')
            self.engine.start_source(kind,value); self.calibration_confirmed=False; self.persist()
        self.safe(run)
    def scan(self):
        self.scan_busy=True
        def run():self.cameras_found.emit(scan_cameras())
        threading.Thread(target=run,daemon=True).start()
    def scanned(self,items):
        self.scan_busy=False; previous=self.camera.currentText(); self.camera.clear(); self.camera.addItems([str(i) for i in items]); self.camera.setCurrentText(previous if previous in [str(i) for i in items] or not items else str(items[0])); self.statusBar().showMessage(f'Cámaras detectadas (índices 0–7): {items or "ninguna"}',6000)
    def mode(self,m):self.safe(lambda:self.engine.set_mode(m))
    def stop(self):self.video.cancel(False); self.edit_mode=None; self.engine.stop()
    def record(self):self.safe(lambda:self.engine.recording(not self.engine.inspect()['record']))
    def store(self,include_csv):
        packet=self.packet
        if packet is None:return
        self.save_busy=True
        def run():
            try:self.saved.emit('Guardado: '+str(snapshot(packet,include_csv)))
            except Exception as e:self.saved.emit('ERROR: '+str(e))
        threading.Thread(target=run,daemon=True).start()
    def saved_result(self,msg):
        self.save_busy=False; self.statusBar().showMessage(msg,10000)
        if msg.startswith('ERROR'):QMessageBox.warning(self,'Almacenamiento',msg)
    def persist(self):
        try:save(self.cfg)
        except OSError as e:self.statusBar().showMessage('No se pudo guardar configuración: '+str(e),8000)
    def reset(self):
        self.video.cancel(); self.cfg={**DEFAULT,**{k:self.cfg[k] for k in ['model','source','camera','file']}}; target=self.cfg.copy(); self.applying=True; self.apply(target); self.applying=False; self.changed(); self.persist()
    def fullscreen(self):self.showNormal() if self.isFullScreen() else self.showFullScreen()
    def open_results(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        folder=ROOT/'resultados'; folder.mkdir(exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
    def tick(self):
        s=self.engine.inspect(); p=s['packet']; active=s['busy']; loaded=s['loaded']; mode=s['mode']; self.model_info.setText(('Cargado: '+str(Path(loaded).parent.parent.name if Path(loaded).parent.name=='weights' else Path(loaded).parent.name)+' / '+Path(loaded).name) if loaded else 'Sin modelo cargado'); self.model_info.setToolTip(loaded)
        self.source_info.setText(s['source']); self.metrics['gpu'].setText(s['gpu'] or 'Comprobando…'); self.badge.setText('● '+s['status'].upper()); self.badge.setStyleSheet('font-weight:700;color:'+('#ff7c83' if s['status']=='Error' else '#68e1a0' if mode=='detect' else '#8fb9d3'))
        self.buttons['load'].setEnabled(not s['loading'] and bool(self.model.currentData())); self.buttons['source'].setEnabled(not active and not self.scan_busy); self.buttons['scan'].setEnabled(not active and not self.scan_busy and self.source.currentText()=='Cámara'); self.buttons['detect'].setEnabled(bool(loaded) and loaded==self.model.currentData() and not s['loading'] and mode!='detect' and (active or p is not None)); self.buttons['pause'].setEnabled(mode=='detect'); self.buttons['stop'].setEnabled(active or p is not None or mode!='preview'); self.buttons['record'].setEnabled(s['record'] or mode=='detect' and s['source'] in ('Cámara activa','Video activo')); self.buttons['record'].setText('Finalizar grabación' if s['record'] else 'Grabar video'); self.buttons['capture'].setEnabled(p is not None and not self.save_busy); self.buttons['save'].setEnabled(p is not None and p['mode']=='detect' and bool(p['model']) and not self.save_busy)
        self.source.setEnabled(not active and not self.video.edit); self.camera.setEnabled(not active and not self.video.edit and self.source.currentText()=='Cámara'); self.buttons['file'].setEnabled(not active and not self.video.edit and self.source.currentText()!='Cámara')
        if s['error_id']!=self.error_id:
            self.error_id=s['error_id']; self.statusBar().showMessage('ERROR: '+s['error'],15000)
        if p is not self.packet:
            self.packet=p
            if p is None:
                self.video.blank(); self.table.setRowCount(0); self.resolution.setText('— px'); self.metrics['total'].setText('—')
                for v in self.counts.values():v.setText('—')
            else:
                self.video.show_frame(visual(p['image'],self.cfg)); self.resolution.setText(p['resolution']+' px'); rows=p['rows']; detecting=p['mode']=='detect' and bool(p['model']); self.metrics['total'].setText(str(len(rows)) if detecting else '—')
                for k,v in self.counts.items():v.setText(str(sum(x['clase_id']==k for x in rows)) if detecting else '—')
                self.table.setRowCount(len(rows))
                for i,x in enumerate(rows):
                    vals=[x['id'],x['clase'],f"{x['confianza']:.1%}",f"{x['x_px']:.1f}",f"{x['y_px']:.1f}",'N/D' if x['angulo_deg'] is None else f"{x['angulo_deg']:.1f}"]
                    xy=locate(self.calibration,(x['x_px'],x['y_px'])) if compatible(self.calibration,p) else None
                    vals.extend([f"{v:.2f}" for v in xy] if xy is not None else ['—','—'])
                    for j,v in enumerate(vals):self.table.setItem(i,j,QTableWidgetItem(str(v)))
        if not self.video.edit:
            self.roi_info.setText(('ROI activa' if self.cfg['roi_enabled'] else 'ROI desactivada') if validate(self.cfg['roi_points']) else 'ROI: sin definir · dibuja sobre la banda')
            self.roi_info.setText(self.roi_info.text()+f" | Zoom visual {self.cfg['view_zoom']:.1f}× | Inferencia {self.cfg['process_zoom']:.1f}×")
        else:
            for key in ('load','source','detect','pause','capture','save','record'):self.buttons[key].setEnabled(False)
        live=p is not None and time.monotonic()-p['wall']<1.5 and mode!='pause' and s['source'] not in ('Imagen cargada','Fin del video')
        self.metrics['fps'].setText(f"{p['fps']:.1f}" if live else '—'); self.metrics['ms'].setText(f"{p['ms']:.1f}" if p and p['ms'] is not None else '—'); self.metrics['device'].setText(('CUDA:0' if p['device']=='0' else 'CPU' if p['device']=='cpu' else '—') if p else '—'); self.metrics['vram'].setText(f"{s['vram'][0]:.2f} / {s['vram'][1]:.2f} GiB" if s['vram'] and p and p['device']=='0' else '—')
        if self.closing and not self.engine.alive() and not self.save_busy and not self.scan_busy:self.close()
    def closeEvent(self,event):
        if not self.closing:
            self.changed(); self.persist(); self.closing=True; self.engine.close(); self.setEnabled(False); self.statusBar().showMessage('Liberando cámara y finalizando tareas…')
        if self.engine.alive() or self.save_busy or self.scan_busy:event.ignore()
        else:self.timer.stop(); event.accept()
