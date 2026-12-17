import { useState, type FormEvent } from "react";
import { api, type Device } from "../api";
import { Dialog } from "./Dialog";

interface Props {
  /** The device to edit. Leave out to add a new one. */
  device?: Device;
  onClose: () => void;
  onSaved: (device: Device) => Promise<void>;
}

/** "Cold Storage 2" becomes "cold-storage-2". */
const toDeviceId = (name: string) =>
  name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 63);

export function DeviceForm({ device, onClose, onSaved }: Props) {
  const [name, setName] = useState(device?.name ?? "");
  const [location, setLocation] = useState(device?.location ?? "");
  // Follows the name until the person types an ID of their own.
  const [customId, setCustomId] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const deviceId = customId ?? toDeviceId(name);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    const details = { name, location: location.trim() || null };
    try {
      const saved = device
        ? await api.updateDevice(device.device_id, details)
        : await api.createDevice({ device_id: deviceId, ...details });
      await onSaved(saved);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The device could not be saved.");
      setIsSaving(false);
    }
  }

  return (
    <Dialog title={device ? "Edit device" : "Add device"} onClose={onClose}>
      <form onSubmit={handleSubmit}>
        <label className="field">
          <span>Name</span>
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Packing hall"
            maxLength={100}
            required
            autoFocus
          />
        </label>
        {!device && (
          <label className="field">
            <span>Device ID</span>
            <input
              value={deviceId}
              onChange={(event) => setCustomId(event.target.value)}
              placeholder="packing-hall"
              pattern="[a-z0-9][a-z0-9\-]{1,62}"
              title="2 to 63 lowercase letters, numbers or hyphens"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
            <small>The device uses this ID to send its readings. You can’t change it later.</small>
          </label>
        )}
        <label className="field">
          <span>Location (optional)</span>
          <input
            value={location}
            onChange={(event) => setLocation(event.target.value)}
            placeholder="Building A"
            maxLength={100}
          />
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button primary" disabled={isSaving}>
            {device ? "Save changes" : "Add device"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
