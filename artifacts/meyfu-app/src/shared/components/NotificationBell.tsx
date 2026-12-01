import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell } from 'lucide-react';
import { useEffect, useRef, useState, type ReactElement } from 'react';
import { useTranslation } from 'react-i18next';

import { notificationsApi } from '@/shared/api/notifications';
import { DataState } from '@/shared/components/DataState';
import { dateShort } from '@/shared/lib/format';

export function NotificationBell(): ReactElement {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [open, setOpen] = useState<boolean>(false);
  const buttonRef = useRef<HTMLButtonElement>(null);

  const count = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: () => notificationsApi.unreadCount(),
    refetchInterval: 60_000,
  });

  const list = useQuery({
    queryKey: ['notifications', 'list'],
    queryFn: () => notificationsApi.list({ page_size: 20 }),
    enabled: open,
  });

  const markAll = useMutation({
    mutationFn: () => notificationsApi.markAllRead(),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['notifications'] }),
  });

  const unread = count.data?.count ?? 0;

  useEffect(() => {
    if (!open) return;

    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  return (
    <div className="relative">
      <button
        ref={buttonRef}
        onClick={() => setOpen((v) => !v)}
        className="relative flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg p-1.5 text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800 focus:outline-none focus:ring-2 focus:ring-brand"
        aria-expanded={open}
        aria-controls="notification-dropdown"
      >
        <Bell size={20} aria-hidden />
        <span className="sr-only">{t('notifications.title', 'Bildirishnomalar')}</span>
        {unread > 0 && (
          <span
            className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white"
          >
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </button>

      {open && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} aria-hidden="true" />
          <div
            id="notification-dropdown"
            className="fixed inset-x-4 top-16 z-50 max-h-[70vh] overflow-y-auto rounded-xl border border-gray-200 bg-white shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-80 dark:border-gray-800 dark:bg-gray-900"
            role="region"
            aria-label={t('notifications.title', 'Bildirishnomalar')}
          >
            <div className="flex items-center justify-between border-b border-gray-100 p-3 dark:border-gray-800">
              <span className="text-sm font-semibold">
                {t('notifications.title', 'Bildirishnomalar')}
              </span>
              <button
                className="rounded text-xs text-brand hover:underline disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-brand"
                onClick={() => markAll.mutate()}
                disabled={markAll.isPending || unread === 0}
              >
                {t('notifications.markAllRead', "Hammasini o'qildi")}
              </button>
            </div>
            <DataState
              isLoading={list.isLoading}
              isError={list.isError}
              error={list.error}
              isEmpty={(list.data?.results.length ?? 0) === 0}
              emptyText={t('notifications.empty', "Bildirishnoma yo'q")}
              onRetry={() => void list.refetch()}
            >
              <ul>
                {list.data?.results.map((n) => (
                  <li
                    key={n.id}
                    className={`border-b border-gray-50 p-3 text-sm last:border-0 dark:border-gray-800 ${
                      n.is_read ? '' : 'bg-brand/5'
                    }`}
                  >
                    <div className="font-medium">{n.title}</div>
                    {n.body && <div className="text-xs text-gray-500">{n.body}</div>}
                    <div className="mt-0.5 text-[10px] text-gray-400">
                      {dateShort(n.created_at)}
                    </div>
                  </li>
                ))}
              </ul>
            </DataState>
          </div>
        </>
      )}
    </div>
  );
}
