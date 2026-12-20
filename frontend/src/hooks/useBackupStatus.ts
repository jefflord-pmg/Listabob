import { useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../api/client';

export interface BackupStatus {
  enabled: boolean;
  overdue: boolean;
  last_backup: string | null;
  last_upload: string | null;
  error: string | null;
  last_request: string | null;
}

const fetchStatus = async () => (await api.get<BackupStatus>('/system/backup-status')).data;

const POLL_MS = 2000;
const GIVE_UP_MS = 5 * 60 * 1000;

export function useBackupStatus() {
  return useQuery({
    queryKey: ['backup-status'],
    queryFn: fetchStatus,
    // The app is often left open for days
    refetchInterval: 1000 * 60 * 60,
  });
}

/** Returns a function that runs a full backup and resolves when it has finished. */
export function useRunBackup() {
  const queryClient = useQueryClient();

  return async (): Promise<BackupStatus> => {
    const { data } = await api.post<{ request_id: string }>('/system/backup');
    const giveUpAt = Date.now() + GIVE_UP_MS;

    while (Date.now() < giveUpAt) {
      await new Promise(resolve => setTimeout(resolve, POLL_MS));
      const status = await fetchStatus();
      if (status.last_request === data.request_id) {
        queryClient.setQueryData(['backup-status'], status);
        return status;
      }
    }
    throw new Error('The backup service is not responding');
  };
}

export function formatBackupTime(timestamp: string | null): string {
  return timestamp ? new Date(timestamp).toLocaleString() : 'never';
}
