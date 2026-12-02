



















#include <Arduino.h>
#include <errno.h>
#include <limits.h>
#include <AccelStepper.h>
#include <Servo.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define CNC_ENABLE_PIN 8



const bool MODO_SOLO_VISION = false;
bool homingValido = false;


#define limitSwitch1 A3  
#define limitSwitch2 9   
#define limitSwitch3 11  
#define limitSwitch4 10  


#define SERVO_PIN A0
#define BANDA_IN1 A2     
#define BANDA_IN2 A1     


AccelStepper stepper1(1, 12, 13); 
AccelStepper stepper2(1, 4, 7);   
AccelStepper stepper3(1, 2, 5);   
AccelStepper stepper4(1, 3, 6);   

Servo gripperServo;


const float L1_MM = 228.0;
const float L2_MM = 136.5;


const float theta1AngleToSteps = 44.444444;
const float theta2AngleToSteps = 35.555555;
const float phiAngleToSteps    = 10.0;
const float zDistanceToSteps   = 100.0;




const long DEPOSITO_T1_DEG  = 74;
const long DEPOSITO_T2_DEG  = 0;
const long DEPOSITO_PHI_DEG = 0;
const long DEPOSITO_Z_MM    = 173; 



const long Z_TRANSITO_MM    = 0;


const long HOME_T1_DEG      = 0;
const long HOME_T2_DEG      = 0;
const long HOME_PHI_DEG     = 0;
const long HOME_Z_MM        = 0;




const long GRIP_ABIERTO_DEG = 175;  
const long GRIP_CERRADO_DEG = 90;
const unsigned long ESPERA_SOLTAR_MS = 450;


const float VEL_RAPIDA_XY   = 3200.0; 
const float ACEL_RAPIDA_XY  = 1800.0;
const float VEL_RAPIDA_PHI  = 1600.0; 
const float ACEL_RAPIDA_PHI = 1200.0;
const float VEL_RAPIDA_Z    = 3200.0; 
const float ACEL_RAPIDA_Z   = 1800.0;




const long T1_MIN_DEG  = 0;
const long T1_MAX_DEG  = 175;
const long T2_MIN_DEG  = -150;
const long T2_MAX_DEG  = 0;
const long PHI_MIN_DEG = 0;
const long PHI_MAX_DEG = 160;
const long Z_MIN_MM    = 0;
const long Z_MAX_MM    = 175;


const float VEL_HOMING_EJE4 = -1300;
const float VEL_HOMING_EJE3 = -1200;
const float VEL_HOMING_EJE2 =  1100;
const float VEL_HOMING_EJE1 = -1500;
const unsigned long HOMING_TIMEOUT_MS = 15000;

long stepper1Position = 0, stepper2Position = 0, stepper3Position = 0, stepper4Position = 0;
bool reportarAlLlegar = false;


enum EstadoAuto : byte {
  AUTO_INACTIVO = 0,
  AUTO_DEP_SUBIR_Z,
  AUTO_DEP_MOVER_XY,
  AUTO_DEP_BAJAR_Z,
  AUTO_DEP_SOLTAR_ESPERA,
  AUTO_HOME_SUBIR_Z,
  AUTO_HOME_MOVER_XY
};

EstadoAuto estadoAuto = AUTO_INACTIVO;
bool cicloConSoltarYHome = false;
unsigned long tInicioEsperaGrip = 0;

char rxBuffer[100];

long ultimaVision[8];
bool visionEnCm = false;
bool visionRecibida = false;
byte rxIndex = 0;
bool descartarLinea = false;
long data[10];

const byte MAX_PUNTOS = 20;
long theta1Array[MAX_PUNTOS];
long theta2Array[MAX_PUNTOS];
long phiArray[MAX_PUNTOS];
long zArray[MAX_PUNTOS];
byte gripperArray[MAX_PUNTOS];
byte positionsCounter = 0;

void controlarBanda(int estado) {
  if (estado == 1) {
    digitalWrite(BANDA_IN1, HIGH);
    digitalWrite(BANDA_IN2, LOW);
  } else if (estado == 2) {
    digitalWrite(BANDA_IN1, LOW);
    digitalWrite(BANDA_IN2, HIGH);
  } else {
    digitalWrite(BANDA_IN1, LOW);
    digitalWrite(BANDA_IN2, LOW);
  }
}

void limitarConsignasArticulares() {
  data[2] = constrain(data[2], T1_MIN_DEG,  T1_MAX_DEG);
  data[3] = constrain(data[3], T2_MIN_DEG,  T2_MAX_DEG);
  data[4] = constrain(data[4], PHI_MIN_DEG, PHI_MAX_DEG);
  data[5] = constrain(data[5], Z_MIN_MM,    Z_MAX_MM);
  data[6] = constrain(data[6], 0L,          180L);
}

void reportarPosicionActual() {
  if (!homingValido) {
    Serial.println(F("[POS INVALIDA] Homing pendiente o fallido."));
    return;
  }
  float t1Deg  = stepper1.currentPosition() / theta1AngleToSteps;
  float t2Deg  = stepper2.currentPosition() / theta2AngleToSteps;
  float phiDeg = stepper3.currentPosition() / phiAngleToSteps;
  float zMm    = stepper4.currentPosition() / zDistanceToSteps;

  float t1Rad = t1Deg * DEG_TO_RAD;
  float t2Rad = t2Deg * DEG_TO_RAD;

  float px = L1_MM * cos(t1Rad) + L2_MM * cos(t1Rad + t2Rad);
  float py = L1_MM * sin(t1Rad) + L2_MM * sin(t1Rad + t2Rad);

  Serial.print(F("[POS] X="));    Serial.print(px, 2);
  Serial.print(F(",Y="));         Serial.print(py, 2);
  Serial.print(F(",Z="));         Serial.print(zMm, 2);
  Serial.print(F(",T1="));        Serial.print(t1Deg, 2);
  Serial.print(F(",T2="));        Serial.print(t2Deg, 2);
  Serial.print(F(",Phi="));       Serial.print(phiDeg, 2);
  Serial.print(F(",Grip="));      Serial.println(data[6]);
}


void lanzarMovimientoXYSincronizado(long t1Deg, long t2Deg, long phiDeg) {
  t1Deg  = constrain(t1Deg,  T1_MIN_DEG,  T1_MAX_DEG);
  t2Deg  = constrain(t2Deg,  T2_MIN_DEG,  T2_MAX_DEG);
  phiDeg = constrain(phiDeg, PHI_MIN_DEG, PHI_MAX_DEG);

  data[2] = t1Deg;
  data[3] = t2Deg;
  data[4] = phiDeg;

  long tgt1 = (long)(t1Deg  * theta1AngleToSteps);
  long tgt2 = (long)(t2Deg  * theta2AngleToSteps);
  long tgt3 = (long)(phiDeg * phiAngleToSteps);

  long d1 = labs(tgt1 - stepper1.currentPosition());
  long d2 = labs(tgt2 - stepper2.currentPosition());
  long d3 = labs(tgt3 - stepper3.currentPosition());

  float t1 = d1 / VEL_RAPIDA_XY;
  float t2 = d2 / VEL_RAPIDA_XY;
  float t3 = d3 / VEL_RAPIDA_PHI;

  float tMax = t1;
  if (t2 > tMax) tMax = t2;
  if (t3 > tMax) tMax = t3;

  float v1 = VEL_RAPIDA_XY,  a1 = ACEL_RAPIDA_XY;
  float v2 = VEL_RAPIDA_XY,  a2 = ACEL_RAPIDA_XY;
  float v3 = VEL_RAPIDA_PHI, a3 = ACEL_RAPIDA_PHI;

  
  if (tMax > 0.001f) {
    if (d1 > 0) {
      v1 = constrain(d1 / tMax, 300.0f, VEL_RAPIDA_XY);
      a1 = constrain(ACEL_RAPIDA_XY * (v1 / VEL_RAPIDA_XY), 300.0f, ACEL_RAPIDA_XY);
    }
    if (d2 > 0) {
      v2 = constrain(d2 / tMax, 300.0f, VEL_RAPIDA_XY);
      a2 = constrain(ACEL_RAPIDA_XY * (v2 / VEL_RAPIDA_XY), 300.0f, ACEL_RAPIDA_XY);
    }
    if (d3 > 0) {
      v3 = constrain(d3 / tMax, 300.0f, VEL_RAPIDA_PHI);
      a3 = constrain(ACEL_RAPIDA_PHI * (v3 / VEL_RAPIDA_PHI), 300.0f, ACEL_RAPIDA_PHI);
    }
  }

  stepper1.setMaxSpeed(v1); stepper1.setAcceleration(a1);
  stepper2.setMaxSpeed(v2); stepper2.setAcceleration(a2);
  stepper3.setMaxSpeed(v3); stepper3.setAcceleration(a3);

  stepper1Position = tgt1;
  stepper2Position = tgt2;
  stepper3Position = tgt3;

  stepper1.moveTo(stepper1Position);
  stepper2.moveTo(stepper2Position);
  stepper3.moveTo(stepper3Position);
}

void lanzarMovimientoZRapido(long zMm) {
  zMm = constrain(zMm, Z_MIN_MM, Z_MAX_MM);
  data[5] = zMm;
  stepper4.setMaxSpeed(VEL_RAPIDA_Z);
  stepper4.setAcceleration(ACEL_RAPIDA_Z);
  stepper4Position = (long)(zMm * zDistanceToSteps);
  stepper4.moveTo(stepper4Position);
}


void iniciarRutaDeposito(bool conSoltarYHome) {
  cicloConSoltarYHome = conSoltarYHome;
  reportarAlLlegar    = false;

  long zTransitoPasos = (long)(Z_TRANSITO_MM * zDistanceToSteps);
  long tgt1 = (long)(DEPOSITO_T1_DEG  * theta1AngleToSteps);
  long tgt2 = (long)(DEPOSITO_T2_DEG  * theta2AngleToSteps);
  long tgt3 = (long)(DEPOSITO_PHI_DEG * phiAngleToSteps);

  bool yaEnXY = (labs(stepper1.currentPosition() - tgt1) <= 2) &&
                (labs(stepper2.currentPosition() - tgt2) <= 2) &&
                (labs(stepper3.currentPosition() - tgt3) <= 2);

  if (yaEnXY) {
    
    lanzarMovimientoZRapido(DEPOSITO_Z_MM);
    estadoAuto = AUTO_DEP_BAJAR_Z;
    Serial.println(F("[AUTO] Ya sobre deposito -> bajando directo a Z=173 mm..."));
    return;
  }

  if (stepper4.currentPosition() > zTransitoPasos) {
    
    stepper1.moveTo(stepper1.currentPosition());
    stepper2.moveTo(stepper2.currentPosition());
    stepper3.moveTo(stepper3.currentPosition());
    lanzarMovimientoZRapido(Z_TRANSITO_MM);
    estadoAuto = AUTO_DEP_SUBIR_Z;
    Serial.println(F("[AUTO] Fase 1/3: despejando eje Z..."));
  } else {
    
    lanzarMovimientoXYSincronizado(DEPOSITO_T1_DEG, DEPOSITO_T2_DEG, DEPOSITO_PHI_DEG);
    estadoAuto = AUTO_DEP_MOVER_XY;
    Serial.println(F("[AUTO] Fase 2/3: traslado rapido sincronizado al deposito..."));
  }
}

void iniciarHomeAgil() {
  cicloConSoltarYHome = false;
  reportarAlLlegar    = false;

  long homeZPasos = (long)(HOME_Z_MM * zDistanceToSteps);
  if (stepper4.currentPosition() > homeZPasos) {
    stepper1.moveTo(stepper1.currentPosition());
    stepper2.moveTo(stepper2.currentPosition());
    stepper3.moveTo(stepper3.currentPosition());
    lanzarMovimientoZRapido(HOME_Z_MM);
    estadoAuto = AUTO_HOME_SUBIR_Z;
    Serial.println(F("[AUTO] Home Agil 1/2: subiendo eje Z..."));
  } else {
    lanzarMovimientoXYSincronizado(HOME_T1_DEG, HOME_T2_DEG, HOME_PHI_DEG);
    estadoAuto = AUTO_HOME_MOVER_XY;
    Serial.println(F("[AUTO] Home Agil 2/2: retornando a origen en paralelo..."));
  }
}

void actualizarMaquinaAutomatica() {
  switch (estadoAuto) {
    case AUTO_DEP_SUBIR_Z:
      if (stepper4.distanceToGo() == 0) {
        lanzarMovimientoXYSincronizado(DEPOSITO_T1_DEG, DEPOSITO_T2_DEG, DEPOSITO_PHI_DEG);
        estadoAuto = AUTO_DEP_MOVER_XY;
        Serial.println(F("[AUTO] Fase 2/3: traslado rapido sincronizado al deposito..."));
      }
      break;

    case AUTO_DEP_MOVER_XY:
      if (stepper1.distanceToGo() == 0 &&
          stepper2.distanceToGo() == 0 &&
          stepper3.distanceToGo() == 0) {
        lanzarMovimientoZRapido(DEPOSITO_Z_MM);
        estadoAuto = AUTO_DEP_BAJAR_Z;
        Serial.println(F("[AUTO] Fase 3/3: descendiendo a Z=173 mm..."));
      }
      break;

    case AUTO_DEP_BAJAR_Z:
      if (stepper4.distanceToGo() == 0) {
        if (cicloConSoltarYHome) {
          data[6] = GRIP_ABIERTO_DEG;
          gripperServo.write(data[6]);
          tInicioEsperaGrip = millis();
          estadoAuto = AUTO_DEP_SOLTAR_ESPERA;
          Serial.println(F("[AUTO] Deposito alcanzado -> abriendo gripper por completo..."));
          reportarPosicionActual();
        } else {
          estadoAuto = AUTO_INACTIVO;
          Serial.println(F("[AUTO OK] Set point de deposito alcanzado."));
          reportarPosicionActual();
        }
      }
      break;

    case AUTO_DEP_SOLTAR_ESPERA:
      if (millis() - tInicioEsperaGrip >= ESPERA_SOLTAR_MS) {
        iniciarHomeAgil();
      }
      break;

    case AUTO_HOME_SUBIR_Z:
      if (stepper4.distanceToGo() == 0) {
        lanzarMovimientoXYSincronizado(HOME_T1_DEG, HOME_T2_DEG, HOME_PHI_DEG);
        estadoAuto = AUTO_HOME_MOVER_XY;
        Serial.println(F("[AUTO] Home Agil 2/2: retornando a origen en paralelo..."));
      }
      break;

    case AUTO_HOME_MOVER_XY:
      if (stepper1.distanceToGo() == 0 &&
          stepper2.distanceToGo() == 0 &&
          stepper3.distanceToGo() == 0) {
        estadoAuto = AUTO_INACTIVO;
        Serial.println(F("[AUTO OK] Home Agil completado."));
        reportarPosicionActual();
      }
      break;

    default:
      break;
  }
}


bool numeroEstricto(const char* texto, long &valor) {
  if (!texto || !*texto) return false;
  const char* p = texto;
  if (*p == '-') ++p;
  if (!*p) return false;
  for (; *p; ++p) if (*p < '0' || *p > '9') return false;
  char* fin;
  errno = 0;
  valor = strtol(texto, &fin, 10);
  return errno == 0 && *fin == 0 && valor >= (-2147483647L - 1L) && valor <= 2147483647L;
}

byte leerEnteros(char* linea, long* valores, byte maxCampos) {
  byte n = 0;
  while (linea) {
    if (n >= maxCampos) return 0;
    char* coma = strchr(linea, ',');
    if (coma) *coma = 0;
    if (!numeroEstricto(linea, valores[n])) return 0;
    ++n;
    linea = coma ? coma + 1 : NULL;
  }
  return n;
}



bool atenderVision(char* linea) {
  char* coma = strchr(linea, ',');
  if (!coma) return false;
  *coma = 0;
  bool ping = strcmp(linea, "PING1") == 0;
  bool cm = strcmp(linea, "CM1") == 0;
  bool px = strcmp(linea, "VIS1") == 0;
  *coma = ',';
  if (!ping && !cm && !px) return false;
  long v[8];
  byte n = leerEnteros(coma + 1, v, 8);
  if (ping) {
    if (n == 1 && v[0] > 0) {
      Serial.print(F("PONG1,")); Serial.println(v[0]);
    } else Serial.println(F("ERR1,PING"));
    return true;
  }
  if (n != 8) { Serial.println(F("ERR1,FORMAT")); return true; }
  if (v[0] < 1 || v[1] < 0 || v[1] > 2 || v[6] < 1 || v[7] < 1 ||
      v[2] < 0 || v[3] < 0 || v[5] < 0 || v[5] > 1000 ||
      (cm ? (v[6] > 100000L || v[7] > 100000L || v[2] > v[6] || v[3] > v[7] || v[4] != -1)
          : (v[6] > 32767L || v[7] > 32767L || v[2] >= v[6]*10L || v[3] >= v[7]*10L || v[4] < -1 || v[4] >= 1800))) {
    Serial.println(F("ERR1,RANGE")); return true;
  }
  for (byte i=0; i<8; ++i) ultimaVision[i] = v[i];
  visionEnCm = cm;
  visionRecibida = true;
  if (cm) Serial.print(F("ACKCM1")); else Serial.print(F("ACK1"));
  for (byte i=0; i<8; ++i) { Serial.print(','); Serial.print(v[i]); }
  Serial.println();
  return true;
}

bool parsearTrama(char* linea) {
  long temp[10];
  byte campos = leerEnteros(linea, temp, 10);
  if (campos != 9 && campos != 10) return false;
  
  if (campos == 9) temp[9] = 0;
  if (temp[0] < 0 || temp[0] > 6 || temp[1] < 0 || temp[1] > 1 ||
      temp[7] < 100 || temp[7] > 6000 || temp[8] < 100 || temp[8] > 6000 ||
      temp[9] < 0 || temp[9] > 2) return false;
  if (MODO_SOLO_VISION) { Serial.println(F("[BLOQUEADO] Solo vision")); return false; }
  if (temp[0] != 3 && !homingValido) { Serial.println(F("[BLOQUEADO] Homing requerido")); return false; }
  if (temp[0] == 3 && (estadoAuto != AUTO_INACTIVO || stepper1.distanceToGo() ||
      stepper2.distanceToGo() || stepper3.distanceToGo() || stepper4.distanceToGo())) {
    Serial.println(F("[BLOQUEADO] Robot en movimiento")); return false;
  }
  for (byte i=0; i<10; ++i) data[i] = temp[i];
  limitarConsignasArticulares();
  return true;
}


bool atenderArticulaciones(char* linea) {
  bool referencia = strcmp(linea, "HOME1") == 0;
  if (!referencia && strncmp(linea, "JOINT1,", 7) != 0) return false;
  if (MODO_SOLO_VISION || estadoAuto != AUTO_INACTIVO ||
      stepper1.distanceToGo() || stepper2.distanceToGo() ||
      stepper3.distanceToGo() || stepper4.distanceToGo()) {
    Serial.println(F("ERR1,BLOQUEADO"));
    return true;
  }
  if (referencia) {
    homing();
    return true;
  }
  long q[2];
  if (!homingValido) {
    Serial.println(F("ERR1,HOMING"));
    return true;
  }
  if (leerEnteros(linea + 7, q, 2) != 2 ||
      q[0] < 100L*T1_MIN_DEG || q[0] > 100L*T1_MAX_DEG ||
      q[1] < 100L*T2_MIN_DEG || q[1] > 100L*T2_MAX_DEG) {
    Serial.println(F("ERR1,ARTICULACIONES"));
    return true;
  }
  stepper1.setMaxSpeed(200);
  stepper2.setMaxSpeed(200);
  stepper1.setAcceleration(200);
  stepper2.setAcceleration(200);
  stepper1.moveTo(lround(q[0] * theta1AngleToSteps / 100.0));
  stepper2.moveTo(lround(q[1] * theta2AngleToSteps / 100.0));
  reportarAlLlegar = true;
  Serial.println(F("ACKJOINT1"));
  return true;
}

bool revisarSerial() {
  
  byte presupuesto = 32;
  while (presupuesto-- && Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      rxBuffer[rxIndex] = 0;
      bool valida = false;
      if (descartarLinea) Serial.println(F("ERR1,LENGTH"));
      else if (rxIndex > 0) {
        if (strcmp(rxBuffer, "?") == 0) reportarPosicionActual();
        else if (!atenderArticulaciones(rxBuffer) && !atenderVision(rxBuffer)) valida = parsearTrama(rxBuffer);
      }
      rxIndex = 0;
      descartarLinea = false;
      if (valida) return true;
    } else if (!descartarLinea) {
      if (c < 32 || c > 126 || rxIndex >= sizeof(rxBuffer)-1) descartarLinea = true;
      else rxBuffer[rxIndex++] = c;
    }
  }
  return false;
}

bool buscarBotonEje(AccelStepper &motor, int pinSwitch, float velHoming, const char* nombre) {
  Serial.print(F("[HOMING] "));
  Serial.println(nombre);

  if (digitalRead(pinSwitch) == LOW) {
    motor.setSpeed(0);
    motor.setCurrentPosition(0);
    Serial.print(F("[HOMING OK] "));
    Serial.print(nombre);
    Serial.println(F(" ya en 0."));
    return true;
  }

  motor.setMaxSpeed(abs(velHoming));
  motor.setSpeed(velHoming);

  unsigned long t0 = millis();
  while (digitalRead(pinSwitch) == HIGH) {
    motor.runSpeed();
    if (millis() - t0 > HOMING_TIMEOUT_MS) {
      Serial.print(F("[TIMEOUT] Sin senal en "));
      Serial.println(nombre);
      motor.setSpeed(0);
      motor.setCurrentPosition(motor.currentPosition()); 
      motor.setMaxSpeed(4000);
      return false;
    }
  }

  motor.setSpeed(0);
  motor.setCurrentPosition(0);
  motor.setMaxSpeed(4000);
  delay(100);

  Serial.print(F("[HOMING OK] "));
  Serial.println(nombre);
  return true;
}

bool homing() {
  estadoAuto = AUTO_INACTIVO;
  reportarAlLlegar = false;
  homingValido = false;
  controlarBanda(0);
  data[9] = 0;
  digitalWrite(CNC_ENABLE_PIN, LOW);
  Serial.println(F("=== INICIANDO HOMING AUTOMATICO A 0 ==="));
  
  bool ok = buscarBotonEje(stepper4, limitSwitch4, VEL_HOMING_EJE4, "Eje 4 (Husillo/Y)") &&
            buscarBotonEje(stepper3, limitSwitch3, VEL_HOMING_EJE3, "Eje 3 (Muneca/X)") &&
            buscarBotonEje(stepper2, limitSwitch2, VEL_HOMING_EJE2, "Eje 2 (Codo/Z)") &&
            buscarBotonEje(stepper1, limitSwitch1, VEL_HOMING_EJE1, "Eje 1 (Base/A)");
  
  stepper1.setCurrentPosition(stepper1.currentPosition());
  stepper2.setCurrentPosition(stepper2.currentPosition());
  stepper3.setCurrentPosition(stepper3.currentPosition());
  stepper4.setCurrentPosition(stepper4.currentPosition());
  while (Serial.available() > 0) Serial.read();
  rxIndex = 0;
  descartarLinea = false;
  if (!ok) {
    
    
    Serial.println(F("[HOMING ERROR] Movimiento bloqueado. Revisar finales y repetir homing."));
    return false;
  }
  data[2] = data[3] = data[4] = data[5] = 0;
  homingValido = true;
  Serial.println(F("=== ARDUINO UNO LISTO EN 0 ==="));
  reportarPosicionActual();
  return true;
}

void aplicarConsignasManuales() {
  limitarConsignasArticulares();

  long vel  = max(200L, data[7]);
  long acel = max(200L, data[8]);

  stepper1.setMaxSpeed(vel);  stepper1.setAcceleration(acel);
  stepper2.setMaxSpeed(vel);  stepper2.setAcceleration(acel);
  stepper3.setMaxSpeed(vel);  stepper3.setAcceleration(acel);
  stepper4.setMaxSpeed(vel);  stepper4.setAcceleration(acel);

  stepper1Position = (long)(data[2] * theta1AngleToSteps);
  stepper2Position = (long)(data[3] * theta2AngleToSteps);
  stepper3Position = (long)(data[4] * phiAngleToSteps);
  stepper4Position = (long)(data[5] * zDistanceToSteps);

  stepper1.moveTo(stepper1Position);
  stepper2.moveTo(stepper2Position);
  stepper3.moveTo(stepper3Position);
  stepper4.moveTo(stepper4Position);

  reportarAlLlegar = true;
}

void setup() {
  Serial.begin(115200);
  digitalWrite(CNC_ENABLE_PIN, HIGH); 
  pinMode(CNC_ENABLE_PIN, OUTPUT); 

  pinMode(BANDA_IN1, OUTPUT);
  pinMode(BANDA_IN2, OUTPUT);
  controlarBanda(0);

  pinMode(limitSwitch1, INPUT_PULLUP);
  pinMode(limitSwitch2, INPUT_PULLUP);
  pinMode(limitSwitch3, INPUT_PULLUP);
  pinMode(limitSwitch4, INPUT_PULLUP);

  stepper1.setMaxSpeed(4000); stepper1.setAcceleration(2000);
  stepper2.setMaxSpeed(4000); stepper2.setAcceleration(2000);
  stepper3.setMaxSpeed(4000); stepper3.setAcceleration(2000);
  stepper4.setMaxSpeed(4000); stepper4.setAcceleration(2000);

  
  stepper4.setPinsInverted(true, false, false);

  data[0] = 0; data[1] = 0;
  data[2] = 0; data[3] = 0; data[4] = 0; data[5] = 0;
  data[6] = GRIP_ABIERTO_DEG;
  data[7] = 2000;
  data[8] = 1000;
  data[9] = 0;

  
  Serial.println(F("READY1"));
  if (MODO_SOLO_VISION) Serial.println(F("[MODO] SOLO VISION"));
  else Serial.println(F("[MODO] Esperando CMD 3 para homing"));
}

void loop() {
  if (revisarSerial()) {
    if (data[0] == 3) {
      data[0] = 0;
      if (homing()) {
        
        gripperServo.write(data[6]);
        if (!gripperServo.attached()) gripperServo.attach(SERVO_PIN, 600, 2500);
        aplicarConsignasManuales();
        reportarAlLlegar = false;
      }
    } else {
      controlarBanda(data[9]);
      if (data[0] == 4) {
        
        data[0] = 0;
        iniciarRutaDeposito(false);
      } else if (data[0] == 5) {
        
        data[0] = 0;
        iniciarRutaDeposito(true);
      } else if (data[0] == 6) {
        
        data[0] = 0;
        iniciarHomeAgil();
      } else {
        
        estadoAuto = AUTO_INACTIVO;
        gripperServo.write(data[6]);

        if (data[0] == 1 && positionsCounter < MAX_PUNTOS) {
          limitarConsignasArticulares();
          theta1Array[positionsCounter]  = (long)(data[2] * theta1AngleToSteps);
          theta2Array[positionsCounter]  = (long)(data[3] * theta2AngleToSteps);
          phiArray[positionsCounter]     = (long)(data[4] * phiAngleToSteps);
          zArray[positionsCounter]       = (long)(data[5] * zDistanceToSteps);
          gripperArray[positionsCounter] = (byte)data[6];
          positionsCounter++;
        } else if (data[0] == 2) {
          positionsCounter = 0;
        }

        aplicarConsignasManuales();
      }
    }
  }

  if (!homingValido || MODO_SOLO_VISION) return;

  if (estadoAuto != AUTO_INACTIVO) {
    actualizarMaquinaAutomatica();
  }

  stepper1.run();
  stepper2.run();
  stepper3.run();
  stepper4.run();

  if (reportarAlLlegar && estadoAuto == AUTO_INACTIVO &&
      stepper1.distanceToGo() == 0 &&
      stepper2.distanceToGo() == 0 &&
      stepper3.distanceToGo() == 0 &&
      stepper4.distanceToGo() == 0) {
    reportarAlLlegar = false;
    reportarPosicionActual();
  }
}