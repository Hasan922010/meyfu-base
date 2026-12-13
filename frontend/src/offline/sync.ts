import { api } from '@/shared/api/client';
import { catalogApi } from '@/shared/api/catalog';
import { clientsApi } from '@/shared/api/clients';
import { companyApi } from '@/shared/api/company';
import { debtsApi } from '@/shared/api/debts';
import { ordersApi } from '@/shared/api/orders';
import {
  bulkSyncDataShape,
  clientListShape,
  productListShape,
  vanStockListShape,
} from '@/shared/api/schemas';
import { warehouseApi } from '@/shared/api/warehouse';
import { assertApiShape } from '@/shared/lib/validate';
import { useAuthStore } from '@/shared/store/authStore';
import type { ApiSuccess } from '@/shared/types/api';
import type { Client } from '@/shared/types/clients';
import type { Product } from '@/shared/types/catalog';

import { db, setMeta, type OutboxOp } from './db';
import {
  applyResult,
  dueOps,
  markSending,
  markChunkFailed,
  recoverOrphanedSending,
  unsentStockDelta,
} from './outbox';

interface BulkSyncResult {
  results: Array<{
    client_uuid: string;
    status: string;
    server_id?: string;
    error?: { code?: string; message?: string };
  }>;
  server_time: string;
}

let activePush: Promise<{ sent: number; failed: number }> | null = null;

/** Katalog + mijoz + mashina qoldig'ini serverdan lokal bazaga tortadi. */
export async function pullReferenceData(): Promise<void> {
  const allProducts: Product[] = [];
  for (let page = 1; ; page += 1) {
    const catalog = await catalogApi.products({ page, page_size: 500 });
    assertApiShape(productListShape, catalog.results, 'sync/catalog');
    allProducts.push(...catalog.results);
    if (!catalog.next) break;
  }
  await db.transaction('rw', db.products, async () => {
    await db.products.clear();
    await db.products.bulkPut(
      allProducts.map((p) => ({
        id: p.id,
        name: p.name,
        sku: p.sku,
        barcode: p.barcode,
        unit: p.unit_name,
        retail_price: p.retail_price,
        wholesale_price: p.wholesale_price,
        cost_price: p.cost_price,
        available_stock: p.available_stock,
        pack_quantity: p.pack_quantity ?? '1',
        package_type: p.package_type ?? '',
        has_bonus: p.has_bonus,
        bonus_trigger_qty: p.bonus_trigger_qty,
        bonus_reward_qty: p.bonus_reward_qty,
        bonus_product: p.bonus_product,
        bonus_product_name: p.bonus_product_name,
        is_active: p.is_active,
        image_thumb: p.image_thumb ?? null,
      })),
    );
  });

  const allClients: Client[] = [];
  for (let page = 1; ; page += 1) {
    const clients = await clientsApi.list({ page, page_size: 500 });
    assertApiShape(clientListShape, clients.results, 'sync/clients');
    allClients.push(...clients.results);
    if (!clients.next) break;
  }
  await db.transaction('rw', db.clients, async () => {
    await db.clients.clear();
    await db.clients.bulkPut(
      allClients.map((c) => ({
        id: c.id,
        name: c.name,
        owner_name: c.owner_name,
        phone: c.phone,
        address: c.address,
        route: c.route,
        debt_limit: c.debt_limit,
        current_debt: c.current_debt,
        advance_balance: c.advance_balance,
        is_blocked: c.is_blocked,
      })),
    );
  });

  // Zakaz oluvchida mashina qoldig'i va yetkazish yo'q (backend 403 qaytaradi)
  if (useAuthStore.getState().user?.role !== 'ORDER_TAKER') {
    await pullVanStock();
    await pullOrdersToDeliver();
  }
  await pullDebts();

  // Kompaniya rekvizitlari + muhr (chek PDF uchun) — best-effort.
  // Dinamik import — `companyCache` faqat chek oqimi bilan yuklanadi (PERF-001).
  try {
    const { saveCompanyCache } = await import('@/mobile/lib/companyCache');
    await saveCompanyCache(await companyApi.public());
  } catch {
    /* rekvizitsiz ham chek chiqadi */
  }

  await setMeta('last_pull', new Date().toISOString());
}

/** Yetkazish uchun biriktirilgan buyurtmalar (v4 T1) — best-effort. */
async function pullOrdersToDeliver(): Promise<void> {
  try {
    const toDeliver = await ordersApi.myToDeliver();
    await db.transaction('rw', db.orders, async () => {
      await db.orders.clear();
      await db.orders.bulkPut(
        toDeliver.map((o) => ({
          id: o.id,
          number: o.number,
          client: o.client,
          client_name: o.client_name,
          status: o.status,
          status_display: o.status_display,
          payment_intent: o.payment_intent,
          total_amount: o.total_amount,
          taken_by_name: o.taken_by_name,
          items: o.items.map((it) => ({
            id: it.id,
            product: it.product,
            product_name: it.product_name,
            quantity: it.quantity,
            delivered_quantity: it.delivered_quantity,
            price: it.price,
            pack_quantity: it.pack_quantity,
            package_type: it.package_type,
            unit_name: it.unit_name,
          })),
        })),
      );
    });
  } catch {
    // buyurtma oqimi hali yo'q bo'lishi mumkin — jimgina o'tkazamiz
  }
}

async function pullDebts(): Promise<void> {
  try {
    const list = await debtsApi.myRoute();
    await db.transaction('rw', db.debts, async () => {
      await db.debts.clear();
      await db.debts.bulkPut(list);
    });
  } catch {
    // offline yoki ruxsat yo'q — mavjud kesh saqlanadi
  }
}

/**
 * Faqat mashina qoldig'ini serverdan tortadi. Yuklama tasdiqlangach chaqiriladi —
 * aks holda sotuv ekrani (lokal van_stock) yangi tovarni ko'rmaydi (UX audit M1).
 */
export async function pullVanStock(): Promise<void> {
  const van = await warehouseApi.myVanStock();
  assertApiShape(vanStockListShape, van, 'sync/van-stock');
  await db.transaction('rw', db.van_stock, db.outbox, async () => {
    // yuborilmagan sotuv/qaytarishlar serverda hali yo'q — ularni qayta qo'llaymiz
    const pending = await unsentStockDelta();
    await db.van_stock.clear();
    await db.van_stock.bulkPut(
      van.map((v) => ({
        product: v.product,
        product_name: v.product_name,
        product_sku: v.product_sku,
        unit: v.unit,
        quantity: Math.max(0, Number(v.quantity) + (pending.get(v.product) ?? 0)),
      })),
    );
  });
}

/** Bitta so'rovdagi operatsiyalar soni — bir haftalik offline navbat ham
 * katta javob/413 bilan yiqilmasin (audit FE-105). */
export const SYNC_CHUNK = 50;

async function sendChunk(ops: OutboxOp[]): Promise<{ sent: number; failed: number }> {
  await markSending(ops.map((o) => o.client_uuid));
  const { data } = await api.post<ApiSuccess<BulkSyncResult>>('/sales/bulk-sync/', {
    operations: ops.map((o) => ({
      type: o.type,
      client_uuid: o.client_uuid,
      payload: o.payload,
    })),
  });
  assertApiShape(bulkSyncDataShape, data.data, 'bulk-sync');

  let sent = 0;
  let failed = 0;
  for (const r of data.data.results) {
    await applyResult(r);
    if (r.status === 'SENT' || r.status === 'DUPLICATE') sent += 1;
    else failed += 1;
  }
  return { sent, failed };
}

async function _pushOutboxLocked(): Promise<{ sent: number; failed: number }> {
  if (!navigator.onLine) return { sent: 0, failed: 0 };
  let sent = 0;
  let failed = 0;
  // Hech qaysi tab yuborish qilmayapti — qolgan SENDING'lar oldingi sessiyadan yetim
  await recoverOrphanedSending();
  const ops = await dueOps();
  for (let i = 0; i < ops.length; i += SYNC_CHUNK) {
    const chunk = ops.slice(i, i + SYNC_CHUNK);
    try {
      const r = await sendChunk(chunk);
      sent += r.sent;
      failed += r.failed;
    } catch (err) {
      // Tarmoq/5xx/javob-shakli xatosi — urinish sifatida hisoblanadi, shunda
      // backoff va "3+ urinish" ogohlantirishi ishlaydi (audit FE-105).
      // FIFO: keyingi paketlarni bu safar yubormaymiz.
      console.warn('[pushOutbox]', err);
      await markChunkFailed(chunk, err);
      failed += chunk.length;
      break;
    }
  }
  return { sent, failed };
}

/** Outbox'ni serverga yuboradi. Onlayn bo'lganda chaqiriladi (tablararo qulf bilan). */
export async function pushOutbox(): Promise<{ sent: number; failed: number }> {
  if (!navigator.onLine) return { sent: 0, failed: 0 };
  if (activePush) return activePush;
  const run = async (): Promise<{ sent: number; failed: number }> => {
    if (typeof navigator !== 'undefined' && navigator.locks) {
      return navigator.locks.request(
        'meyfu-outbox-sync',
        { ifAvailable: true },
        async (lock) => (lock ? _pushOutboxLocked() : { sent: 0, failed: 0 }),
      );
    }
    return _pushOutboxLocked();
  };
  activePush = run().finally(() => {
    activePush = null;
  });
  return activePush;
}

export async function fullSync(): Promise<void> {
  await pushOutbox();
  if (navigator.onLine) {
    await pullReferenceData();
    await pushOutbox();
  }
}
