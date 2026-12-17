import { useState } from "react";
import { api, isDemo, type Device } from "./api";
import { DeviceDetail } from "./components/DeviceDetail";
import { DeviceForm } from "./components/DeviceForm";
import { DeviceList } from "./components/DeviceList";
import { usePolling } from "./hooks/usePolling";
import { useSelectedDevice } from "./hooks/useSelectedDevice";

export function App() {
  const devices = usePolling("devices", api.listDevices, 2000);
  const trends = usePolling("trends", api.trends, 30_000);
  const [selectedId, select] = useSelectedDevice();
  const [isAdding, setIsAdding] = useState(false);

  // On a wide screen something should always be open. On a phone the list comes
  // first, and CSS hides this default selection.
  const selected =
    devices.data?.find((device) => device.device_id === selectedId) ?? devices.data?.[0];

  async function handleSaved(device: Device) {
    setIsAdding(false);
    await devices.refresh();
    select(device.device_id);
  }

  return (
    <div className="app" data-view={selectedId ? "detail" : "list"}>
      <DeviceList
        devices={devices.data}
        trends={trends.data ?? {}}
        selectedId={selected?.device_id}
        onSelect={select}
        onAdd={() => setIsAdding(true)}
      />

      <main className="detail">
        {devices.error && (
          <p className="banner" role="alert">
            Can’t reach the EdgeHub server. Retrying every few seconds.
          </p>
        )}
        {isDemo && (
          <p className="banner">
            This is a demo. The readings are simulated in your browser, not sent by real devices.
          </p>
        )}
        {selected ? (
          <DeviceDetail
            key={selected.device_id}
            device={selected}
            onBack={() => select(null)}
            onChanged={devices.refresh}
            onDeleted={async () => {
              select(null);
              await devices.refresh();
            }}
          />
        ) : (
          devices.data && (
            <div className="empty">
              <h1>No devices yet</h1>
              <p>Add your first device to start collecting temperature and humidity.</p>
              <button className="button primary" onClick={() => setIsAdding(true)}>
                Add device
              </button>
            </div>
          )
        )}
      </main>

      {isAdding && <DeviceForm onClose={() => setIsAdding(false)} onSaved={handleSaved} />}
    </div>
  );
}
