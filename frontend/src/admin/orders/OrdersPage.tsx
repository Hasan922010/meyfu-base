import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState, type ReactElement } from 'react';
import { useNavigate } from 'react-router-dom';

import { extractApiError } from '@/shared/api/client';
import { ordersApi, type Order, type OrderStatus } from '@/shared/api/orders';
import { authApi } from '@/shared/api/users';
import { warehouseApi } from '@/shared/api/warehouse';
import { DataState } from '@/shared/components/DataState';
import { Modal } from '@/shared/components/Modal';
import { dateShort, formatOrderQty, intQty, money } from '@/shared/lib/format';
import { useCan } from '@/shared/lib/permissions';

type Tab = 'list' | 'build';

const STATUS_CLASS: Record<OrderStatus, string> = {
  DRAFT: 'text-gray-400',
  PLACED: 'text-pending',
  APPROVED: 'text-brand',
  LOADED: 'text-brand',
  DELIVERED: 'text-success',
  PARTIALLY_DELIVERED: 'text-pending',
  CANCELLED: 'text-danger',
};

const STATUS_FILTERS: Array<{ v: string; l: string }> = [
  { v: '', l: 'Hammasi' },
  { v: 'PLACED', l: 'Berilgan' },
  { v: 'APPROVED', l: 'Tasdiqlangan' },
  { v: 'LOADED', l: 'Yuklamada' },
  { v: 'DELIVERED', l: 'Yetkazilgan' },
  { v: 'PARTIALLY_DELIVERED', l: 'Qisman' },
  { v: 'CANCELLED', l: 'Bekor' },
];

export function OrdersPage(): ReactElement {
  const [tab, setTab] = useState<Tab>('list');
  // "Yuklamaga yig'ish" ni o'qish ham faqat omborchi/menejer/admin'ga ochiq (audit K3b)
  const canBuild = useCan('orderBuildLoading');

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Buyurtmalar</h1>

      <div className="flex gap-1 border-b border-gray-200 dark:border-gray-800">
        {(
          [
            { id: 'list', l: 'Ro‘yxat' },
            { id: 'build', l: 'Yuklamaga yig‘ish' },
          ] as const
        )
          .filter((t) => t.id !== 'build' || canBuild)
          .map((t) => (
          <button
            key={t.id}
            className={`px-4 py-2 text-sm font-medium ${
              tab === t.id ? 'border-b-2 border-brand text-brand' : 'text-gray-500'
            }`}
            onClick={() => setTab(t.id)}
          >
            {t.l}
          </button>
        ))}
      </div>

      {tab === 'build' && canBuild ? (
        <BuildLoadingTab />
      ) : (
        <ListTab onApproved={canBuild ? () => setTab('build') : undefined} />
      )}
    </div>
  );
}

function ListTab({ onApproved }: { onApproved?: (() => void) | undefined }): ReactElement {
  const [status, setStatus] = useState<string>('');
  const [open, setOpen] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ['orders', { status }],
    queryFn: () =>
      ordersApi.list({
        page_size: 100,
        ordering: '-date',
        ...(status ? { status } : {}),
      }),
  });
  const rows = list.data?.results ?? [];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1">
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.v}
            className={`rounded-lg px-3 py-1.5 text-sm ${
              status === f.v
                ? 'bg-brand text-brand-fg'
                : 'bg-white text-gray-600 dark:bg-gray-900 dark:text-gray-300'
            }`}
            onClick={() => setStatus(f.v)}
          >
            {f.l}
          </button>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl bg-white shadow-sm dark:bg-gray-900">
        <DataState
          isLoading={list.isLoading}
          isError={list.isError}
          isEmpty={!list.isLoading && rows.length === 0}
          emptyText="Buyurtma yo'q"
        >
          <table className="w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500 dark:border-gray-800">
              <tr>
                <th className="p-3">Raqam</th>
                <th className="p-3">Sana</th>
                <th className="p-3">Mijoz</th>
                <th className="p-3">Zakaz oldi</th>
                <th className="p-3">Yetkazuvchi</th>
                <th className="p-3 text-right">Summa</th>
                <th className="p-3">Holat</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => (
                <tr
                  key={o.id}
                  className="cursor-pointer border-b border-gray-100 last:border-0 hover:bg-gray-50 dark:border-gray-800 dark:hover:bg-gray-800/50"
                  onClick={() => setOpen(o.id)}
                >
                  <td className="p-3 font-mono text-xs">{o.number}</td>
                  <td className="p-3">{dateShort(o.date)}</td>
                  <td className="p-3 font-medium">{o.client_name}</td>
                  <td className="p-3">{o.taken_by_name}</td>
                  <td className="p-3 text-gray-500">{o.assigned_to_name ?? '—'}</td>
                  <td className="p-3 text-right">{money(o.total_amount)}</td>
                  <td className={`p-3 ${STATUS_CLASS[o.status]}`}>
                    {o.status_display}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataState>
      </div>

      {open && (
        <OrderModal
          orderId={open}
          onClose={() => setOpen(null)}
          onApproved={() => {
            setOpen(null);
            onApproved?.();
          }}
        />
      )}
    </div>
  );
}

function OrderModal({
  orderId,
  onClose,
  onApproved,
}: {
  orderId: string;
  onClose: () => void;
  onApproved?: (() => void) | undefined;
}): ReactElement {
  const qc = useQueryClient();
  const [reason, setReason] = useState<string>('');

  const q = useQuery({
    queryKey: ['order', orderId],
    queryFn: () => ordersApi.get(orderId),
  });

  const refresh = (): void => {
    void qc.invalidateQueries({ queryKey: ['order', orderId] });
    void qc.invalidateQueries({ queryKey: ['orders'] });
  };

  const approve = useMutation({
    mutationFn: () => ordersApi.approve(orderId),
    onSuccess: () => {
      refresh();
      onApproved?.();
    },
  });
  const cancel = useMutation({
    mutationFn: () => ordersApi.cancel(orderId, reason),
    onSuccess: refresh,
  });

  const o = q.data;
  const err = approve.error ?? cancel.error;
  const canManage = useCan('orderManage');
  const canApprove = canManage && (o?.status === 'DRAFT' || o?.status === 'PLACED');
  const canCancel =
    canManage && o != null && ['DRAFT', 'PLACED', 'APPROVED', 'LOADED'].includes(o.status);

  return (
    <Modal open title="Buyurtma" onClose={onClose}>
      <DataState isLoading={q.isLoading} isError={q.isError}>
        {o && (
          <div className="space-y-3 text-sm">
            <div className="flex justify-between">
              <span className="font-semibold">{o.client_name}</span>
              <span className={STATUS_CLASS[o.status]}>{o.status_display}</span>
            </div>
            <div className="text-xs text-gray-500">
              {o.number} · {dateShort(o.date)} · zakaz: {o.taken_by_name}
              {o.assigned_to_name ? ` · yetkazuvchi: ${o.assigned_to_name}` : ''}
            </div>

            <table className="w-full text-xs">
              <thead className="text-left text-gray-400">
                <tr>
                  <th className="py-1">Tovar</th>
                  <th className="py-1 text-right">Buyurtma</th>
                  <th className="py-1 text-right">Yetkazildi</th>
                  <th className="py-1 text-right">Narx</th>
                  <th className="py-1 text-right">Summa</th>
                </tr>
              </thead>
              <tbody>
                {o.items.map((it) => (
                  <tr
                    key={it.id}
                    className="border-b border-gray-100 last:border-0 dark:border-gray-800"
                  >
                    <td className="py-1">{it.product_name}</td>
                    <td className="py-1 text-right">{formatOrderQty(it.quantity, it)}</td>
                    <td className="py-1 text-right">{formatOrderQty(it.delivered_quantity, it)}</td>
                    <td className="py-1 text-right">{money(it.price)}</td>
                    <td className="py-1 text-right">{money(it.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="flex justify-between font-semibold">
              <span>Jami</span>
              <span>{money(o.total_amount)}</span>
            </div>

            {o.note && <p className="text-gray-500">Izoh: {o.note}</p>}
            {o.cancel_reason && (
              <p className="text-danger">Bekor sababi: {o.cancel_reason}</p>
            )}

            {err && (
              <p className="rounded-lg bg-danger/10 px-3 py-2 text-danger">
                {extractApiError(err)}
              </p>
            )}

            {canApprove && (
              <button
                className="btn-brand w-full"
                disabled={approve.isPending}
                onClick={() => approve.mutate()}
              >
                Tasdiqlash
              </button>
            )}
            {canCancel && (
              <div className="flex gap-2">
                <input
                  className="field"
                  placeholder="Bekor sababi"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
                <button
                  className="btn bg-danger px-3 text-white"
                  disabled={cancel.isPending}
                  onClick={() => cancel.mutate()}
                >
                  Bekor qilish
                </button>
              </div>
            )}
          </div>
        )}
      </DataState>
    </Modal>
  );
}

interface AllocPart {
  warehouse: string;
  quantity: string;
}

function autoAllocateProduct(
  productId: string,
  orderedQty: number,
  warehouseIds: string[],
  stockMap: Map<string, Map<string, number>>,
): AllocPart[] {
  const firstWh = warehouseIds[0];
  if (!firstWh || orderedQty <= 0) return [];
  if (warehouseIds.length === 1) {
    return [{ warehouse: firstWh, quantity: String(orderedQty) }];
  }
  const byFreeDesc = [...warehouseIds].sort(
    (a, b) => (stockMap.get(b)?.get(productId) ?? 0) - (stockMap.get(a)?.get(productId) ?? 0),
  );
  const topWh = byFreeDesc[0] ?? firstWh;
  let left = orderedQty;
  const parts: AllocPart[] = [];
  for (const wid of byFreeDesc) {
    if (left <= 0) break;
    const free = Math.floor(stockMap.get(wid)?.get(productId) ?? 0);
    if (free <= 0) continue;
    const take = Math.min(left, free);
    parts.push({ warehouse: wid, quantity: String(take) });
    left -= take;
  }
  if (left > 0) {
    const head = parts[0];
    if (head) {
      parts[0] = {
        warehouse: head.warehouse,
        quantity: String(Number(head.quantity) + left),
      };
    } else {
      parts.push({ warehouse: topWh, quantity: String(orderedQty) });
    }
  }
  return parts;
}

function BuildLoadingTab(): ReactElement {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [distributor, setDistributor] = useState<string>('');
  const [selectedWarehouses, setSelectedWarehouses] = useState<string[]>([]);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [overrides, setOverrides] = useState<Record<string, AllocPart[]>>({});

  const orders = useQuery({
    queryKey: ['orders', 'for-loading'],
    queryFn: () => ordersApi.forLoading(),
  });
  const distributors = useQuery({
    queryKey: ['staff', 'active'],
    queryFn: () => authApi.staff(),
  });
  const warehouses = useQuery({
    queryKey: ['warehouses'],
    queryFn: () => warehouseApi.warehouses({ page_size: 100 }),
  });
  const allStock = useQuery({
    queryKey: ['stock', 'all-for-build'],
    queryFn: () => warehouseApi.stock({ page_size: 1000 }),
  });

  const whList = useMemo(() => warehouses.data?.results ?? [], [warehouses.data?.results]);
  const activeWarehouses = useMemo(() => {
    if (selectedWarehouses.length > 0) return selectedWarehouses;
    const only = whList[0];
    return whList.length === 1 && only ? [only.id] : [];
  }, [selectedWarehouses, whList]);

  const stockMap = useMemo(() => {
    const map = new Map<string, Map<string, number>>();
    for (const s of allStock.data?.results ?? []) {
      let inner = map.get(s.warehouse);
      if (!inner) {
        inner = new Map<string, number>();
        map.set(s.warehouse, inner);
      }
      inner.set(s.product, Number(s.available_quantity));
    }
    return map;
  }, [allStock.data?.results]);

  const rows = useMemo(() => orders.data ?? [], [orders.data]);

  const aggregated = useMemo(() => {
    const byProd = new Map<
      string,
      { product: string; product_name: string; unit_name: string; orderedQty: number }
    >();
    for (const o of rows) {
      if (!picked.has(o.id)) continue;
      for (const it of o.items) {
        const cur = byProd.get(it.product);
        const qty = Number(it.quantity) || 0;
        if (cur) {
          cur.orderedQty += qty;
        } else {
          byProd.set(it.product, {
            product: it.product,
            product_name: it.product_name,
            unit_name: it.unit_name || 'dona',
            orderedQty: qty,
          });
        }
      }
    }
    return [...byProd.values()];
  }, [rows, picked]);

  const productAllocations = useMemo(() => {
    const activeSet = new Set(activeWarehouses);
    return aggregated.map((item) => {
      const ov = overrides[item.product];
      const validOv =
        ov && ov.length > 0 && ov.every((p) => activeSet.has(p.warehouse))
          ? ov
          : null;
      const parts =
        validOv ??
        autoAllocateProduct(item.product, item.orderedQty, activeWarehouses, stockMap);
      const allocatedSum = parts.reduce((s, p) => s + (Number(p.quantity) || 0), 0);
      return {
        ...item,
        parts,
        allocatedSum,
        valid:
          activeWarehouses.length > 0 &&
          parts.every((p) => Number(p.quantity) > 0) &&
          Math.abs(allocatedSum - item.orderedQty) < 1e-6,
      };
    });
  }, [aggregated, activeWarehouses, overrides, stockMap]);

  const allocationsReady =
    productAllocations.length > 0 && productAllocations.every((a) => a.valid);

  const build = useMutation({
    mutationFn: () => {
      const primaryWh = activeWarehouses[0];
      return ordersApi.buildLoading({
        distributor,
        ...(primaryWh ? { warehouse: primaryWh } : {}),
        warehouses: activeWarehouses,
        allocations: productAllocations.flatMap((a) =>
          a.parts.map((p) => ({
            product: a.product,
            warehouse: p.warehouse,
            quantity: p.quantity,
          })),
        ),
        order_ids: [...picked],
      });
    },
    onSuccess: () => {
      setPicked(new Set());
      setOverrides({});
      void qc.invalidateQueries({ queryKey: ['orders'] });
      void qc.invalidateQueries({ queryKey: ['loadings'] });
      void navigate('/admin/warehouse?tab=loadings');
    },
  });

  function toggleWarehouse(id: string): void {
    setSelectedWarehouses((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }

  function updateProductParts(
    productId: string,
    currentParts: AllocPart[],
    updater: (parts: AllocPart[]) => AllocPart[],
  ): void {
    setOverrides((prev) => ({ ...prev, [productId]: updater(currentParts) }));
  }

  function toggle(id: string): void {
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2 rounded-xl bg-white p-3 shadow-sm dark:bg-gray-900">
        <div className="flex flex-wrap items-end gap-2">
          <select
            className="field min-w-[200px]"
            aria-label="Xodim"
            value={distributor}
            onChange={(e) => setDistributor(e.target.value)}
          >
            <option value="">— xodim —</option>
            {distributors.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.full_name} ({d.role})
              </option>
            ))}
          </select>

          <div className="flex flex-1 flex-wrap items-center gap-1.5">
            <span className="text-xs font-medium text-gray-500">Omborlar:</span>
            {whList.map((w) => {
              const active = activeWarehouses.includes(w.id);
              return (
                <button
                  key={w.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleWarehouse(w.id)}
                  className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                    active
                      ? 'border-brand bg-brand text-white'
                      : 'border-gray-200 bg-gray-50 text-gray-700 hover:bg-gray-100 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200'
                  }`}
                >
                  {active ? '✓ ' : '+ '}
                  {w.name}
                </button>
              );
            })}
            {whList.length > 1 && (
              <button
                type="button"
                className="text-xs text-brand hover:underline px-1"
                onClick={() =>
                  setSelectedWarehouses(
                    activeWarehouses.length === whList.length ? [] : whList.map((w) => w.id),
                  )
                }
              >
                {activeWarehouses.length === whList.length ? 'Tozalash' : 'Hammasi'}
              </button>
            )}
          </div>

          <button
            className="btn-brand px-4"
            disabled={
              !distributor ||
              activeWarehouses.length === 0 ||
              picked.size === 0 ||
              !allocationsReady ||
              build.isPending
            }
            onClick={() => build.mutate()}
          >
            {build.isPending
              ? 'Yig‘ilmoqda…'
              : `Yuklama yig‘ish (${picked.size})`}
          </button>
        </div>
      </div>

      {build.isError && (
        <p className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
          {extractApiError(build.error)}
        </p>
      )}
      {build.isSuccess && (
        <p className="rounded-lg bg-success/10 px-3 py-2 text-sm text-success">
          Yuklama yig‘ildi — «Ombor → Yuklamalar» da yuboring.
        </p>
      )}

      {picked.size > 0 && activeWarehouses.length > 0 && (
        <div className="rounded-xl bg-white p-3 shadow-sm dark:bg-gray-900 space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              Yig‘iladigan mahsulotlar va ombor taqsimoti
            </h2>
            <span className="text-xs text-gray-500">
              {activeWarehouses.length} ta ombor tanlandi
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-gray-200 text-left text-xs text-gray-500 dark:border-gray-800">
                <tr>
                  <th className="py-2 pr-3">Mahsulot</th>
                  <th className="py-2 pr-3">Buyurtma jami</th>
                  <th className="py-2">Ombor(lar)dan chiqim</th>
                </tr>
              </thead>
              <tbody>
                {productAllocations.map((row) => (
                  <tr
                    key={row.product}
                    className="border-b border-gray-100 last:border-0 dark:border-gray-800 align-top"
                  >
                    <td className="py-2 pr-3 font-medium">{row.product_name}</td>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      {intQty(row.orderedQty)} {row.unit_name}
                      {!row.valid && (
                        <span className="block text-xs text-danger">
                          Tanlangan: {intQty(row.allocatedSum)} / {intQty(row.orderedQty)}
                        </span>
                      )}
                    </td>
                    <td className="py-2 space-y-1.5">
                      {row.parts.map((part, idx) => {
                        const free = stockMap.get(part.warehouse)?.get(row.product) ?? 0;
                        const over = Number(part.quantity) > free;
                        return (
                          <div key={`${row.product}-${idx}`} className="flex flex-wrap items-center gap-2">
                            <select
                              className="field h-8 min-w-[170px] py-1 text-xs"
                              aria-label={`${row.product_name} — ombor ${idx + 1}`}
                              value={part.warehouse}
                              onChange={(e) =>
                                updateProductParts(row.product, row.parts, (list) =>
                                  list.map((it, i) =>
                                    i === idx ? { ...it, warehouse: e.target.value } : it,
                                  ),
                                )
                              }
                            >
                              {whList
                                .filter((w) => activeWarehouses.includes(w.id))
                                .map((w) => (
                                  <option key={w.id} value={w.id}>
                                    {w.name} ({intQty(stockMap.get(w.id)?.get(row.product) ?? 0)})
                                  </option>
                                ))}
                            </select>
                            <input
                              type="number"
                              min="1"
                              step="1"
                              aria-label={`${row.product_name} — soni ${idx + 1}`}
                              className="field h-8 w-20 px-2 py-1 text-xs"
                              value={part.quantity}
                              onChange={(e) =>
                                updateProductParts(row.product, row.parts, (list) =>
                                  list.map((it, i) =>
                                    i === idx ? { ...it, quantity: e.target.value } : it,
                                  ),
                                )
                              }
                            />
                            <span className={`text-xs ${over ? 'text-danger' : 'text-gray-400'}`}>
                              omborda {intQty(free)}
                            </span>
                            {row.parts.length > 1 && (
                              <button
                                type="button"
                                className="text-xs text-danger hover:underline"
                                onClick={() =>
                                  updateProductParts(row.product, row.parts, (list) =>
                                    list.filter((_, i) => i !== idx),
                                  )
                                }
                              >
                                O‘chirish
                              </button>
                            )}
                          </div>
                        );
                      })}
                      {activeWarehouses.length > row.parts.length && (
                        <button
                          type="button"
                          className="text-xs text-brand hover:underline"
                          onClick={() => {
                            const used = new Set(row.parts.map((p) => p.warehouse));
                            const nextWh =
                              activeWarehouses.find((wid) => !used.has(wid)) ?? activeWarehouses[0];
                            if (!nextWh) return;
                            const remaining = Math.max(1, row.orderedQty - row.allocatedSum);
                            updateProductParts(row.product, row.parts, (list) => [
                              ...list,
                              { warehouse: nextWh, quantity: String(remaining) },
                            ]);
                          }}
                        >
                          + Boshqa ombordan bo‘lish
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="overflow-x-auto rounded-xl bg-white shadow-sm dark:bg-gray-900">
        <DataState
          isLoading={orders.isLoading}
          isError={orders.isError}
          isEmpty={!orders.isLoading && rows.length === 0}
          emptyText="Tasdiqlangan buyurtma yo'q"
        >
          <table className="w-full text-sm">
            <thead className="border-b border-gray-200 text-left text-gray-500 dark:border-gray-800">
              <tr>
                <th className="p-3"> </th>
                <th className="p-3">Raqam</th>
                <th className="p-3">Mijoz</th>
                <th className="p-3">Zakaz oldi</th>
                <th className="p-3 text-right">Summa</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o: Order) => (
                <tr
                  key={o.id}
                  className="border-b border-gray-100 last:border-0 dark:border-gray-800"
                >
                  <td className="p-3">
                    <input
                      type="checkbox"
                      checked={picked.has(o.id)}
                      onChange={() => toggle(o.id)}
                    />
                  </td>
                  <td className="p-3 font-mono text-xs">{o.number}</td>
                  <td className="p-3 font-medium">{o.client_name}</td>
                  <td className="p-3">{o.taken_by_name}</td>
                  <td className="p-3 text-right">{money(o.total_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataState>
      </div>
    </div>
  );
}
