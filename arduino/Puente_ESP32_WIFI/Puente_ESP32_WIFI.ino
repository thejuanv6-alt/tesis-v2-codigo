#include <Arduino.h>
#include <WiFi.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>

constexpr char SSID[] = "TU_RED_WIFI";
constexpr char PASSWORD[] = "CAMBIA_ESTA_CLAVE";
constexpr uint16_t TCP_PORT = 4210;
constexpr int UART_TX_PIN = 17;  
constexpr int UART_RX_PIN = 16;  
constexpr unsigned long BAUD = 115200;

WiFiServer server(TCP_PORT);
WiFiClient client;
HardwareSerial arduinoUart(1);
char line[100];
size_t used = 0;
bool invalidLine = false;
bool serverReady = false;

bool parseNumber(const char *token, long &value) {
  const char *digit = token;
  if (*digit == '-') ++digit;
  if (!*digit) return false;
  for (; *digit; ++digit) {
    if (*digit < '0' || *digit > '9') return false;
  }
  char *end;
  errno = 0;
  value = strtol(token, &end, 10);
  return errno == 0 && *end == '\0';
}

bool validDetection(const char *fields) {
  char copy[sizeof(line)];
  strcpy(copy, fields);
  char *field = copy;
  long v[8];
  for (size_t i = 0; i < 8; ++i) {
    char *comma = strchr(field, ',');
    if ((comma != nullptr) != (i < 7)) return false;
    if (comma) *comma = '\0';
    if (!parseNumber(field, v[i])) return false;
    if (comma) field = comma + 1;
  }
  const long seq = v[0], classId = v[1], x = v[2], y = v[3];
  const long angle = v[4], confidence = v[5], width = v[6], height = v[7];
  return seq > 0 && classId >= 0 && classId <= 2 &&
         width > 0 && width <= 32767 && height > 0 && height <= 32767 &&
         x >= 0 && x < width * 10L && y >= 0 && y < height * 10L &&
         angle >= -1 && angle < 1800 && confidence >= 0 && confidence <= 1000;
}

void handleLine() {
  if (strncmp(line, "PING1,", 6) == 0) {
    long seq;
    if (parseNumber(line + 6, seq) && seq > 0) {
      client.printf("PONG1,%ld\n", seq);
    } else {
      client.println("ERR1,PING");
    }
    return;
  }
  bool motion = strcmp(line, "HOME1") == 0;
  if (strncmp(line, "JOINT1,", 7) == 0) {
    char *comma = strchr(line + 7, ',');
    long q1, q2;
    if (comma) {
      *comma = '\0';
      motion = parseNumber(line + 7, q1) && parseNumber(comma + 1, q2) &&
               q1 >= 0 && q1 <= 17500 && q2 >= -15000 && q2 <= 0;
      *comma = ',';
    }
  }
  if (!motion && (strncmp(line, "VIS1,", 5) != 0 || !validDetection(line + 5))) {
    client.println("ERR1,VIS1");
    return;
  }

  Serial.printf("RX WIFI %s\n", line);
  if (arduinoUart.print(line) != used || arduinoUart.write('\n') != 1) {
    Serial.println("ERROR UART");
    client.println("ERR1,UART");
    return;
  }
  arduinoUart.flush();
  Serial.printf("TX UART GPIO%d %s\n", UART_TX_PIN, line);
  if (motion) client.printf("FWDCMD1,%s\n", line);
  else client.printf("FWD1,%s\n", line + 5);
}

void setup() {
  Serial.begin(BAUD);
  arduinoUart.begin(BAUD, SERIAL_8N1, UART_RX_PIN, UART_TX_PIN);
  if (!WiFi.softAP(SSID, PASSWORD)) {
    Serial.println("ERROR WIFI: no se pudo iniciar el punto de acceso");
    return;
  }
  server.begin();
  serverReady = true;
  Serial.printf("LISTO WIFI %s %s:%u | UART TX GPIO%d a %lu baud\n",
                SSID, WiFi.softAPIP().toString().c_str(), TCP_PORT, UART_TX_PIN, BAUD);
}

void loop() {
  if (!serverReady) {
    delay(100);
    return;
  }
  if (!client.connected() && !client.available()) {
    client.stop();
    client = server.accept();
    used = 0;
    invalidLine = false;
  }
  while (client.available()) {
    int ch = client.read();
    if (ch < 0) break;
    if (ch == '\n') {
      if (invalidLine) {
        client.println("ERR1,FORMAT");
      } else if (used) {
        line[used] = '\0';
        handleLine();
      }
      used = 0;
      invalidLine = false;
    } else if (!invalidLine) {
      if (ch < 32 || ch > 126 || used == sizeof(line) - 1) {
        invalidLine = true;
      } else {
        line[used++] = static_cast<char>(ch);
      }
    }
  }
  delay(1);
}
