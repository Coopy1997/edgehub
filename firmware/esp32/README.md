# Optional: connect a real ESP32

The project works fully without hardware. If you have an ESP32 and a DHT22 sensor, this firmware
makes it appear in the dashboard next to the simulated devices.

> This sketch has not been tested on physical hardware yet.

## Wiring

| DHT22 pin | ESP32 pin |
|---|---|
| VCC | 3V3 |
| DATA | GPIO 4, with a 10 kΩ resistor to 3V3 (most breakout boards include it) |
| GND | GND |

## Steps

1. In the project's `.env`, set `MQTT_BIND=0.0.0.0` and choose your own `MQTT_PASSWORD`. Then run
   `docker compose up -d`. This opens the broker to your local network, so only do it on a network
   you trust.
2. In the dashboard, add a device with the ID `esp32-lab`.
3. Copy `config.example.h` to `config.h` and fill in your Wi-Fi, your computer's IP address and the
   MQTT password.
4. In the Arduino IDE, install the **PubSubClient** and **DHT sensor library** libraries, open
   `edgehub_esp32.ino`, select your board and upload.
5. Open the Serial Monitor at 115200 baud to watch it connect.

## Difference from the simulator

PubSubClient can only publish with QoS 0 ("at most once"), so a reading can be lost if the network
drops at the wrong moment. That is acceptable here, because the next reading follows 3 seconds later.
