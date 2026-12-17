// EdgeHub firmware for an ESP32 with a DHT22 temperature and humidity sensor.
//
// It uses the same topics and messages as simulator.py, so the backend cannot tell
// a real device from a simulated one.
//
// Libraries (Arduino Library Manager):
//   "PubSubClient" by Nick O'Leary
//   "DHT sensor library" by Adafruit

#include <DHT.h>
#include <PubSubClient.h>
#include <WiFi.h>

#include "config.h"

const char* TELEMETRY_TOPIC = "edgehub/devices/" DEVICE_ID "/telemetry";
const char* STATUS_TOPIC = "edgehub/devices/" DEVICE_ID "/status";

DHT dht(DHT_PIN, DHT22);
WiFiClient network;
PubSubClient mqtt(network);
unsigned long lastPublish = 0;

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connecting to Wi-Fi");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(" connected");
}

void connectMqtt() {
  while (!mqtt.connected()) {
    connectWifi();
    // The last four arguments are the last will: topic, QoS, retained, message.
    if (mqtt.connect(DEVICE_ID, MQTT_USERNAME, MQTT_PASSWORD,
                     STATUS_TOPIC, 1, true, "offline")) {
      mqtt.publish(STATUS_TOPIC, "online", true);
      Serial.println("Connected to MQTT broker");
    } else {
      Serial.printf("MQTT connection failed (code %d), retrying\n", mqtt.state());
      delay(3000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  dht.begin();
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
}

void loop() {
  connectMqtt();
  mqtt.loop();  // keeps the connection alive

  if (millis() - lastPublish < PUBLISH_INTERVAL_MS) return;
  lastPublish = millis();

  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();
  if (isnan(temperature) || isnan(humidity)) {
    Serial.println("Could not read the DHT22, check the wiring");
    return;
  }

  // No timestamp: the ESP32 has no clock by default, so the backend uses the time
  // the message arrives.
  char payload[64];
  snprintf(payload, sizeof(payload), "{\"temperature\":%.2f,\"humidity\":%.2f}",
           temperature, humidity);
  mqtt.publish(TELEMETRY_TOPIC, payload);
  Serial.println(payload);
}
