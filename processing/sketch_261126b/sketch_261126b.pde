import processing.serial.*;
import controlP5.*;

Serial miPuerto;
ControlP5 cp5;


String PUERTO_COM = "COM7";


final float L1 = 228.0;
final float L2 = 136.5;


final float DEP_T1  = 74.0;
final float DEP_T2  = 0.0;
final float DEP_PHI = 0.0;
final float DEP_Z   = 173.0;


final float T1_MIN  = 0.0;
final float T1_MAX  = 175.0;
final float T2_MIN  = -150.0;
final float T2_MAX  = 0.0;
final float PHI_MIN = 0.0;
final float PHI_MAX = 160.0;
final float Z_MIN   = 0.0;
final float Z_MAX   = 175.0;

final int GRIP_ABIERTO = 175;
final int GRIP_CERRADO = 90;


int saveStatus  = 0; 
int runStatus   = 0;
float theta1    = 0;
float theta2    = 0;
float phi       = 0;
float zPos      = 0;
int gripper     = GRIP_ABIERTO;
int velocidad   = 2000;
int aceleracion = 1000;
int estadoBanda = 0; 

float coordX = L1 + L2;
float coordY = 0;


float realX    = L1 + L2;
float realY    = 0.0;
float realZ    = 0.0;
float realT1   = 0.0;
float realT2   = 0.0;
float realPhi  = 0.0;
int   realGrip = GRIP_ABIERTO;

boolean telemetriaRecibida = false;
boolean esperandoLlegada   = false;
String estadoMensajeAuto   = "Listo para operar.";

boolean interfazLista            = false;
boolean silenciarEventos         = false;
boolean actualizandoDesdeInversa = false;
boolean enviarTrama              = false;
int ultimoEnvioMs                = 0;

void setup() {
  size(860, 650);
  cp5 = new ControlP5(this);

  println("Puertos COM detectados en Windows: " + join(Serial.list(), ", "));

  try {
    miPuerto = new Serial(this, PUERTO_COM, 115200);
    miPuerto.bufferUntil('\n');
    println("Conectado a " + PUERTO_COM);
  } catch (Exception e) {
    println("ERROR: No se pudo abrir " + PUERTO_COM + ". Cierra el Monitor Serial de Arduino IDE y verifica el puerto.");
  }

  
  cp5.addTextfield("inputX").setPosition(430, 58).setSize(85, 25).setAutoClear(false).setText(nf(coordX, 0, 1)).setLabel("X (mm)");
  cp5.addTextfield("inputY").setPosition(430, 108).setSize(85, 25).setAutoClear(false).setText(nf(coordY, 0, 1)).setLabel("Y (mm)");
  cp5.addButton("BotonMoverXY").setPosition(535, 78).setSize(150, 40).setLabel("Mover a X, Y");

  
  cp5.addSlider("theta1").setPosition(40, 60).setSize(220, 20).setRange(T1_MIN, T1_MAX).setValue(0).setLabel("Theta 1 (Base)");
  cp5.addSlider("theta2").setPosition(40, 100).setSize(220, 20).setRange(T2_MIN, T2_MAX).setValue(0).setLabel("Theta 2 (Codo)");
  cp5.addSlider("phi").setPosition(40, 140).setSize(220, 20).setRange(PHI_MIN, PHI_MAX).setValue(0).setLabel("Phi (Muneca)");
  cp5.addSlider("zPos").setPosition(40, 180).setSize(220, 20).setRange(Z_MIN, Z_MAX).setValue(0).setLabel("Eje Z / d3 (mm)");
  cp5.addSlider("gripper").setPosition(40, 220).setSize(220, 20).setRange(0, 180).setValue(GRIP_ABIERTO).setLabel("Gripper");
  cp5.addSlider("velocidad").setPosition(40, 260).setSize(220, 20).setRange(500, 4000).setValue(2000).setLabel("Velocidad");
  cp5.addSlider("aceleracion").setPosition(40, 300).setSize(220, 20).setRange(500, 2000).setValue(1000).setLabel("Aceleracion");

  
  cp5.addButton("BandaAvanzar").setPosition(430, 195).setSize(115, 36).setColorBackground(color(30, 130, 60)).setLabel("Avanzar");
  cp5.addButton("BandaParar").setPosition(555, 195).setSize(100, 36).setColorBackground(color(180, 40, 40)).setLabel("Parar");
  cp5.addButton("BandaReversa").setPosition(665, 195).setSize(115, 36).setColorBackground(color(180, 120, 20)).setLabel("Reversa");

  
  cp5.addButton("BotonIrDeposito").setPosition(430, 285).setSize(170, 44).setColorBackground(color(200, 110, 20)).setLabel("Ir a Deposito (Rapido)");
  cp5.addButton("BotonDepositarYHome").setPosition(610, 285).setSize(170, 44).setColorBackground(color(20, 140, 130)).setLabel("Depositar + Soltar + Home");

  cp5.addButton("BotonHomeAgil").setPosition(430, 342).setSize(170, 38).setColorBackground(color(40, 110, 185)).setLabel("Home Agil (Rapido)");
  cp5.addButton("BotonHoming").setPosition(610, 342).setSize(170, 38).setColorBackground(color(65, 75, 130)).setLabel("Calibrar (Switches)");

  cp5.addButton("BotonConsultarPos").setPosition(430, 392).setSize(350, 34).setColorBackground(color(85, 92, 108)).setLabel("Consultar Posicion Real (?)");

  interfazLista = true;
}

void draw() {
  background(28);
  fill(255);
  textSize(18);
  text("Control SCARA + Ruta Optima a Deposito (" + PUERTO_COM + ")", 40, 35);

  textSize(14);
  text("Control de Banda Transportadora:", 430, 182);
  String textoBanda = (estadoBanda == 1) ? "AVANZANDO" : (estadoBanda == 2) ? "REVERSA" : "DETENIDA";
  text("Estado Banda: " + textoBanda, 430, 255);

  fill(245, 200, 110);
  textSize(13);
  text("Set Point Deposito: X=100.59 mm, Y=350.34 mm, Z=173 mm (T1=74, T2=0)", 40, 355);

  fill(190);
  text("Consigna local (Sliders): X=" + nf(coordX, 0, 2) + " | Y=" + nf(coordY, 0, 2) + " | Z=" + nf(zPos, 0, 2) + " mm", 40, 380);

  
  fill(42);
  noStroke();
  rect(40, 445, 780, 125, 8);

  if (!telemetriaRecibida) {
    fill(230, 180, 70);
    textSize(14);
    text("ESTADO: Esperando fin de homing() o respuesta [POS] del Arduino Uno...", 58, 472);
  } else if (esperandoLlegada) {
    fill(240, 190, 60);
    textSize(14);
    text("ESTADO: EN MOVIMIENTO...", 58, 472);
  } else {
    fill(90, 235, 145);
    textSize(14);
    text("ESTADO: POSICION REAL CONFIRMADA POR ARDUINO UNO", 58, 472);
  }

  fill(255);
  textSize(20);
  text("X: " + nf(realX, 0, 2) + " mm     Y: " + nf(realY, 0, 2) + " mm     Z (d3): " + nf(realZ, 0, 2) + " mm", 58, 512);

  fill(185, 220, 255);
  textSize(14);
  text("Articulaciones ->  T1: " + nf(realT1, 0, 2) + " deg   |   T2: " + nf(realT2, 0, 2) +
       " deg   |   Phi: " + nf(realPhi, 0, 2) + " deg   |   Gripper: " + realGrip + " deg", 58, 548);

  
  fill(42);
  rect(40, 582, 780, 45, 8);
  fill(140, 230, 210);
  textSize(13);
  text("Rutina: " + estadoMensajeAuto, 58, 609);

  if (enviarTrama && (millis() - ultimoEnvioMs >= 80)) {
    enviarDatosSeriales();
    enviarTrama = false;
    ultimoEnvioMs = millis();
  }
}

void serialEvent(Serial puerto) {
  String linea = puerto.readStringUntil('\n');
  if (linea == null) return;

  String limpia = trim(linea);
  println("UNO <- " + limpia);

  if (limpia.startsWith("[AUTO")) {
    estadoMensajeAuto = limpia;
  } else if (limpia.startsWith("[POS] ")) {
    parsearPosicionReal(limpia.substring(6));
  }
}

void parsearPosicionReal(String cuerpo) {
  try {
    String[] pares = split(cuerpo, ',');
    for (int i = 0; i < pares.length; i++) {
      String[] kv = split(trim(pares[i]), '=');
      if (kv.length != 2) continue;
      String clave = trim(kv[0]);
      String valor = trim(kv[1]);

      if (clave.equals("X"))         realX    = float(valor);
      else if (clave.equals("Y"))    realY    = float(valor);
      else if (clave.equals("Z"))    realZ    = float(valor);
      else if (clave.equals("T1"))   realT1   = float(valor);
      else if (clave.equals("T2"))   realT2   = float(valor);
      else if (clave.equals("Phi"))  realPhi  = float(valor);
      else if (clave.equals("Grip")) realGrip = int(valor);
    }
    telemetriaRecibida = true;
    esperandoLlegada   = false;
  } catch (Exception e) {
    println("AVISO: Error parseando telemetria [POS]: " + cuerpo);
  }
}

void sincronizarUI(float t1, float t2, float p, float z, int g) {
  silenciarEventos = true;
  theta1  = t1;
  theta2  = t2;
  phi     = p;
  zPos    = z;
  gripper = g;

  float t1Rad = radians(theta1);
  float t2Rad = radians(theta2);
  coordX = L1 * cos(t1Rad) + L2 * cos(t1Rad + t2Rad);
  coordY = L1 * sin(t1Rad) + L2 * sin(t1Rad + t2Rad);

  cp5.get(Slider.class, "theta1").setValue(theta1);
  cp5.get(Slider.class, "theta2").setValue(theta2);
  cp5.get(Slider.class, "phi").setValue(phi);
  cp5.get(Slider.class, "zPos").setValue(zPos);
  cp5.get(Slider.class, "gripper").setValue(gripper);
  cp5.get(Textfield.class, "inputX").setText(nf(coordX, 0, 1));
  cp5.get(Textfield.class, "inputY").setText(nf(coordY, 0, 1));
  enviarTrama = false;
  silenciarEventos = false;
}

void controlEvent(ControlEvent evento) {
  if (!interfazLista || silenciarEventos) return;

  if (evento.isFrom("theta1") || evento.isFrom("theta2") || evento.isFrom("phi") ||
      evento.isFrom("zPos") || evento.isFrom("gripper") ||
      evento.isFrom("velocidad") || evento.isFrom("aceleracion")) {

    if (!actualizandoDesdeInversa) {
      float t1 = radians(theta1);
      float t2 = radians(theta2);
      coordX = L1 * cos(t1) + L2 * cos(t1 + t2);
      coordY = L1 * sin(t1) + L2 * sin(t1 + t2);

      Textfield campoX = cp5.get(Textfield.class, "inputX");
      Textfield campoY = cp5.get(Textfield.class, "inputY");
      if (campoX != null && campoY != null) {
        campoX.setText(nf(coordX, 0, 1));
        campoY.setText(nf(coordY, 0, 1));
      }
    }
    enviarTrama = true;
  }
}

public void BotonMoverXY() {
  if (!interfazLista) return;
  actualizandoDesdeInversa = true;

  float px = float(cp5.get(Textfield.class, "inputX").getText());
  float py = float(cp5.get(Textfield.class, "inputY").getText());

  if (Float.isNaN(px) || Float.isNaN(py)) {
    println("ALERTA: Ingresa valores numericos validos en X y Y.");
    actualizandoDesdeInversa = false;
    return;
  }

  float cosT2 = (sq(px) + sq(py) - sq(L1) - sq(L2)) / (2.0 * L1 * L2);
  
  if (cosT2 > 1.002 || cosT2 < -1.002) {
    println("ALERTA: Coordenada fuera del espacio de trabajo.");
    actualizandoDesdeInversa = false;
    return;
  }
  cosT2 = constrain(cosT2, -1.0, 1.0);

  float t2Rad = -acos(cosT2);
  float t1Rad = atan2(py, px) - atan2(L2 * sin(t2Rad), L1 + L2 * cos(t2Rad));

  float t1Deg = degrees(t1Rad);
  float t2Deg = degrees(t2Rad);
  if (t1Deg > 180.0)  t1Deg -= 360.0;
  if (t1Deg < -180.0) t1Deg += 360.0;

  if (t1Deg < T1_MIN || t1Deg > T1_MAX || t2Deg < T2_MIN || t2Deg > T2_MAX) {
    println("ALERTA: Solucion fuera de limites seguros (T1=" + nf(t1Deg, 0, 1) + ", T2=" + nf(t2Deg, 0, 1) + ").");
    actualizandoDesdeInversa = false;
    return;
  }

  theta1 = t1Deg;
  theta2 = t2Deg;
  coordX = px;
  coordY = py;

  cp5.get(Slider.class, "theta1").setValue(theta1);
  cp5.get(Slider.class, "theta2").setValue(theta2);

  actualizandoDesdeInversa = false;
  enviarTrama = true;
}


public void BotonIrDeposito() {
  if (!interfazLista) return;
  sincronizarUI(DEP_T1, DEP_T2, DEP_PHI, DEP_Z, gripper);
  estadoMensajeAuto = "Enviando ruta optima al deposito...";
  saveStatus = 4;
  enviarDatosSeriales();
  saveStatus = 0;
  ultimoEnvioMs = millis();
}


public void BotonDepositarYHome() {
  if (!interfazLista) return;
  sincronizarUI(0, 0, 0, 0, GRIP_ABIERTO);
  estadoMensajeAuto = "Iniciando ciclo completo: Deposito -> Soltar -> Home Agil...";
  saveStatus = 5;
  enviarDatosSeriales();
  saveStatus = 0;
  ultimoEnvioMs = millis();
}


public void BotonHomeAgil() {
  if (!interfazLista) return;
  sincronizarUI(0, 0, 0, 0, gripper);
  estadoMensajeAuto = "Iniciando Home Agil...";
  saveStatus = 6;
  enviarDatosSeriales();
  saveStatus = 0;
  ultimoEnvioMs = millis();
}


public void BotonHoming() {
  if (!interfazLista) return;
  sincronizarUI(0, 0, 0, 0, gripper);
  estadoMensajeAuto = "Calibrando contra finales de carrera...";
  saveStatus = 3;
  enviarDatosSeriales();
  saveStatus = 0;
  ultimoEnvioMs = millis();
}

public void BotonConsultarPos() {
  if (!interfazLista || miPuerto == null) return;
  miPuerto.write("?\n");
  println("TX -> ?");
}

public void BandaAvanzar() {
  if (!interfazLista) return;
  estadoBanda = 1;
  enviarTrama = true;
}

public void BandaParar() {
  if (!interfazLista) return;
  estadoBanda = 0;
  enviarTrama = true;
}

public void BandaReversa() {
  if (!interfazLista) return;
  estadoBanda = 2;
  enviarTrama = true;
}

void enviarDatosSeriales() {
  if (miPuerto != null) {
    esperandoLlegada = true;
    String trama = saveStatus + "," + runStatus + "," +
                   round(theta1) + "," + round(theta2) + "," +
                   round(phi) + "," + round(zPos) + "," +
                   gripper + "," + velocidad + "," + aceleracion + "," +
                   estadoBanda + ",\n";
    miPuerto.write(trama);
    println("TX -> " + trim(trama));
  }
}
