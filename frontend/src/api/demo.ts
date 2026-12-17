// A stand-in for the backend, used by the hosted demo.
//
// Vercel hosts static files and short-lived functions. It cannot run an MQTT broker
// or a process that listens to one all day, so the demo invents its readings here,
// in the browser. The interface is the same as client.ts, so the rest of the app
// does not know the difference.

import type { Api, Device, History, NewDevice, Range, Reading, Summary } from "./types";

const SECOND = 1000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const INTERVAL = 3 * SECOND;

const WINDOWS: Record<Range, { duration: number; bucket: number }> = {
  "15m": { duration: 15 * MINUTE, bucket: 10 * SECOND },
  "1h": { duration: HOUR, bucket: 30 * SECOND },
  "24h": { duration: 24 * HOUR, bucket: 10 * MINUTE },
  "7d": { duration: 7 * 24 * HOUR, bucket: HOUR },
};

interface DemoDevice extends NewDevice {
  createdAt: number;
  seed: number;
  temperature: number;
  humidity: number;
  swing: number;
}

const week = Date.now() - 8 * 24 * HOUR;
const devices: DemoDevice[] = [
  { device_id: "assembly-line", name: "Assembly line", location: "Building B", temperature: 24.5, humidity: 48, swing: 2.2, seed: 1, createdAt: week },
  { device_id: "cold-storage", name: "Cold storage", location: "Building A", temperature: 4, humidity: 62, swing: 0.4, seed: 2, createdAt: week },
  { device_id: "loading-dock", name: "Loading dock", location: "Building C", temperature: 14, humidity: 68, swing: 4.5, seed: 3, createdAt: week },
  { device_id: "paint-shop", name: "Paint shop", location: "Building B", temperature: 27, humidity: 55, swing: 1.6, seed: 4, createdAt: week },
  { device_id: "server-room", name: "Server room", location: "Building A", temperature: 21.5, humidity: 42, swing: 0.6, seed: 5, createdAt: week },
];

/** Repeatable noise between -1 and 1, so the same moment always gives the same value. */
function noise(x: number): number {
  const value = Math.sin(x * 127.1) * 43758.5453;
  return (value - Math.floor(value)) * 2 - 1;
}

/** The loading dock loses its signal for three minutes out of every twelve. */
function isSilent(device: DemoDevice, time: number): boolean {
  if (time < device.createdAt) return true;
  return device.device_id === "loading-dock" && time % (12 * MINUTE) < 3 * MINUTE;
}

function sample(device: DemoDevice, time: number) {
  const { seed } = device;
  const daily = Math.cos(((time / HOUR - 15) / 24) * 2 * Math.PI);
  const drift =
    Math.sin(time / (47 * MINUTE) + seed * 3) * 0.35 +
    Math.sin(time / (11 * MINUTE) + seed * 7) * 0.18 +
    Math.sin(time / (2.3 * MINUTE) + seed) * 0.07 +
    noise(Math.floor(time / INTERVAL) + seed * 1000) * 0.05;
  const temperature = device.temperature + device.swing * daily + drift;
  const humidity =
    device.humidity - 1.8 * (temperature - device.temperature) + noise(time / INTERVAL + seed) * 0.3;
  return { temperature: round(temperature), humidity: round(humidity) };
}

const round = (value: number) => Math.round(value * 100) / 100;
const average = (values: number[]) => round(values.reduce((a, b) => a + b, 0) / values.length);

function recentReadings(device: DemoDevice, limit: number): Reading[] {
  const readings: Reading[] = [];
  let time = Math.floor(Date.now() / INTERVAL) * INTERVAL;
  for (let step = 0; readings.length < limit && step < 500; step++, time -= INTERVAL) {
    if (!isSilent(device, time)) {
      readings.push({ ...sample(device, time), recorded_at: new Date(time).toISOString() });
    }
  }
  return readings;
}

function toDevice(device: DemoDevice): Device {
  const latest = recentReadings(device, 1)[0] ?? null;
  return {
    device_id: device.device_id,
    name: device.name,
    location: device.location,
    created_at: new Date(device.createdAt).toISOString(),
    last_seen_at: latest?.recorded_at ?? null,
    is_online: latest !== null && Date.now() - Date.parse(latest.recorded_at) < 15 * SECOND,
    latest_reading: latest,
  };
}

function find(deviceId: string): DemoDevice {
  const device = devices.find((item) => item.device_id === deviceId);
  if (!device) throw new Error(`Device '${deviceId}' was not found.`);
  return device;
}

function summarise(values: number[]): Summary | null {
  if (values.length === 0) return null;
  return { min: Math.min(...values), avg: average(values), max: Math.max(...values) };
}

function buildHistory(device: DemoDevice, range: Range): History {
  const { duration, bucket } = WINDOWS[range];
  const end = Date.now();
  const start = end - duration;
  const points: History["points"] = [];
  for (let time = Math.ceil(start / bucket) * bucket; time <= end; time += bucket) {
    const samples = [0, 0.25, 0.5, 0.75]
      .map((part) => time + part * bucket)
      .filter((moment) => moment <= end && !isSilent(device, moment))
      .map((moment) => sample(device, moment));
    if (samples.length > 0) {
      points.push({
        time: new Date(time).toISOString(),
        temperature: average(samples.map((item) => item.temperature)),
        humidity: average(samples.map((item) => item.humidity)),
      });
    }
  }
  return {
    range,
    start: new Date(start).toISOString(),
    end: new Date(end).toISOString(),
    bucket_seconds: bucket / SECOND,
    points,
    temperature: summarise(points.map((point) => point.temperature)),
    humidity: summarise(points.map((point) => point.humidity)),
  };
}

export const demo: Api = {
  async listDevices() {
    return devices.map(toDevice).sort((a, b) => a.name.localeCompare(b.name));
  },
  async trends() {
    const result: Record<string, number[]> = {};
    for (const device of devices) {
      const values: number[] = [];
      for (let minutesAgo = 60; minutesAgo >= 0; minutesAgo--) {
        const time = Date.now() - minutesAgo * MINUTE;
        if (!isSilent(device, time)) values.push(sample(device, time).temperature);
      }
      result[device.device_id] = values;
    }
    return result;
  },
  async history(deviceId, range) {
    return buildHistory(find(deviceId), range);
  },
  async readings(deviceId, limit) {
    return recentReadings(find(deviceId), limit);
  },
  async createDevice(device) {
    if (devices.some((item) => item.device_id === device.device_id)) {
      throw new Error(`Device '${device.device_id}' is already registered.`);
    }
    const created: DemoDevice = {
      ...device,
      // Starts sending a few seconds from now, as if someone just plugged it in.
      createdAt: Date.now() + 8 * SECOND,
      seed: devices.length + 10,
      temperature: 21,
      humidity: 45,
      swing: 1,
    };
    devices.push(created);
    return toDevice(created);
  },
  async updateDevice(deviceId, changes) {
    return toDevice(Object.assign(find(deviceId), changes));
  },
  async deleteDevice(deviceId) {
    devices.splice(devices.indexOf(find(deviceId)), 1);
  },
};
