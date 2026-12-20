import { useQuery } from '@tanstack/react-query';
import api from '../api/client';

export interface BackupStatus {
  enabled: boolean;
  overdue: boolean;
  last_backup: string | null;
  last_upload: string | null;
  error: string | null;
}

export function useBackupStatus() {
  return useQuery({
    queryKey: ['backup-status'],
    queryFn: async () => (await api.get<BackupStatus>('/system/backup-status')).data,
    // The app is often left open for days
    refetchInterval: 1000 * 60 * 60,
  });
}

export function formatBackupTime(timestamp: string | null): string {
  return timestamp ? new Date(timestamp).toLocaleString() : 'never';
}
