import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const ordersApi = vi.hoisted(() => ({
  list: vi.fn(),
  forLoading: vi.fn(),
  buildLoading: vi.fn(),
}));
const warehouseApi = vi.hoisted(() => ({
  warehouses: vi.fn(),
  stock: vi.fn(),
}));
const authApi = vi.hoisted(() => ({
  staff: vi.fn(),
}));

vi.mock('@/shared/api/orders', () => ({ ordersApi }));
vi.mock('@/shared/api/warehouse', () => ({ warehouseApi }));
vi.mock('@/shared/api/users', () => ({ authApi }));
vi.mock('@/shared/lib/permissions', () => ({
  useCan: () => true,
}));

import { OrdersPage } from './OrdersPage';

const page = <T,>(results: T[]) => ({
  count: results.length,
  next: null,
  previous: null,
  results,
});

describe('OrdersPage — Yuklamaga yig‘ishda ko‘p ombor tanlash', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ordersApi.list.mockResolvedValue(page([]));
    ordersApi.forLoading.mockResolvedValue([
      {
        id: 'o1',
        number: 'ZAK-2026-0001',
        client_name: "Baraka do'koni",
        taken_by_name: 'Ali',
        total_amount: '150000',
        status: 'APPROVED',
        items: [
          { id: 'oi1', product: 'p1', product_name: 'Kukun 3kg', unit_name: 'xalta', quantity: '5' },
          { id: 'oi2', product: 'p2', product_name: 'Gel 1L', unit_name: 'dona', quantity: '4' },
        ],
      },
    ]);
    warehouseApi.warehouses.mockResolvedValue(
      page([
        { id: 'w1', name: 'Ombor 1' },
        { id: 'w2', name: 'Ombor 2' },
      ]),
    );
    warehouseApi.stock.mockResolvedValue(
      page([
        { warehouse: 'w1', product: 'p1', available_quantity: '10.000' },
        { warehouse: 'w2', product: 'p2', available_quantity: '8.000' },
      ]),
    );
    authApi.staff.mockResolvedValue([{ id: 'd1', full_name: 'Sardor', role: 'DISTRIBUTOR' }]);
    ordersApi.buildLoading.mockResolvedValue({});
  });

  it('bir nechta omborni tanlab har bir mahsulotni qoldig‘i bor ombordan chiqim qiladi', async () => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    render(
      <MemoryRouter>
        <QueryClientProvider client={client}>
          <OrdersPage />
        </QueryClientProvider>
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Yuklamaga yig‘ish' }));
    await screen.findByText('ZAK-2026-0001');

    fireEvent.change(screen.getByLabelText('Xodim'), { target: { value: 'd1' } });
    fireEvent.click(screen.getByRole('button', { name: '+ Ombor 1' }));
    fireEvent.click(screen.getByRole('button', { name: '+ Ombor 2' }));

    const checkbox = screen.getByRole('checkbox');
    fireEvent.click(checkbox);

    await screen.findByText('Yig‘iladigan mahsulotlar va ombor taqsimoti');
    expect(await screen.findByLabelText('Kukun 3kg — ombor 1')).toHaveValue('w1');
    expect(await screen.findByLabelText('Gel 1L — ombor 1')).toHaveValue('w2');

    fireEvent.click(screen.getByRole('button', { name: 'Yuklama yig‘ish (1)' }));

    await waitFor(() =>
      expect(ordersApi.buildLoading).toHaveBeenCalledWith({
        distributor: 'd1',
        warehouse: 'w1',
        warehouses: ['w1', 'w2'],
        allocations: [
          { product: 'p1', warehouse: 'w1', quantity: '5' },
          { product: 'p2', warehouse: 'w2', quantity: '4' },
        ],
        order_ids: ['o1'],
      }),
    );
  });
});
