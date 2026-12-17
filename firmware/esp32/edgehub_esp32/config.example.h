// Copy this file to config.h and fill in your values. config.h is git-ignored, so
// your Wi-Fi password never ends up in the repository.
#pragma once

#define WIFI_SSID "your-wifi-name"
#define WIFI_PASSWORD "your-wifi-password"

// The IP address of the computer running Docker Compose, not "localhost".
#define MQTT_HOST "192.168.1.50"
#define MQTT_PORT 1883
#define MQTT_USERNAME "edgehub"
#define MQTT_PASSWORD "edgehub"

// Must match a device you registered in the dashboard.
#define DEVICE_ID "esp32-lab"

#define DHT_PIN 4
#define PUBLISH_INTERVAL_MS 3000
