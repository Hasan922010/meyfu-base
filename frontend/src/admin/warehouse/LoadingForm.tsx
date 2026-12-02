import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState, type ReactElement } from 'react';

import { catalogApi } from '@/shared/api/catalog';
import { extractApiError } from '@/shared/api/client';
import { authApi } from '@/shared/api/users';
import { warehouseApi } from '@/shared/api/warehouse';
import type { Loading } from '@/shared/types/warehouse';

import { ProductLineEditor, type LineRow } from './ProductLineEditor';
import { businessDateISO } from '@/shared/lib/businessDay';
import { plainIntQty } from '@/shared/lib/format';
import { withOnlyOption } from '@/shared/lib/select';

function today(): string {
  return businessDateISO();
}

interface Props {
  /** Berilsa — shu qoralama tahrirlanadi */
  loading?: Loading | null;
  onDone: () => void;
}

export function LoadingForm({ loading = null, onDone }: Props): ReactElement {
  const qc = useQueryClient();

  const distributors = useQuery({
    queryKey: ['distributors'],
    queryFn: () => authApi.distributors(),
  });
  const warehouses = useQuery({
    queryKey: ['warehouses'],
    queryFn: () => warehouseApi.warehouses({ page_size: 200 }),
  });
  const products = useQuery({
    queryKey: ['products', 'all'],
    queryFn: () => catalogApi.products({ page_size: 1000, is_active: true }),
  });

  const [chosenDistributor, setDistributor] = useState<string>(loading?.distributor ?? '');
  const [chosenWarehouse, setWarehouse] = useState<string>(loading?.warehouse ?? '');
  const distributor = withOnlyOption(chosenDistributor, distributors.data);
  const warehouse = withOnlyOption(chosenWarehouse, warehouses.data?.results);
  const [extraWarehouses, setExtraWarehouses] = useState<Set<string>>(() => {
    const set = new Set<string>();
    for (const it of loading?.items ?? []) {
      if (it.warehouse && it.warehouse !== loading?.warehouse) set.add(it.warehouse);
    }
    return set;
  });
  const [date, setDate] = useState<string>(loading?.date ?? today());
  const [rows, setRows] = useState<LineRow[]>(
    () =>
      loading?.items.map((i) => ({
        product: i.product,
        ...(i.warehouse ? { warehouse: i.warehouse } : {}),
        quantity: plainIntQty(i.quantity),
        price: i.price ?? '',
      })) ?? [],
  );

  const selectedWarehouses = useMemo(() => {
    const allWh = warehouses.data?.results ?? [];
    const activeIds = new Set<string>([warehouse, ...extraWarehouses].filter(Boolean));
    return allWh.filter((w) => activeIds.has(w.id));
  }, [warehouses.data?.results, warehouse, extraWarehouses]);

  const multiWh = selectedWarehouses.length > 1;

  // Tanlangan ombor(lar)dagi bo'sh qoldiq — qatorda ko'rinadi, oshsa ogohlantiradi (audit K5)
  const stock = useQuery({
    queryKey: ['stock', 'by-warehouse', multiWh ? 'all' : warehouse],
    queryFn: () =>
      warehouseApi.stock(
        multiWh ? { page_size: 1000 } : { warehouse, page_size: 1000 },
      ),
    enabled: warehouse !== '',
  });
  const available = useMemo(
    () =>
      stock.data
        ? new Map(
            stock.data.results
              .filter((s) => !multiWh || !s.warehouse || s.warehouse === warehouse)
              .map((s) => [s.product, Number(s.available_quantity)]),
          )
        : undefined,
    [stock.data, multiWh, warehouse],
  );

  const stockByWarehouse = useMemo(() => {
    if (!stock.data || !multiWh) return undefined;
    const map = new Map<string, Map<string, number>>();
    for (const s of stock.data.results) {
      let inner = map.get(s.warehouse);
      if (!inner) {
        inner = new Map<string, number>();
        map.set(s.warehouse, inner);
      }
      inner.set(s.product, Number(s.available_quantity));
    }
    return map;
  }, [stock.data, multiWh]);

  const mutation = useMutation({
    mutationFn: () => {
      const items = rows
        .filter((r) => r.product && Number(r.quantity) > 0)
        .map((r) => ({
          product: r.product,
          ...(multiWh || r.warehouse ? { warehouse: r.warehouse || warehouse } : {}),
          quantity: r.quantity,
          ...(r.price ? { price: r.price } : {}),
        }));
      const body = { distributor, warehouse, date, items };
      return loading
        ? warehouseApi.updateLoading(loading.id, body)
        : warehouseApi.createLoading(body);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['loadings'] });
      onDone();
    },
  });

  function toggleExtraWarehouse(id: string): void {
    setExtraWarehouses((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const valid =
    distributor &&
    warehouse &&
    rows.some((r) => r.product && Number(r.quantity) > 0);
  const otherWarehouses = (warehouses.data?.results ?? []).filter((w) => w.id !== warehouse);

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <label className="block space-y-1">
          <span className="text-sm font-medium">Tarqatuvchi *</span>
          <select
            className="field"
            value={distributor}
            onChange={(e) => setDistributor(e.target.value)}
          >
            <option value="">—</option>
            {distributors.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.full_name}
              </option>
            ))}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-sm font-medium">Ombor *</span>
          <select
            className="field"
            value={warehouse}
            onChange={(e) => setWarehouse(e.target.value)}
          >
            <option value="">—</option>
            {warehouses.data?.results.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-sm font-medium">Sana *</span>
          <input
            className="field"
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
      </div>

      {warehouse && otherWarehouses.length > 0 && (
        <div className="space-y-1">
          <span className="text-xs font-medium text-gray-600 dark:text-gray-300">
            Qo‘shimcha omborlar (bir vaqtda bir nechta ombordan chiqim qilish):
          </span>
          <div className="flex flex-wrap gap-1.5">
            {otherWarehouses.map((w) => {
              const on = extraWarehouses.has(w.id);
              return (
                <button
                  key={w.id}
                  type="button"
                  onClick={() => toggleExtraWarehouse(w.id)}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                    on
                      ? 'border-brand bg-brand text-white'
                      : 'border-gray-200 bg-gray-50 text-gray-700 hover:bg-gray-100 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200'
                  }`}
                >
                  {on ? '✓ ' : '+ '}
                  {w.name}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <p className="text-xs text-gray-500">
        Narx bo'sh qoldirilsa — mahsulotning optom narxi qo'llanadi.
      </p>
      <ProductLineEditor
        products={products.data?.results ?? []}
        value={rows}
        onChange={setRows}
        priceSource="wholesale_price"
        priceLabel="Narx"
        priceHint="optom"
        available={available}
        warehouses={multiWh ? selectedWarehouses : undefined}
        stockByWarehouse={stockByWarehouse}
      />

      {mutation.isError && (
        <p className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
          {extractApiError(mutation.error)}
        </p>
      )}

      <div className="flex justify-end gap-2">
        <button type="button" onClick={onDone} className="btn px-4">
          Bekor
        </button>
        <button
          type="button"
          className="btn-brand px-6"
          disabled={!valid || mutation.isPending}
          onClick={() => mutation.mutate()}
        >
          {loading ? 'Saqlash' : 'Qoralama saqlash'}
        </button>
      </div>
    </div>
  );
}
