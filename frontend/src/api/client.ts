import type { Api } from "./types";

// Empty by default: requests go to the same origin that served the page.
const BASE = `${import.meta.env.VITE_API_URL ?? ""}/api/v1`;

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(BASE + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.status === 204 ? (undefined as T) : response.json();
}

/** FastAPI sends {detail: "text"}, or {detail: [{loc, msg}]} for validation errors. */
async function readError(response: Response): Promise<string> {
  const body = await response.json().catch(() => null);
  if (typeof body?.detail === "string") return `${body.detail}.`;
  if (Array.isArray(body?.detail)) {
    return body.detail
      .map((error: { loc: string[]; msg: string }) => `${error.loc.at(-1)}: ${error.msg}`)
      .join(". ");
  }
  return `The server answered with an error (${response.status}).`;
}

const path = (deviceId: string) => `/devices/${encodeURIComponent(deviceId)}`;

export const client: Api = {
  listDevices: () => request("/devices"),
  trends: () => request("/trends"),
  history: (id, range) => request(`${path(id)}/history?range=${range}`),
  readings: (id, limit) => request(`${path(id)}/readings?limit=${limit}`),
  createDevice: (device) => request("/devices", "POST", device),
  updateDevice: (id, changes) => request(path(id), "PATCH", changes),
  deleteDevice: (id) => request(path(id), "DELETE"),
};
