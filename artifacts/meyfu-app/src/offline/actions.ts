import { db } from './db';
import { enqueue } from './outbox';
import { pushOutbox } from './sync';
import { businessDateISO } from '@/shared/lib/businessDay';

export interface LocalSaleLine {
  product: string;
  product_name: string;
  quantity: number;
  price: number;
  is_bonus?: boolean | undefined;
  unit_mode?: 'base' | 'package' | undefined;
  package_count?: number | undefined;
  package_type?: string | undefined;
  pack_quantity?: number | undefined;
  unit_name?: string | undefined;
}

export interface LocalSaleInput {
  client: string;
  client_name: string;
  payment_type: 'NAQD' | 'PLASTIK' | 'OTKAZMA' | 'QARZ' | 'ARALASH';
  lines: LocalSaleLine[];
  paid_amount?: number;
  due_date?: string | null;
  latitude?: string;
  longitude?: string;
  note?: string;
}

function todayISO(): string {
  return businessDateISO();
}

async function applyLocalSaleEffects(
  clientId: string | undefined,
  lines: Array<{ product: string; qty: number }>,
  total: number,
): Promise<void> {
  for (const line of lines) {
    const vs = await db.van_stock.get(line.product);
    if (vs) {
      await db.van_stock.update(line.product, {
        quantity: Math.max(0, vs.quantity - line.qty),
      });
    }
  }
  if (clientId && total > 0) {
    const clientRow = await db.clients.get(clientId);
    if (clientRow && Number(clientRow.advance_balance || 0) > 0) {
      const adv = Number(clientRow.advance_balance || 0);
      await db.clients.update(clientId, {
        advance_balance: Math.max(0, adv - Math.min(adv, total)).toFixed(2),
      });
    }
  }
}

/**
 * Sotuvni AVVAL lokal bazaga yozadi (CLAUDE.md 4.2):
 *  - outbox'ga operatsiya qo'shadi
 *  - mashina qoldig'ini lokal kamaytiradi (4.3)
 *  - darhol qaytadi ("Saqlandi"), server javobini kutmasdan
 */
export async function saveSaleLocal(input: LocalSaleInput): Promise<string> {
  const total = input.lines.reduce((s, l) => s + l.quantity * l.price, 0);

  // Navbat yozuvi va lokal qoldiq — bitta tranzaksiya: yarmi yozilib qolmasin (FE-114)
  const uuid = await db.transaction('rw', db.outbox, db.van_stock, db.clients, async () => {
    const id = await enqueue(
      'sale',
      {
        client: input.client,
        payment_type: input.payment_type,
        date: todayISO(),
        device_time: new Date().toISOString(),
        paid_amount:
          input.payment_type === 'ARALASH' ? String(input.paid_amount ?? 0) : undefined,
        due_date: input.due_date ?? undefined,
        latitude: input.latitude,
        longitude: input.longitude,
        note: input.note ?? '',
        items: input.lines.map((l) => ({
          product: l.product,
          quantity: String(l.quantity),
          price: String(l.price),
          is_bonus: l.is_bonus ?? false,
        })),
      },
      `Sotuv · ${input.client_name} · ${total.toLocaleString('ru-RU')} so'm`,
    );

    // Lokal mashina qoldig'i va mijoz avansini kamaytiramiz
    await applyLocalSaleEffects(
      input.client,
      input.lines.map((l) => ({ product: l.product, qty: l.quantity })),
      total,
    );
    return id;
  });

  void pushOutbox();
  return uuid;
}

export async function saveExpenseLocal(input: {
  category: string;
  category_name: string;
  amount: number;
  payment_source: 'CASH_ON_HAND' | 'OWN_MONEY' | 'COMPANY_CARD';
  description?: string;
  latitude?: string;
  longitude?: string;
  fuel?: { liters: string; price_per_liter: string; odometer?: number };
}): Promise<string> {
  const uuid = await enqueue(
    'expense',
    {
      category: input.category,
      amount: String(input.amount),
      payment_source: input.payment_source,
      description: input.description ?? '',
      date: todayISO(),
      device_time: new Date().toISOString(),
      latitude: input.latitude,
      longitude: input.longitude,
      fuel: input.fuel,
    },
    `Xarajat · ${input.category_name} · ${input.amount.toLocaleString('ru-RU')} so'm`,
  );
  void pushOutbox();
  return uuid;
}

export async function saveDebtPaymentLocal(input: {
  debt?: string;
  client?: string;
  client_name: string;
  client_phone?: string;
  amount: number;
  payment_type: 'NAQD' | 'PLASTIK' | 'OTKAZMA';
}): Promise<string> {
  const clientLabel = input.client_phone
    ? `${input.client_name} (${input.client_phone})`
    : input.client_name;
  const uuid = await db.transaction('rw', db.outbox, db.debts, async () => {
    const id = await enqueue(
      'debt_payment',
      {
        ...(input.debt ? { debt: input.debt } : { client: input.client }),
        amount: String(input.amount),
        payment_type: input.payment_type,
        date: todayISO(),
        device_time: new Date().toISOString(),
      },
      `Qarz to'lovi · ${clientLabel} · ${input.amount.toLocaleString('ru-RU')} so'm`,
    );
    if (input.debt) {
      const cached = await db.debts.get(input.debt);
      if (cached) {
        const nextRemaining = Math.max(0, Number(cached.remaining) - input.amount);
        await db.debts.update(input.debt, {
          paid_amount: String(Number(cached.paid_amount) + input.amount),
          remaining: String(nextRemaining),
          status: nextRemaining <= 0 ? 'PAID' : 'PARTIAL',
        });
      }
    } else if (input.client) {
      const clientDebts = (await db.debts.where('client').equals(input.client).toArray())
        .filter((d) => Number(d.remaining) > 0)
        .sort((a, b) => (a.due_date ?? '9999-12-31').localeCompare(b.due_date ?? '9999-12-31'));
      let left = input.amount;
      for (const cached of clientDebts) {
        if (left <= 0) break;
        const rem = Number(cached.remaining);
        const part = Math.min(left, rem);
        const nextRemaining = Math.max(0, rem - part);
        await db.debts.update(cached.id, {
          paid_amount: String(Number(cached.paid_amount) + part),
          remaining: String(nextRemaining),
          status: nextRemaining <= 0 ? 'PAID' : 'PARTIAL',
        });
        left -= part;
      }
    }
    return id;
  });
  void pushOutbox();
  return uuid;
}

/**
 * Mijozga tashrifni AVVAL lokal outbox'ga yozadi (CLAUDE.md 4.2; audit FE-103).
 * `clientUuid` — oyna ochilganda bir marta yaratiladi, qayta bosishda dublikat bo'lmaydi.
 */
export async function saveVisitLocal(input: {
  client: string;
  client_name: string;
  result: 'SOTUV' | 'SOTUVSIZ' | 'YOPIQ';
  note: string;
  clientUuid: string;
  latitude?: string;
  longitude?: string;
}): Promise<string> {
  const uuid = await enqueue(
    'visit',
    {
      client: input.client,
      result: input.result,
      note: input.note,
      checked_in_at: new Date().toISOString(),
      latitude: input.latitude,
      longitude: input.longitude,
    },
    `Tashrif · ${input.client_name}`,
    input.clientUuid,
  );
  void pushOutbox();
  return uuid;
}

export type ReturnReason = 'BRAK' | 'MUDDAT' | 'KELISHMOVCHILIK';

/**
 * Mijozdan tovar qaytarishini AVVAL lokal outbox'ga yozadi (CLAUDE.md 4.2).
 * `restock` bo'lsa tovar mashinaga qaytadi — lokal qoldiq ham oshadi (4.3).
 * Sotilgandan ko'p qaytarish serverda tekshiriladi (CONFLICT bo'lib qaytadi).
 */
export async function saveSaleReturnLocal(input: {
  client: string;
  client_name: string;
  reason: ReturnReason;
  restock: boolean;
  lines: LocalSaleLine[];
  note?: string;
}): Promise<string> {
  const total = input.lines.reduce((s, l) => s + l.quantity * l.price, 0);
  // Navbat yozuvi va lokal qoldiq — bitta tranzaksiya: yarmi yozilib qolmasin (FE-114)
  const uuid = await db.transaction('rw', db.outbox, db.van_stock, db.clients, async () => {
    const id = await enqueue(
      'sale_return',
      {
        client: input.client,
        reason: input.reason,
        restock: input.restock,
        date: todayISO(),
        device_time: new Date().toISOString(),
        note: input.note ?? '',
        items: input.lines.map((l) => ({
          product: l.product,
          quantity: String(l.quantity),
          price: String(l.price),
          is_bonus: l.is_bonus ?? false,
        })),
      },
      `Qaytarish · ${input.client_name} · ${total.toLocaleString('ru-RU')} so'm`,
    );

    if (input.restock) {
      for (const line of input.lines) {
        const vs = await db.van_stock.get(line.product);
        if (vs) {
          await db.van_stock.update(line.product, { quantity: vs.quantity + line.quantity });
        }
      }
    }
    return id;
  });

  void pushOutbox();
  return uuid;
}

export async function localVanQty(productId: string): Promise<number> {
  const vs = await db.van_stock.get(productId);
  return vs?.quantity ?? 0;
}

/* ------------------------------------------------------------ Buyurtma (v4 T1) */

export interface LocalOrderLine {
  product: string;
  product_name: string;
  quantity: number;
  price: number;
  is_bonus?: boolean | undefined;
  unit_mode?: 'base' | 'package' | undefined;
  package_count?: number | undefined;
  package_type?: string | undefined;
  pack_quantity?: number | undefined;
  unit_name?: string | undefined;
}

/**
 * Buyurtmani (zakazni) AVVAL lokal outbox'ga yozadi (CLAUDE.md 4.2).
 * Qoldiq tekshiruvi yo'q — buyurtma va'da, tovar keyin yuklanadi.
 */
export async function saveOrderLocal(input: {
  client: string;
  client_name: string;
  payment_intent?: 'NAQD' | 'PLASTIK' | 'OTKAZMA' | 'QARZ' | 'ARALASH' | '';
  desired_date?: string | null;
  note?: string;
  lines: LocalOrderLine[];
}): Promise<string> {
  const total = input.lines.reduce((s, l) => s + l.quantity * l.price, 0);
  const uuid = await enqueue(
    'order_create',
    {
      client: input.client,
      payment_intent: input.payment_intent ?? '',
      desired_date: input.desired_date ?? undefined,
      note: input.note ?? '',
      date: todayISO(),
      device_time: new Date().toISOString(),
      place: true,
      items: input.lines.map((l) => ({
        product: l.product,
        quantity: String(l.quantity),
        price: String(l.price),
        is_bonus: l.is_bonus ?? false,
      })),
    },
    `Buyurtma · ${input.client_name} · ${total.toLocaleString('ru-RU')} so'm`,
  );
  void pushOutbox();
  return uuid;
}

/**
 * Buyurtmani yetkazish → outbox'ga `order_fulfill` (server Sale yaratadi).
 * Lokal mashina qoldig'ini darhol kamaytiradi (4.3).
 */
export async function fulfillOrderLocal(input: {
  order: string;
  client?: string | undefined;
  client_name: string;
  payment_type: 'NAQD' | 'PLASTIK' | 'OTKAZMA' | 'QARZ' | 'ARALASH';
  paid_amount?: number;
  due_date?: string | null;
  note?: string;
  lines: Array<{ item: string; product: string; delivered_quantity: number; price?: number }>;
  latitude?: string;
  longitude?: string;
}): Promise<string> {
  const total = input.lines.reduce(
    (s, l) => s + l.delivered_quantity * (l.price ?? 0),
    0,
  );
  const needsDue =
    input.payment_type === 'QARZ' || input.payment_type === 'ARALASH';
  // Navbat yozuvi, buyurtma holati va lokal qoldiq — bitta tranzaksiya (FE-114)
  const uuid = await db.transaction(
    'rw',
    db.outbox,
    db.van_stock,
    db.clients,
    db.orders,
    async () => {
      const id = await enqueue(
        'order_fulfill',
        {
          order: input.order,
          // server e'tiborsiz qoldiradi; offline avans deltasini qayta hisoblash uchun
          ...(input.client ? { client: input.client } : {}),
          payment_type: input.payment_type,
          paid_amount:
            input.payment_type === 'ARALASH' ? String(input.paid_amount ?? 0) : undefined,
          due_date: needsDue ? (input.due_date ?? undefined) : undefined,
          note: input.note ?? '',
          date: todayISO(),
          device_time: new Date().toISOString(),
          latitude: input.latitude,
          longitude: input.longitude,
          lines: input.lines.map((l) => ({
            item: l.item,
            // server e'tiborsiz qoldiradi; lokal qoldiqni qayta hisoblash uchun (FE-102)
            product: l.product,
            delivered_quantity: String(l.delivered_quantity),
            ...(l.price != null ? { price: String(l.price) } : {}),
          })),
        },
        `Yetkazish · ${input.client_name} · ${total.toLocaleString('ru-RU')} so'm`,
      );

      await db.orders.delete(input.order);
      await applyLocalSaleEffects(
        input.client,
        input.lines.map((l) => ({ product: l.product, qty: l.delivered_quantity })),
        total,
      );
      return id;
    },
  );

  void pushOutbox();
  return uuid;
}
