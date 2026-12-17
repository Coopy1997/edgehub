// These types mirror the Pydantic schemas in backend/app/schemas.py.

export interface Reading {
  temperature: number;
  humidity: number;
  recorded_at: string;
}

export interface Device {
  device_id: string;
  name: string;
  location: string | null;
  is_online: boolean;
  last_seen_at: string | null;
  created_at: string;
  latest_reading: Reading | null;
}

export interface NewDevice {
  device_id: string;
  name: string;
  location: string | null;
}

export type Range = "15m" | "1h" | "24h" | "7d";

export interface Summary {
  min: number;
  avg: number;
  max: number;
}

export interface History {
  range: Range;
  start: string;
  end: string;
  bucket_seconds: number;
  points: { time: string; temperature: number; humidity: number }[];
  temperature: Summary | null;
  humidity: Summary | null;
}

/** Implemented twice: client.ts calls the real backend, demo.ts invents data. */
export interface Api {
  listDevices(): Promise<Device[]>;
  trends(): Promise<Record<string, number[]>>;
  history(deviceId: string, range: Range): Promise<History>;
  readings(deviceId: string, limit: number): Promise<Reading[]>;
  createDevice(device: NewDevice): Promise<Device>;
  updateDevice(deviceId: string, changes: Omit<NewDevice, "device_id">): Promise<Device>;
  deleteDevice(deviceId: string): Promise<void>;
}
