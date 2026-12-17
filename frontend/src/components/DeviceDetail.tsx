import { useState } from "react";
import { api, type Device, type Range } from "../api";
import { formatAgo, formatDate, formatTimeWithSeconds, formatValue } from "../format";
import { usePolling } from "../hooks/usePolling";
import { DeleteDialog } from "./DeleteDialog";
import { DeviceForm } from "./DeviceForm";
import { Metric } from "./Metric";

const RANGES: { value: Range; label: string }[] = [
  { value: "15m", label: "15 min" },
  { value: "1h", label: "1 hour" },
  { value: "24h", label: "24 hours" },
  { value: "7d", label: "7 days" },
];

interface Props {
  device: Device;
  onBack: () => void;
  onChanged: () => Promise<void>;
  onDeleted: () => Promise<void>;
}

export function DeviceDetail({ device, onBack, onChanged, onDeleted }: Props) {
  const id = device.device_id;
  const [range, setRange] = useState<Range>("1h");
  const [dialog, setDialog] = useState<"edit" | "delete" | null>(null);
  // Shared by both charts: pointing at one moment shows temperature and humidity.
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  const history = usePolling(`history/${id}/${range}`, () => api.history(id, range), 5000);
  const readings = usePolling(`readings/${id}`, () => api.readings(id, 10), 3000);
  const latest = device.latest_reading;

  return (
    <article className="device">
      <header className="device-header">
        <button className="back" onClick={onBack}>
          <svg width="10" height="16" viewBox="0 0 10 16" aria-hidden>
            <path d="M8 2L2 8l6 6" />
          </svg>
          Devices
        </button>
        <div>
          <h1>{device.name}</h1>
          <p className="secondary">
            <span className="status-dot" data-online={device.is_online} />
            {describeStatus(device)}
          </p>
        </div>
        <div className="actions">
          <button className="button" onClick={() => setDialog("edit")}>
            Edit
          </button>
          <button className="button" onClick={() => setDialog("delete")}>
            Delete
          </button>
        </div>
      </header>

      {latest ? (
        <>
          <fieldset className="segmented">
            <legend className="visually-hidden">Time range</legend>
            {RANGES.map(({ value, label }) => (
              <label key={value}>
                <input
                  type="radio"
                  name="range"
                  checked={range === value}
                  onChange={() => {
                    setActiveIndex(null);
                    setRange(value);
                  }}
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>

          <Metric
            metric="temperature"
            label="Temperature"
            unit="°C"
            current={latest.temperature}
            history={history.data}
            range={range}
            minSpan={2}
            height={250}
            isLive={device.is_online}
            activeIndex={activeIndex}
            onActiveChange={setActiveIndex}
          />
          <Metric
            metric="humidity"
            label="Humidity"
            unit="%"
            current={latest.humidity}
            history={history.data}
            range={range}
            minSpan={6}
            height={190}
            isLive={device.is_online}
            activeIndex={activeIndex}
            onActiveChange={setActiveIndex}
          />
        </>
      ) : (
        <section className="waiting">
          <h2>Waiting for the first reading</h2>
          <p>Have the device publish this message to the MQTT broker:</p>
          <dl>
            <dt>Topic</dt>
            <dd>
              <code>edgehub/devices/{id}/telemetry</code>
            </dd>
            <dt>Message</dt>
            <dd>
              <code>{'{"temperature": 21.5, "humidity": 45}'}</code>
            </dd>
          </dl>
        </section>
      )}

      <div className="columns">
        {latest && (
          <section>
            <h2>Latest readings</h2>
            <table>
              <thead>
                <tr>
                  <th scope="col">Time</th>
                  <th scope="col">Temperature</th>
                  <th scope="col">Humidity</th>
                </tr>
              </thead>
              <tbody>
                {readings.data?.map((reading) => (
                  <tr key={reading.recorded_at}>
                    <td>{formatTimeWithSeconds(reading.recorded_at)}</td>
                    <td>{formatValue(reading.temperature)} °C</td>
                    <td>{formatValue(reading.humidity)} %</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
        <section>
          <h2>About this device</h2>
          <dl className="facts">
            <dt>Device ID</dt>
            <dd>{id}</dd>
            <dt>Location</dt>
            <dd>{device.location ?? "Not set"}</dd>
            <dt>Added</dt>
            <dd>{formatDate(device.created_at)}</dd>
            <dt>MQTT topic</dt>
            <dd>edgehub/devices/{id}/telemetry</dd>
          </dl>
        </section>
      </div>

      {dialog === "edit" && (
        <DeviceForm
          device={device}
          onClose={() => setDialog(null)}
          onSaved={async () => {
            await onChanged();
            setDialog(null);
          }}
        />
      )}
      {dialog === "delete" && (
        <DeleteDialog device={device} onClose={() => setDialog(null)} onDeleted={onDeleted} />
      )}
    </article>
  );
}

function describeStatus({ is_online, last_seen_at }: Device): string {
  if (!last_seen_at) return "Never connected";
  return `${is_online ? "Online, updated" : "Offline, last seen"} ${formatAgo(last_seen_at)}`;
}
