#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

const char *WIFI_SSID = "TU_WIFI_AQUI";
const char *WIFI_PASSWORD = "TU_PASSWORD_AQUI";
const char *SERVER_BASE_URL = "http://192.168.1.100:8000";

const char *DEVICE_ID = "sorter-pilot-01";

const int PIN_FAULT_BUTTON = 15;
const int PIN_STATUS_LED = 2;
const int PIN_RESET_RELAY = 4;
const int PIN_PHOTOCELL = 18;
const int PIN_PIR = 19;
const int PIN_BUZZER = 21;

const unsigned long TELEMETRY_INTERVAL_MS = 3000;
const unsigned long RESET_PULSE_MS = 2000;
const unsigned long PHOTOCELL_DEBOUNCE_MS = 100;

unsigned long lastTelemetryAt = 0;
unsigned long lastPhotocellEventAt = 0;
bool lastPhotocellState = HIGH;
int itemCount = 0;

void connectWiFi() {
  Serial.print("Conectando a WiFi");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("Conectado, IP: ");
  Serial.println(WiFi.localIP());
}

bool readFault() {
  return digitalRead(PIN_FAULT_BUTTON) == LOW;
}

void checkPhotocell() {
  bool state = digitalRead(PIN_PHOTOCELL);
  unsigned long now = millis();

  if (lastPhotocellState == HIGH && state == LOW &&
      (now - lastPhotocellEventAt) > PHOTOCELL_DEBOUNCE_MS) {
    itemCount++;
    lastPhotocellEventAt = now;
    Serial.print("[FOTOCELDA] Paquete detectado, total acumulado: ");
    Serial.println(itemCount);
  }
  lastPhotocellState = state;
}

bool areaIsClear() {
  return digitalRead(PIN_PIR) == LOW;
}

void soundResetWarning() {
  Serial.println("[SEGURIDAD] Sonando alarma de advertencia antes del reset...");
  for (int i = 0; i < 3; i++) {
    digitalWrite(PIN_BUZZER, HIGH);
    delay(200);
    digitalWrite(PIN_BUZZER, LOW);
    delay(200);
  }
}

void executeResetPulse() {
  Serial.println("[COMANDO] Ejecutando reset simulado...");
  digitalWrite(PIN_RESET_RELAY, HIGH);
  delay(RESET_PULSE_MS);
  digitalWrite(PIN_RESET_RELAY, LOW);
  Serial.println("[COMANDO] Reset completado.");
}

void ackCommand(const char *command, const char *status) {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  http.begin(String(SERVER_BASE_URL) + "/api/commands/ack");
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<128> doc;
  doc["device_id"] = DEVICE_ID;
  doc["command"] = command;
  doc["status"] = status;
  String body;
  serializeJson(doc, body);

  int code = http.POST(body);
  Serial.print("ACK status code: ");
  Serial.println(code);
  http.end();
}

void sendTelemetryAndCheckCommand() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi desconectado, reintentando...");
    connectWiFi();
    return;
  }

  bool fault = readFault();
  bool motorRunning = !fault;
  digitalWrite(PIN_STATUS_LED, motorRunning ? HIGH : LOW);

  StaticJsonDocument<192> doc;
  doc["device_id"] = DEVICE_ID;
  doc["motor_running"] = motorRunning;
  doc["fault"] = fault;
  doc["item_count"] = itemCount;
  String body;
  serializeJson(doc, body);
  itemCount = 0;

  HTTPClient http;
  http.begin(String(SERVER_BASE_URL) + "/api/telemetry");
  http.addHeader("Content-Type", "application/json");
  int code = http.POST(body);

  if (code == 200) {
    String response = http.getString();
    StaticJsonDocument<128> respDoc;
    DeserializationError err = deserializeJson(respDoc, response);

    if (!err && !respDoc["command"].isNull()) {
      const char *command = respDoc["command"];
      if (strcmp(command, "reset") == 0) {
        if (!areaIsClear()) {
          Serial.println("[SEGURIDAD] Area no despejada (PIR detecto movimiento). Reset pospuesto.");
        } else {
          soundResetWarning();
          if (areaIsClear()) {
            executeResetPulse();
            ackCommand("reset", "done");
          } else {
            Serial.println("[SEGURIDAD] Alguien entro al area durante el aviso. Reset cancelado, se reintentara.");
          }
        }
      }
    }
  } else {
    Serial.print("Error al mandar telemetria, codigo: ");
    Serial.println(code);
  }

  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_FAULT_BUTTON, INPUT_PULLUP);
  pinMode(PIN_STATUS_LED, OUTPUT);
  pinMode(PIN_RESET_RELAY, OUTPUT);
  pinMode(PIN_PHOTOCELL, INPUT);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_RESET_RELAY, LOW);
  digitalWrite(PIN_BUZZER, LOW);
  lastPhotocellState = digitalRead(PIN_PHOTOCELL);

  connectWiFi();
}

void loop() {
  checkPhotocell();

  unsigned long now = millis();
  if (now - lastTelemetryAt >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryAt = now;
    sendTelemetryAndCheckCommand();
  }
}
