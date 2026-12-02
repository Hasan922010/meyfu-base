import { Search, X } from 'lucide-react';
import { useMemo, useRef, useState, type ReactElement } from 'react';

import { AmountInput } from '@/shared/components/AmountInput';
import { intQty, money, numberToWordsUz, productUnitLabel } from '@/shared/lib/format';
import type { Product } from '@/shared/types/catalog';

export interface LineRow {
  product: string;
  warehouse?: string | undefined;
  quantity: string;
  price: string;
}

interface Props {
  products: Product[];
  value: LineRow[];
  onChange: (rows: LineRow[]) => void;
  /** Yangi qatorga qaysi narx oldindan qo'yiladi */
  priceSource: 'cost_price' | 'wholesale_price';
  priceLabel: string;
  priceHint?: string;
  /** Mahsulot ID → ombordagi bo'sh qoldiq. Berilsa qidiruvda va qatorda ko'rsatiladi. */
  available?: Map<string, number> | undefined;
  /** Ko'p omborli yuklama rejimi: tanlangan omborlar va har bir ombor qoldig'i */
  warehouses?: Array<{ id: string; name: string }> | undefined;
  stockByWarehouse?: Map<string, Map<string, number>> | undefined;
  /** Kirimda qadoq (qop/quti) birligida kiritish */
  usePackUnits?: boolean | undefined;
}

const MAX_RESULTS = 8;

export function ProductLineEditor({
  products,
  value,
  onChange,
  priceSource,
  priceLabel,
  priceHint,
  available,
  warehouses,
  stockByWarehouse,
  usePackUnits = false,
}: Props): ReactElement {
  const [search, setSearch] = useState<string>('');
  const searchRef = useRef<HTMLInputElement>(null);
  const multiWh = (warehouses?.length ?? 0) > 1;

  const byId = useMemo(
    () => new Map(products.map((p) => [p.id, p])),
    [products],
  );
  const chosen = useMemo(() => {
    if (!multiWh) return new Set(value.map((r) => r.product));
    const counts = new Map<string, number>();
    for (const r of value) counts.set(r.product, (counts.get(r.product) ?? 0) + 1);
    return new Set(
      [...counts.entries()]
        .filter(([, count]) => count >= (warehouses?.length ?? 1))
        .map(([pid]) => pid),
    );
  }, [value, multiWh, warehouses]);

  const results = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return [];
    const normQ = q.replace(/[‘'’`]/g, "'");
    return products
      .filter((p) => {
        if (chosen.has(p.id)) return false;
        const name = (p.name || '').toLowerCase().replace(/[‘'’`]/g, "'");
        const sku = (p.sku || '').toLowerCase();
        const barcode = (p.barcode || '').toLowerCase();
        const category = (p.category_name || '').toLowerCase().replace(/[‘'’`]/g, "'");
        const brand = (p.brand_name || '').toLowerCase().replace(/[‘'’`]/g, "'");
        return (
          name.includes(normQ) ||
          sku.includes(normQ) ||
          barcode.includes(normQ) ||
          category.includes(normQ) ||
          brand.includes(normQ)
        );
      })
      .slice(0, MAX_RESULTS);
  }, [products, search, chosen]);

  function add(p: Product): void {
    const raw = p[priceSource];
    let defaultWh = warehouses?.[0]?.id;
    if (multiWh && warehouses) {
      const used = new Set(
        value.filter((r) => r.product === p.id && r.warehouse).map((r) => r.warehouse),
      );
      const candidates = warehouses.filter((w) => !used.has(w.id));
      const pool = candidates.length > 0 ? candidates : warehouses;
      defaultWh = [...pool].sort(
        (a, b) =>
          (stockByWarehouse?.get(b.id)?.get(p.id) ?? 0) -
          (stockByWarehouse?.get(a.id)?.get(p.id) ?? 0),
      )[0]?.id;
    }
    onChange([
      ...value,
      {
        product: p.id,
        ...(defaultWh ? { warehouse: defaultWh } : {}),
        quantity: '1',
        price: raw ? String(Math.round(Number(raw))) : '',
      },
    ]);
    setSearch('');
    searchRef.current?.focus();
  }

  function patch(idx: number, p: Partial<LineRow>): void {
    onChange(value.map((r, i) => (i === idx ? { ...r, ...p } : r)));
  }

  function removeAt(idx: number): void {
    onChange(value.filter((_, i) => i !== idx));
  }

  const total = value.reduce(
    (s, r) => s + (Number(r.quantity) || 0) * (Number(r.price) || 0),
    0,
  );

  return (
    <div className="space-y-2">
      <div className="relative">
        <Search
          size={16}
          className="pointer-events-none absolute left-3 top-2.5 text-gray-400"
          aria-hidden
        />
        <input
          ref={searchRef}
          className="field pl-9 pr-8"
          placeholder="Mahsulot qidirish — nom, SKU yoki shtrix-kod"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && results[0]) {
              e.preventDefault();
              add(results[0]);
            } else if (e.key === 'Escape') {
              setSearch('');
            }
          }}
        />
        {search && (
          <button
            type="button"
            className="absolute right-2.5 top-2.5 text-gray-400 hover:text-gray-600"
            onClick={() => setSearch('')}
            aria-label="Tozalash"
          >
            <X size={16} />
          </button>
        )}
        {search.trim() !== '' && (
          <ul className="absolute z-10 mt-1 max-h-64 w-full overflow-y-auto rounded-xl border border-gray-200 bg-white shadow-lg dark:border-gray-700 dark:bg-gray-900">
            {results.length > 0 ? (
              results.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-800"
                    onClick={() => add(p)}
                  >
                    <span>
                      {p.name}
                      <span className="ml-2 text-xs text-gray-400">{p.sku}</span>
                      {p.category_name && (
                        <span className="ml-2 rounded bg-gray-100 px-1.5 py-0.5 text-[11px] text-gray-500 dark:bg-gray-800">
                          {p.category_name}
                        </span>
                      )}
                    </span>
                    <span className="shrink-0 text-xs text-gray-400">
                      {multiWh && warehouses
                        ? `jami ${intQty(warehouses.reduce((s, w) => s + (stockByWarehouse?.get(w.id)?.get(p.id) ?? 0), 0))} · `
                        : available && `omborda ${intQty(available.get(p.id) ?? 0)} · `}
                      {money(p[priceSource])} / {p.unit_name}
                    </span>
                  </button>
                </li>
              ))
            ) : (
              <li className="px-3 py-4 text-center text-xs text-gray-400">
                Mahsulot topilmadi
              </li>
            )}
          </ul>
        )}
      </div>

      {value.length === 0 ? (
        <p className="rounded-lg bg-gray-50 px-3 py-4 text-center text-sm text-gray-400 dark:bg-gray-800/50">
          Mahsulot qidirib qo'shing
        </p>
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-200 dark:border-gray-700">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs text-gray-500 dark:bg-gray-800">
              <tr>
                <th className="px-3 py-2">Mahsulot</th>
                {multiWh && <th className="px-2 py-2 w-40">Ombor</th>}
                <th className="px-2 py-2 w-24">Soni</th>
                <th className="px-2 py-2 w-32">{priceLabel}</th>
                <th className="px-3 py-2 w-28 text-right">Summa</th>
                <th className="w-8" />
              </tr>
            </thead>
            <tbody>
              {value.map((r, idx) => {
                const p = byId.get(r.product);
                const packQty = p ? Math.round(Number(p.pack_quantity) || 1) : 1;
                const displayUnit = p ? productUnitLabel(p) : '';
                const line = (Number(r.quantity) || 0) * (Number(r.price) || 0);
                const rowWh = r.warehouse || warehouses?.[0]?.id || '';
                const free = multiWh
                  ? (stockByWarehouse?.get(rowWh)?.get(r.product) ?? 0)
                  : available?.get(r.product);
                const over = free !== undefined && Number(r.quantity) > free;
                return (
                  <tr
                    key={multiWh ? `${r.product}-${idx}` : r.product}
                    className="border-t border-gray-100 dark:border-gray-800"
                  >
                    <td className="px-3 py-2">
                      {p?.name ?? '—'}
                      {p && (
                        <span className="ml-1 text-xs text-gray-400">
                          {displayUnit}
                        </span>
                      )}
                      {usePackUnits && packQty > 1 && (
                        <span className="block text-[11px] text-gray-400">
                          1 {displayUnit} = {packQty} {p?.unit_name}
                        </span>
                      )}
                      {free !== undefined && (
                        <span
                          className={`block text-xs ${over ? 'text-danger' : 'text-gray-400'}`}
                        >
                          {over ? `Omborda faqat ${intQty(free)} bor` : `omborda ${intQty(free)}`}
                        </span>
                      )}
                    </td>
                    {multiWh && warehouses && (
                      <td className="px-2 py-2">
                        <select
                          className="field h-8 px-2 py-1 text-xs"
                          aria-label={`${p?.name ?? 'Mahsulot'} — ombor`}
                          value={rowWh}
                          onChange={(e) => patch(idx, { warehouse: e.target.value })}
                        >
                          {warehouses.map((w) => (
                            <option key={w.id} value={w.id}>
                              {w.name} ({intQty(stockByWarehouse?.get(w.id)?.get(r.product) ?? 0)})
                            </option>
                          ))}
                        </select>
                      </td>
                    )}
                    <td className="px-2 py-2">
                      <input
                        className="field h-8 w-20 px-2 py-1"
                        type="number"
                        step="1"
                        min="1"
                        inputMode="numeric"
                        aria-label={`${p?.name ?? 'Mahsulot'} — soni`}
                        aria-invalid={over || undefined}
                        value={r.quantity}
                        onKeyDown={(e) => {
                          if (e.key === '.' || e.key === ',') e.preventDefault();
                        }}
                        onChange={(e) =>
                          patch(idx, { quantity: e.target.value.replace(/[^\d]/g, '') })
                        }
                      />
                    </td>
                    <td className="px-2 py-2">
                      <AmountInput
                        className="h-8 w-28 px-2 py-1"
                        showWords={false}
                        placeholder={priceHint}
                        value={r.price}
                        onChange={(v) => patch(idx, { price: v })}
                      />
                    </td>
                    <td className="px-3 py-2 text-right">{money(line)}</td>
                    <td className="px-1">
                      <button
                        type="button"
                        className="p-1 text-danger"
                        onClick={() => removeAt(idx)}
                        aria-label="O'chirish"
                      >
                        <X size={15} aria-hidden />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot className="border-t-2 border-gray-200 dark:border-gray-700">
              <tr>
                <td className="px-3 py-2 font-medium" colSpan={multiWh ? 4 : 3}>
                  Jami ({value.length})
                  {total > 0 && (
                    <span className="ml-2 text-xs font-normal text-gray-400 first-letter:uppercase">
                      {numberToWordsUz(Math.round(total))} so'm
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-right text-base font-semibold">
                  {money(total)}
                </td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </div>
  );
}
