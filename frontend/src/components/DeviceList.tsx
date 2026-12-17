import type { Device } from "../api";
import { formatValue } from "../format";
import { Sparkline } from "./Sparkline";

interface Props {
  devices: Device[] | undefined;
  trends: Record<string, number[]>;
  selectedId: string | undefined;
  onSelect: (deviceId: string) => void;
  onAdd: () => void;
}

export function DeviceList({ devices, trends, selectedId, onSelect, onAdd }: Props) {
  const online = devices?.filter((device) => device.is_online).length ?? 0;

  return (
    <nav className="sidebar" aria-label="Devices">
      <header className="sidebar-header">
        <div>
          <p className="brand">EdgeHub</p>
          <p className="secondary">
            {devices ? `${online} of ${devices.length} online` : "Connecting"}
          </p>
        </div>
        <button className="icon-button" onClick={onAdd} aria-label="Add device" title="Add device">
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden>
            <path d="M8 2v12M2 8h12" />
          </svg>
        </button>
      </header>

      <ul className="device-list">
        {devices?.map((device) => (
          <li key={device.device_id}>
            <button
              className="device-row"
              data-online={device.is_online}
              aria-current={device.device_id === selectedId ? "true" : undefined}
              onClick={() => onSelect(device.device_id)}
            >
              <span className="device-name">
                <span>{device.name}</span>
                <span className="secondary">{device.location ?? device.device_id}</span>
              </span>
              <Sparkline values={trends[device.device_id] ?? []} />
              <span className="device-value">
                <span>
                  {device.latest_reading
                    ? `${formatValue(device.latest_reading.temperature)}°`
                    : "–"}
                </span>
                <span className="status">{device.is_online ? "Online" : "Offline"}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
