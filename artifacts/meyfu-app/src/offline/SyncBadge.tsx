import { CloudOff, RefreshCw, TriangleAlert, Wifi } from 'lucide-react';
import type { ReactElement } from 'react';
import { Link } from 'react-router-dom';

import type { SyncState } from './useSync';

/** CLAUDE.md 4.5 — yuqorida doim holat. */
export function SyncBadge({ state }: { state: SyncState }): ReactElement {
  const { online, pending, dead, attention = 0, syncing } = state;

  let text: string;
  let cls: string;
  let icon: ReactElement;
  if (dead > 0) {
    text = `${dead} ta yuborilmadi`;
    cls = 'bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300';
    icon = <TriangleAlert size={14} aria-hidden />;
  } else if (attention > 0 && online) {
    text = `${attention} ta xato`;
    cls = 'bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300';
    icon = <TriangleAlert size={14} aria-hidden />;
  } else if (!online) {
    text = pending > 0 ? `Offline · ${pending} kutmoqda` : 'Offline';
    cls = 'bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300';
    icon = <CloudOff size={14} aria-hidden />;
  } else if (pending > 0 || syncing) {
    text = `Yuborilmoqda (${pending})`;
    cls = 'bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300';
    icon = <RefreshCw size={14} className={syncing ? 'animate-spin' : ''} aria-hidden />;
  } else {
    text = 'Online';
    cls = 'bg-emerald-50 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300';
    icon = <Wifi size={14} aria-hidden />;
  }

  return (
    <Link
      to="/m/sync"
      className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-full px-3 text-xs font-medium ${cls}`}
    >
      <span role="status" aria-live="polite" className="inline-flex items-center gap-1.5">
        {icon}
        {text}
      </span>
    </Link>
  );
}
