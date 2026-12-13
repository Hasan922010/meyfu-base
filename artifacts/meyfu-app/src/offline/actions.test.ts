import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('./sync', () => ({ pushOutbox: vi.fn(() => Promise.resolve()) }));

import { fulfillOrderLocal, saveOrderLocal, saveSaleLocal, saveSaleReturnLocal } from './actions';
import { db } from './db';

const LINE = { product: 'p1', product_name: 'Ariel 3kg', quantity: 2, price: 45000 };

beforeEach(async () => {
  await db.outbox.clear();
  await db.van_stock.clear();
  await db.van_stock.put({
    product: 'p1', product_name: 'Ariel 3kg', product_sku: 'A3', unit: 'dona', quantity: 5,
  });
});

describe('saveSaleReturnLocal — mijozdan qaytarish (B3)', () => {
  it("outbox'ga sale_return operatsiyasini yozadi", async () => {
    const uuid = await saveSaleReturnLocal({
      client: 'c1', client_name: 'Do‘kon', reason: 'BRAK', restock: true, lines: [LINE],
    });

    const op = await db.outbox.get(uuid);
    expect(op?.type).toBe('sale_return');
    expect(op?.payload).toMatchObject({
      client: 'c1', reason: 'BRAK', restock: true,
      items: [{ product: 'p1', quantity: '2', price: '45000' }],
    });
  });

  it('restock=true — mashina qoldig‘i lokal oshadi', async () => {
    await saveSaleReturnLocal({
      client: 'c1', client_name: 'Do‘kon', reason: 'MUDDAT', restock: true, lines: [LINE],
    });

    expect((await db.van_stock.get('p1'))?.quantity).toBe(7);
  });

  it('restock=false (brak) — qoldiq o‘zgarmaydi', async () => {
    await saveSaleReturnLocal({
      client: 'c1', client_name: 'Do‘kon', reason: 'BRAK', restock: false, lines: [LINE],
    });

    expect((await db.van_stock.get('p1'))?.quantity).toBe(5);
  });
});

describe('saveOrderLocal — qadoq va dona hisob-kitobi', () => {
  it('qadoqda olingan tovarning umumiy soni va summasini outboxga yozadi', async () => {
    // 10 karopka * 12 dona = 120 dona, har biri 25 000 so'm = 3 000 000 so'm
    const uuid = await saveOrderLocal({
      client: 'c1',
      client_name: 'Supermarket',
      lines: [
        {
          product: 'p1',
          product_name: 'Yuvish kukuni',
          quantity: 120, // 10 * 12
          price: 25000,
          unit_mode: 'package',
          package_count: 10,
          package_type: 'karopka',
          pack_quantity: 12,
          unit_name: 'dona',
        },
      ],
    });

    const op = await db.outbox.get(uuid);
    expect(op?.type).toBe('order_create');
    expect(op?.summary).toMatch(/3[\s\u00a0]000[\s\u00a0]000/);
    expect(op?.payload).toMatchObject({
      client: 'c1',
      items: [{ product: 'p1', quantity: '120', price: '25000' }],
    });
  });
});

describe('saveSaleLocal — lokal avans qoldig‘ini kamaytirish', () => {
  it('sotuv saqlanganda lokal mijoz avansidan yechadi', async () => {
    await db.clients.clear();
    await db.clients.put({
      id: 'c1',
      name: 'Do‘kon',
      owner_name: '',
      phone: '',
      address: '',
      route: null,
      debt_limit: '0',
      current_debt: '0',
      advance_balance: '100000.00',
      is_blocked: false,
    });

    await saveSaleLocal({
      client: 'c1',
      client_name: 'Do‘kon',
      payment_type: 'NAQD',
      lines: [LINE], // 2 * 45000 = 90000
    });

    const updated = await db.clients.get('c1');
    expect(updated?.advance_balance).toBe('10000.00');
  });

  it("fulfillOrderLocal buyurtmani db.orders dan o'chiradi (offline dublikat bo'lmasin)", async () => {
    await db.orders.clear();
    await db.orders.put({
      id: 'ord-1',
      number: 'ZAK-1',
      client: 'c1',
      client_name: 'Do‘kon',
      status: 'LOADED',
      status_display: 'Yuklangan',
      payment_intent: 'NAQD',
      total_amount: '90000',
      taken_by_name: 'Agent',
      items: [],
    });

    await fulfillOrderLocal({
      order: 'ord-1',
      client: 'c1',
      client_name: 'Do‘kon',
      payment_type: 'NAQD',
      lines: [{ item: 'i1', product: 'p1', delivered_quantity: 2, price: 45000 }],
    });

    expect(await db.orders.get('ord-1')).toBeUndefined();
    expect((await db.van_stock.get('p1'))?.quantity).toBe(3);
  });
});
