#!/bin/sh
# Builds the password file from environment variables, so that no credentials are
# stored in the repository, then starts the broker.
set -e
mosquitto_passwd -b -c /mosquitto/passwd "$MQTT_USERNAME" "$MQTT_PASSWORD"
chown mosquitto:mosquitto /mosquitto/passwd
chmod 600 /mosquitto/passwd
exec mosquitto -c /mosquitto/config/mosquitto.conf
