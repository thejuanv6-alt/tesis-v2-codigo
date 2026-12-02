"""Panel de diagnóstico USB. Sólo envía una detección por pulsación."""
from PySide6.QtCore import QTimer
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from PySide6.QtNetwork import QTcpSocket, QAbstractSocket
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QLineEdit,QPushButton,QPlainTextEdit,QTableWidget,QTableWidgetItem,QAbstractItemView)
from .serial_protocol import encode, encode_cm, reply_matches
from .homography import compatible, locate, verified
import secrets

class SerialDialog(QDialog):
    def __init__(self, parent, wifi=False):
        super().__init__(parent); self.owner=parent; self.setWindowTitle('Puente USB — VIS1 / CM1'); self.resize(760,530)
        self.wifi = wifi
        self.port = QTcpSocket(self) if wifi else QSerialPort(self)
        self.port.readyRead.connect(self.read)
        if wifi:
            self.setWindowTitle('Prueba ESP32 Wi-Fi — VIS1')
            self.port.connected.connect(self.ping)
            self.port.errorOccurred.connect(self.on_network_error)
            self.port.disconnected.connect(self.on_network_disconnect)
        else:
            self.port.errorOccurred.connect(self.on_error)
        self.buf=bytearray(); self.expected=None; self.ready=False; self.seq=secrets.randbelow(1000000000)+1; self.rows=[]; self.shape=None; self.physical=[]; self.cal=None
        self.timeout=QTimer(self); self.timeout.setSingleShot(True); self.timeout.timeout.connect(self.expired)
        self.boot=QTimer(self); self.boot.setSingleShot(True); self.boot.timeout.connect(self.ping)
        l=QVBoxLayout(self); note=QLabel('Solo diagnóstico: X/Y en píxeles o cm del plano de banda. Sin movimiento. Retira la alimentación de actuadores y usa el sketch VIS1_CM1 para enviar cm.'); note.setWordWrap(True); l.addWidget(note)
        h=QHBoxLayout()
        actions = [('Conectar',self.connect_port),('Desconectar',self.disconnect)]
        if wifi:
            note.setText('Conecta Windows a la red Vision-SCARA-ESP32. El ESP32 confirma su salida UART. Inspecciona RX WIFI y TX UART en el monitor serial.')
            self.host = QLineEdit('192.168.4.1')
            h.addWidget(QLabel('IP del ESP32 (TCP 4210)'))
            h.addWidget(self.host, 1)
        else:
            self.combo=QComboBox(); h.addWidget(self.combo,1)
            actions.insert(0, ('Buscar COM', self.refresh))
        for name,fn in actions:
            b=QPushButton(name); b.clicked.connect(fn); h.addWidget(b)
        l.addLayout(h); self.state=QLabel('Desconectado'); l.addWidget(self.state)
        self.snapshot_btn=QPushButton('Capturar detecciones del fotograma actual'); self.snapshot_btn.clicked.connect(self.snapshot); l.addWidget(self.snapshot_btn)
        self.info=QLabel('Sin muestra'); self.info.setWordWrap(True); l.addWidget(self.info)
        self.table=QTableWidget(0,7); self.table.setHorizontalHeaderLabels(['Clase','X px','Y px','Ángulo imagen °','Confianza','X cm','Y cm']); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.itemSelectionChanged.connect(self.buttons); l.addWidget(self.table)
        self.send_btn=QPushButton('Enviar SOLO la detección seleccionada'); self.send_btn.clicked.connect(self.send); l.addWidget(self.send_btn)
        self.cm_btn=QPushButton('Enviar SOLO la detección seleccionada en cm'); self.cm_btn.clicked.connect(self.send_cm); l.addWidget(self.cm_btn)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.document().setMaximumBlockCount(300); l.addWidget(self.log)
        if wifi:
            self.cm_btn.hide()
        else:
            self.refresh()
        self.buttons()
    def refresh(self):
        old=self.combo.currentData(); self.combo.clear()
        for p in QSerialPortInfo.availablePorts(): self.combo.addItem(f'{p.portName()} — {p.description()}',p.portName())
        i=self.combo.findData(old)
        if i>=0:self.combo.setCurrentIndex(i)
    def buttons(self):
        i=self.table.currentRow(); enabled=self.ready and self.expected is None and 0<=i<len(self.rows) and self.shape is not None
        self.send_btn.setEnabled(enabled)
        if not hasattr(self,'cm_btn'):return
        self.cm_btn.setEnabled(not self.wifi and enabled and self.owner.calibration_confirmed and i<len(self.physical) and self.physical[i] is not None and self.cal is not None and verified(self.cal))
    def connect_port(self):
        if self.wifi:
            self.disconnect()
            self.state.setText('Conectando al ESP32…')
            self.timeout.start(3000)
            self.port.connectToHost(self.host.text().strip(), 4210)
            return
        if not self.combo.currentData(): self.state.setText('No hay puerto COM seleccionado'); return
        self.disconnect(); self.port.setPortName(self.combo.currentData()); self.port.setBaudRate(115200)
        from PySide6.QtCore import QIODevice
        if not self.port.open(QIODevice.OpenModeFlag.ReadWrite): self.state.setText(self.port.errorString()); return
        self.state.setText('Puerto abierto; esperando reinicio del Uno…'); self.boot.start(2200)
    def disconnect(self):
        self.boot.stop(); self.timeout.stop(); self.expected=None; self.ready=False; self.buf.clear()
        if self.wifi:
            self.port.abort()
        elif self.port.isOpen():self.port.close()
        self.state.setText('Desconectado'); self.buttons()
    def on_network_error(self, _error):
        message = self.port.errorString()
        self.disconnect()
        self.state.setText('Error Wi-Fi: ' + message)
    def on_network_disconnect(self):
        if self.ready or self.expected is not None:
            self.disconnect()
            self.state.setText('Conexión con el ESP32 cerrada')
    def on_error(self,err):
        if err in (QSerialPort.SerialPortError.ResourceError,QSerialPort.SerialPortError.DeviceNotFoundError):
            msg=self.port.errorString(); self.disconnect(); self.state.setText('Error: '+msg)
    def write(self,data,expected):
        self.expected=expected; self.log.appendPlainText('TX '+data.decode().strip()); self.buttons()
        if self.port.write(data)!=len(data):self.disconnect(); self.state.setText('Error al escribir'); return
        self.timeout.start(3000)
    def next_seq(self): self.seq=self.seq%2147483647+1; return self.seq
    def ping(self):
        if (self.port.state() == QAbstractSocket.SocketState.ConnectedState if self.wifi else self.port.isOpen()):
            n=self.next_seq(); self.write(f'PING1,{n}\n'.encode(),f'PONG1,{n}')
    def expired(self):
        self.log.appendPlainText('Sin confirmación en 3 s. No se reenvía automáticamente.')
        self.disconnect()
        self.state.setText('Revisa la red Wi-Fi, la IP y el sketch' if self.wifi else 'Sin ACK: revisa sketch y puerto; reconecta')
    def read(self):
        self.buf.extend(bytes(self.port.readAll()))
        while b'\n' in self.buf:
            line,_,tail=self.buf.partition(b'\n'); self.buf=bytearray(tail); s=line.decode('ascii',errors='replace').strip(); self.log.appendPlainText('RX '+s)
            if self.expected and reply_matches(s,self.expected):
                forwarded = self.wifi and self.expected.startswith('FWD1,')
                self.timeout.stop(); self.expected=None; self.ready=True
                self.state.setText('ESP32 confirmó la salida UART' if forwarded else 'Conectado — respuesta verificada')
                self.buttons()
        if len(self.buf)>256:self.buf.clear()
    def snapshot(self):
        p=self.owner.engine.inspect()['packet']; self.rows=[]; self.shape=None; self.physical=[]; self.cal=None; self.table.setRowCount(0)
        if p is None or p['mode']!='detect' or not p['model'] or not p['rows']:
            self.info.setText('No hay detecciones válidas en el fotograma.'); self.buttons(); return
        self.rows=[dict(r) for r in p['rows']]; h,w=p['transformed'].shape[:2]; self.shape=(w,h)
        self.info.setText(f"Muestra fija: fotograma {p['seq']} · {p['time']} · {w}×{h} px · espejo {p['mirror']} · giro {p['rotation']}°. No es seguimiento en vivo.")
        self.cal=self.owner.calibration if compatible(self.owner.calibration,p) else None
        if not self.owner.calibration_confirmed:self.info.setText(self.info.text()+' | cm pendientes de verificación')
        self.physical=[locate(self.cal,(r['x_px'],r['y_px'])) if self.cal else None for r in self.rows]
        self.table.setRowCount(len(self.rows))
        for i,r in enumerate(self.rows):
            for j,v in enumerate([r['clase'],f"{r['x_px']:.1f}",f"{r['y_px']:.1f}",'N/D' if r['angulo_deg'] is None else f"{r['angulo_deg']:.1f}",f"{r['confianza']:.1%}"]): self.table.setItem(i,j,QTableWidgetItem(v))
            xy=self.physical[i]
            for j,v in enumerate([f'{v:.2f}' for v in xy] if xy is not None else ['—','—'],5):self.table.setItem(i,j,QTableWidgetItem(v))
        self.table.selectRow(0); self.buttons()
    def send(self):
        i=self.table.currentRow()
        if not self.ready or self.expected or not self.shape or not 0<=i<len(self.rows):return
        try: data=encode(self.next_seq(),self.rows[i],*self.shape)
        except ValueError as e:self.log.appendPlainText(str(e)); return
        ack = 'FWD1,' if self.wifi else 'ACK1,'
        self.state.setText('Esperando confirmación…')
        self.write(data, ack + data.decode().strip().split(',',1)[1])
    def send_cm(self):
        i=self.table.currentRow()
        if not self.cm_btn.isEnabled() or not 0<=i<len(self.rows):return
        try:data=encode_cm(self.next_seq(),self.rows[i],self.physical[i],self.cal['length'],self.cal['width'])
        except ValueError as e:self.log.appendPlainText(str(e)); return
        self.state.setText('Esperando ACKCM1…'); self.write(data,'ACKCM1,'+data.decode().strip().split(',',1)[1])
    def done(self,result): self.disconnect(); super().done(result)
