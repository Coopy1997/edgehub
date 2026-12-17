import { useState } from "react";
import { api, type Device } from "../api";
import { Dialog } from "./Dialog";

interface Props {
  device: Device;
  onClose: () => void;
  onDeleted: () => Promise<void>;
}

export function DeleteDialog({ device, onClose, onDeleted }: Props) {
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDelete() {
    setIsDeleting(true);
    try {
      await api.deleteDevice(device.device_id);
      await onDeleted();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The device could not be deleted.");
      setIsDeleting(false);
    }
  }

  return (
    <Dialog title={`Delete ${device.name}?`} onClose={onClose}>
      <p>This also deletes every reading it has sent. You can’t undo this.</p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="dialog-actions">
        <button className="button" onClick={onClose}>
          Cancel
        </button>
        <button className="button danger" onClick={handleDelete} disabled={isDeleting}>
          Delete device
        </button>
      </div>
    </Dialog>
  );
}
