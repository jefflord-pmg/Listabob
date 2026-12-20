import { formatBackupTime, useBackupStatus } from '../../hooks/useBackupStatus';

/** Shown on every page while automatic backups are behind. */
export function BackupWarning() {
  const { data: status } = useBackupStatus();
  if (!status?.overdue) return null;

  return (
    <div role="alert" className="alert alert-warning rounded-none">
      <div>
        <p className="font-semibold">Backups are more than 2 days behind</p>
        <p className="text-sm">
          Last backup: {formatBackupTime(status.last_backup)}. Last copied to OneDrive: {formatBackupTime(status.last_upload)}.
        </p>
        {status.error && <p className="text-sm break-words">Reason: {status.error}</p>}
      </div>
    </div>
  );
}
