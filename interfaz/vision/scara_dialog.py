"""Vista de ensayo estático. No importa ni utiliza el puerto serie."""
import math
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QColor,QPainter,QPen,QPolygonF
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QScrollArea,QLabel,QDoubleSpinBox,QPushButton,QComboBox,QCheckBox,QMessageBox,QTableWidget,QTableWidgetItem,QAbstractItemView,QHeaderView)
from . import scara_math as sm
from .homography import compatible,locate,verified,project

class Plot(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumSize(460,330);self.c=sm.DEFAULT;self.points=[];self.goal=None;self.q=(0,0);self.selected=-1
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.fillRect(self.rect(),QColor('#101923'))
        c=self.c; r=c['l1']+c['l2']; corners=[sm.belt(c,x,y) for x,y in ((0,0),(c['length'],0),(c['length'],c['width']),(0,c['width']))]; allp=corners+[(-r,-r),(r,r)]; xs,ys=zip(*allp);lo,hi=min(xs),max(xs);bottom,top=min(ys),max(ys);scale=min((self.width()-50)/max(1,hi-lo),(self.height()-64)/max(1,top-bottom));ox=(self.width()-(hi-lo)*scale)/2-lo*scale;oy=(self.height()-(top-bottom)*scale)/2+top*scale
        def pt(v):return QPointF(ox+v[0]*scale,oy-v[1]*scale)
        def line(a,b,color,w=1):p.setPen(QPen(QColor(color),w));p.drawLine(pt(a),pt(b))
        def circle(v,rad,color,fill=False):p.setPen(QPen(QColor(color),1.5));p.setBrush(QColor(color) if fill else Qt.BrushStyle.NoBrush);p.drawEllipse(pt(v),rad,rad)
        p.setBrush(Qt.BrushStyle.NoBrush);circle((0,0),r*scale,'#39566e');circle((0,0),abs(c['l1']-c['l2'])*scale,'#39566e')
        line((-r,0),(r,0),'#354656');line((0,-r),(0,r),'#354656')
        p.setPen(QPen(QColor('#648e9a'),2));p.setBrush(QColor('#20333d'));p.drawPolygon(QPolygonF([pt(v) for v in corners]));p.setPen(QColor('#d0e5eb'));p.drawText(pt(corners[0])+QPointF(4,-6),'P1');p.drawText(pt((r,0))+QPointF(-22,-5),'+X');p.drawText(pt((0,r))+QPointF(5,12),'+Y')
        for i,(xy,ok) in enumerate(self.points):
            circle(xy,6 if i==self.selected else 4,'#65e39c' if ok else '#f08480',True);p.setPen(QColor('#e5eef4'));p.drawText(pt(xy)+QPointF(8,-6),str(i+1))
        elbow,tip=sm.fk(c,*self.q);line((0,0),elbow,'#248ed1',9);line(elbow,tip,'#56b9ef',8)
        for v in ((0,0),elbow,tip):circle(v,7,'#a9ddfa',True)
        if self.goal is not None:circle(self.goal,10,'#ffc75b');p.setPen(QColor('#ffc75b'));p.drawText(pt(self.goal)+QPointF(12,15),'Objetivo')
        p.setPen(QColor('#a0b6c7'));p.drawText(12,18,'Vista superior | mm | +X derecha, +Y arriba');p.drawText(12,self.height()-12,'Verde/rojo: factibilidad XY teórica · no valida colisiones')

class ScaraDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.setWindowTitle('SCARA v1.6 — Simulación sin movimiento');self.resize(1060,710);self.c=sm.load();self.widgets={};self.rows=[];self.active=False;self.home=True
        outer=QVBoxLayout(self);warn=QLabel('SIMULACIÓN EXCLUSIVA · parámetros y sentidos provisionales · no envía comandos al Arduino.');warn.setWordWrap(True);outer.addWidget(warn)
        body=QHBoxLayout();outer.addLayout(body,1);side=QWidget();form=QFormLayout(side)
        fields=[('dx','P1 X respecto a base (mm)',-2000,2000),('dy','P1 Y respecto a base (mm)',-2000,2000),('length','Largo calibrado (mm)',1,2000),('width','Ancho calibrado (mm)',1,2000),('rotation','Giro eje X banda (° CCW)',-360,360),('l1','L1 (mm)',1,1000),('l2','L2 (mm)',1,1000),('offset1','Hombro HOME (° CCW)',-360,360),('offset2','Codo relativo HOME (° CCW)',-360,360),('offset3','Muñeca HOME relativa (°)',-360,360),('gap','Pinza–banda HOME (mm)',0,1000),('zmax','Límite Z (mm)',0,175)]
        for k,label,lo,hi in fields:
            w=QDoubleSpinBox();w.setRange(lo,hi);w.setDecimals(2);w.setValue(self.c[k]);self.widgets[k]=w;form.addRow(label,w);w.valueChanged.connect(self.update_view)
        for k,label in [('mirror_y','Eje Y banda'),('sign1','Sentido motor hombro'),('sign2','Sentido motor codo'),('sign3','Sentido motor muñeca')]:
            w=QComboBox();w.addItem('+1',1);w.addItem('-1',-1);w.setCurrentIndex(w.findData(int(self.c[k])));self.widgets[k]=w;form.addRow(label,w);w.currentIndexChanged.connect(self.update_view)
        b=QPushButton('Guardar parámetros');b.clicked.connect(self.persist);form.addRow(b);b=QPushButton('Restablecer valores iniciales');b.clicked.connect(self.reset);form.addRow(b);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(side);scroll.setMinimumWidth(335);body.addWidget(scroll)
        right=QVBoxLayout();body.addLayout(right,1);self.plot=Plot();right.addWidget(self.plot,1);self.info=QLabel('');self.info.setWordWrap(True);right.addWidget(self.info)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['Clase','Conf.','X banda mm','Y banda mm','XY']);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);self.table.setMaximumHeight(140);right.addWidget(self.table);self.table.currentCellChanged.connect(self.select)
        row=QHBoxLayout();right.addLayout(row);b=QPushButton('Capturar detecciones');b.clicked.connect(self.snapshot);row.addWidget(b);b=QPushButton('Ver HOME');b.clicked.connect(self.show_home);row.addWidget(b);b=QPushButton('Calcular');b.clicked.connect(self.target_changed);row.addWidget(b);self.manual=QCheckBox('Punto manual');self.manual.setChecked(True);row.addWidget(self.manual);self.manual.toggled.connect(self.manual_changed)
        row=QHBoxLayout();right.addLayout(row);self.x=QDoubleSpinBox();self.y=QDoubleSpinBox();self.h=QDoubleSpinBox()
        for label,w,maximum in [('X banda mm',self.x,2000),('Y banda mm',self.y,2000),('Altura batería mm',self.h,1000)]:
            w.setRange(0,maximum);w.setDecimals(2);row.addWidget(QLabel(label));row.addWidget(w);w.valueChanged.connect(self.target_changed)
        self.hknown=QCheckBox('Altura medida');row.addWidget(self.hknown);self.hknown.toggled.connect(self.update_view)
        self.status=QLabel('');self.status.setWordWrap(True);right.addWidget(self.status);self.result=QLabel('');self.result.setWordWrap(True);right.addWidget(self.result);self.active=True;self.update_view()
    def params(self):return sm.validate({k:w.currentData() if isinstance(w,QComboBox) else w.value() for k,w in self.widgets.items()})
    def persist(self):
        try:sm.save(self.params());QMessageBox.information(self,'SCARA','Parámetros guardados. No implica validación física.')
        except (ValueError,OSError) as e:QMessageBox.warning(self,'SCARA',str(e))
    def reset(self):
        self.active=False
        for k,w in self.widgets.items():
            if isinstance(w,QComboBox):w.setCurrentIndex(w.findData(int(sm.DEFAULT[k])))
            else:w.setValue(sm.DEFAULT[k])
        self.active=True;self.update_view()
    def manual_changed(self,*_):self.home=False;self.update_view()
    def target_changed(self,*_):self.home=False;self.update_view()
    def show_home(self):self.home=True;self.update_view()
    def select(self,*_):
        if not self.active:return
        self.home=False;self.manual.setChecked(False);self.update_view()
    def snapshot(self):
        p=self.owner.engine.inspect()['packet'];cal=self.owner.calibration;self.active=False;self.rows=[];self.table.setRowCount(0)
        if not p or p['mode']!='detect' or not p['model'] or not compatible(cal,p):self.info.setText('Sin detecciones con homografía compatible; usa punto manual o calibra la cámara.');self.manual.setChecked(True)
        else:
            ok=verified(cal) and self.owner.calibration_confirmed
            self.info.setText(f"Fotograma fijo {p['seq']} · homografía {'verificada en sesión' if ok else 'NO verificada en sesión; estimaciones'} · región {cal['length']*10:g} × {cal['width']*10:g} mm")
            if abs(self.widgets['length'].value()-cal['length']*10)>.01 or abs(self.widgets['width'].value()-cal['width']*10)>.01:
                self.info.setText(self.info.text()+' | Dimensiones distintas: confirma P1 y ajusta largo/ancho antes de interpretar el resultado.')
                self.manual.setChecked(True);self.active=True;self.home=False;self.update_view();return
            for r in p['rows']:
                xy=locate(cal,(r['x_px'],r['y_px']))
                if xy is None:continue
                axis=None
                if r['angulo_deg'] is not None:
                    a=math.radians(r['angulo_deg']);x,y=r['x_px'],r['y_px'];d=5
                    try:
                        u=locate(cal,(x-d*math.cos(a),y-d*math.sin(a)));v=locate(cal,(x+d*math.cos(a),y+d*math.sin(a)))
                        if u and v:axis=math.degrees(math.atan2(v[1]-u[1],v[0]-u[0]))
                    except ValueError:pass
                self.rows.append((r,xy[0]*10,xy[1]*10,axis))
            self.table.setRowCount(len(self.rows))
            for i,(r,x,y,axis) in enumerate(self.rows):
                for j,v in enumerate((r['clase'],f"{r['confianza']:.1%}",f'{x:.2f}',f'{y:.2f}','—')):self.table.setItem(i,j,QTableWidgetItem(v))
            if self.rows:self.table.selectRow(0);self.manual.setChecked(False)
            else:self.manual.setChecked(True)
        self.active=True;self.home=False;self.update_view()
    def update_view(self,*_):
        if not self.active:return
        c=self.params();self.plot.c=c;self.plot.points=[];self.plot.selected=self.table.currentRow() if not self.manual.isChecked() else -1;self.plot.goal=None;self.plot.q=(0,0)
        for i,(_,x,y,axis) in enumerate(self.rows):
            xy=sm.belt(c,x,y);ok=0<=x<=c['length'] and 0<=y<=c['width'] and bool(sm.ik(c,*xy)[1]);self.plot.points.append((xy,ok));self.table.item(i,4).setText('Factible' if ok else 'No factible')
        self.x.setEnabled(self.manual.isChecked());self.y.setEnabled(self.manual.isChecked());axis=None
        if self.home:
            self.status.setText('HOME virtual · θ1 = θ2 = 0° de motor');self.result.setText('Punta XY: %.2f, %.2f mm'%sm.fk(c,0,0)[1]);self.plot.update();return
        if self.manual.isChecked():x,y=self.x.value(),self.y.value()
        elif 0<=self.table.currentRow()<len(self.rows):_,x,y,axis=self.rows[self.table.currentRow()]
        else:self.status.setText('Selecciona una detección o un punto manual.');self.result.clear();self.plot.update();return
        xy=sm.belt(c,x,y);self.plot.goal=xy
        state,solutions=sm.ik(c,*xy) if 0<=x<=c['length'] and 0<=y<=c['width'] else ('Punto fuera de región calibrada',[])
        self.status.setText(f'{state} | X robot {xy[0]:.2f} mm · Y robot {xy[1]:.2f} mm | distancia radial {math.hypot(*xy):.2f} mm')
        lines=[]
        if solutions:
            self.plot.q=solutions[0][:2]
            for q1,q2,err in solutions:
                line=f'θ1 {q1:.2f}° · θ2 {q2:.2f}° · error algebraico {err:.6f} mm'
                if axis is not None:
                    wa=c['rotation']+c['mirror_y']*axis;w=sm.wrist(c,q1,q2,wa);line+=' · muñeca teórica: '+(', '.join(f'{v:.2f}°' for v in w) if w else 'sin solución')
                lines.append(line)
        if self.hknown.isChecked():z,ok=sm.z_top(c,self.h.value());lines.append(f'Z hasta superficie superior: {z:.2f} mm · '+('dentro de límite' if ok else 'fuera de límite'))
        else:lines.append('Z: pendiente de altura medida de batería.')
        lines.append('Muñeca, agarre, colisiones y sentidos de motor no validados. No es una trayectoria.')
        self.result.setText('\n'.join(lines));self.plot.update()
