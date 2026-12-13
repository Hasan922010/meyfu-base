import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const clientsApi = vi.hoisted(() => ({
  list: vi.fn(),
  recordAdvance: vi.fn(),
  openingBalance: vi.fn(),
}));
const debtsApi = vi.hoisted(() => ({
  byClient: vi.fn(),
}));
const saveDebtPaymentLocal = vi.hoisted(() => vi.fn());

vi.mock('@/shared/api/clients', () => ({ clientsApi }));
vi.mock('@/shared/api/debts', () => ({ debtsApi }));
vi.mock('@/offline/actions', () => ({ saveDebtPaymentLocal }));
vi.mock('@/offline/useSync', () => ({
  useSync: () => ({ online: true, pending: 0 }),
}));
vi.mock('@/shared/store/authStore', () => ({
  useAuthStore: (sel: (s: { user: { role: string; can_collect_debts: boolean } }) => unknown) =>
    sel({ user: { role: 'WAREHOUSE', can_collect_debts: true } }),
}));
vi.mock('./CheckInSheet', () => ({ CheckInSheet: () => null }));
vi.mock('./NewClientModal', () => ({ NewClientModal: () => null }));

import { MyClientsPage } from './MyClientsPage';

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <MyClientsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  clientsApi.list.mockResolvedValue({
    results: [
      {
        id: 'cl-1',
        name: 'Baraka Market',
        owner_name: 'Anvar',
        phone: '+998901112233',
        address: 'Chilonzor',
        current_debt: '120000.00',
        advance_balance: '50000.00',
        is_blocked: false,
      },
    ],
  });
  clientsApi.recordAdvance.mockResolvedValue({
    id: 'cl-1',
    advance_balance: '150000.00',
  });
  clientsApi.openingBalance.mockResolvedValue({ id: 'debt-1' });
  debtsApi.byClient.mockResolvedValue({
    count: 1,
    pages: 1,
    results: [
      {
        client: 'cl-1',
        client_name: 'Baraka Market',
        client_phone: '+998901112233',
        debt_count: 2,
        amount: '120000.00',
        paid_amount: '0.00',
        remaining: '120000.00',
        due_date: '2026-11-30',
        status: 'ACTIVE',
        status_display: 'Faol',
        primary_debt_id: 'd1',
      },
    ],
  });
  saveDebtPaymentLocal.mockResolvedValue('pay-uuid-1');
});

describe('MyClientsPage — omborchi uchun ortiqcha to‘lov (avans)', () => {
  it('mijoz avansini ko‘rsatadi va yangi avans yozadi', async () => {
    renderPage();

    expect(await screen.findByText('Baraka Market')).toBeInTheDocument();
    expect(screen.getByText(/Avans: 50 000 so'm/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Ortiqcha to'lov \(avans\)/ }));
    expect(
      await screen.findByText("Ortiqcha to'lov (avans): Baraka Market"),
    ).toBeInTheDocument();

    const amountInput = screen.getByLabelText('Avans summasi');
    fireEvent.change(amountInput, { target: { value: '100000' } });

    fireEvent.click(screen.getByRole('button', { name: 'Avansni saqlash' }));

    await waitFor(() => {
      expect(clientsApi.recordAdvance).toHaveBeenCalledWith('cl-1', {
        amount: '100000',
        payment_type: 'NAQD',
      });
    });
  });

  it('mijozga eski qarz (+) kiritadi', async () => {
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: 'Eski qarz (+)' }));
    expect(
      await screen.findByText('Eski qarz kiritish: Baraka Market'),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Qarz summasi'), {
      target: { value: '75000' },
    });
    fireEvent.change(
      screen.getByPlaceholderText('Izoh (masalan: eski qolib ketgan qarz)'),
      { target: { value: 'Eski qarz' } },
    );

    fireEvent.click(screen.getByRole('button', { name: 'Qarzni saqlash' }));

    await waitFor(() => {
      expect(clientsApi.openingBalance).toHaveBeenCalledWith({
        client: 'cl-1',
        amount: '75000',
        note: 'Eski qarz',
      });
    });
  });

  it('eski qarz modalini yopib qayta ochganda avvalgi xato tozalanadi', async () => {
    clientsApi.openingBalance.mockRejectedValueOnce(new Error('Xato yuz berdi'));
    renderPage();

    fireEvent.click(await screen.findByRole('button', { name: 'Eski qarz (+)' }));
    fireEvent.change(screen.getByLabelText('Qarz summasi'), {
      target: { value: '50000' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Qarzni saqlash' }));

    expect(await screen.findByText('Xato yuz berdi')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Yopish' }));
    fireEvent.click(screen.getByRole('button', { name: 'Eski qarz (+)' }));

    expect(screen.queryByText('Xato yuz berdi')).not.toBeInTheDocument();
  });

  it("mijozlar ro'yxatidan mijozni tanlab qarz to'lovini qabul qiladi va summani guruhlab ko'rsatadi", async () => {
    renderPage();

    expect(await screen.findByText('Mijozlarimdan jami qarzdorlik')).toBeInTheDocument();
    expect(await screen.findByText("120 000 so'm")).toBeInTheDocument();
    expect(screen.getByText('Jami mijoz haqdorligi (avans)')).toBeInTheDocument();
    expect(screen.getByText("50 000 so'm")).toBeInTheDocument();

    fireEvent.click(await screen.findByRole('button', { name: "To'lov qabul qilish" }));
    expect(
      await screen.findByText("To'lov qabul qilish: Baraka Market"),
    ).toBeInTheDocument();

    const amountInput = await screen.findByLabelText("To'lov summasi");
    expect(amountInput).toHaveValue('120 000');
    fireEvent.change(amountInput, { target: { value: '' } });
    expect(amountInput).toHaveValue('');
    fireEvent.change(amountInput, { target: { value: '1000000' } });
    expect(amountInput).toHaveValue('1 000 000');
    fireEvent.change(amountInput, { target: { value: '50000' } });
    expect(amountInput).toHaveValue('50 000');

    fireEvent.click(screen.getByRole('button', { name: "To'lovni qabul qilish" }));

    await waitFor(() => {
      expect(saveDebtPaymentLocal).toHaveBeenCalledWith({
        client: 'cl-1',
        client_name: 'Baraka Market',
        client_phone: '+998901112233',
        amount: 50000,
        payment_type: 'NAQD',
      });
    });
    expect(await screen.findByText("To'lov saqlandi")).toBeInTheDocument();
  });

  it('jami haqdorlik ustiga bosilganda faqat haqdor mijozlarni filterlaydi', async () => {
    clientsApi.list.mockResolvedValueOnce({
      results: [
        {
          id: 'cl-1',
          name: 'Baraka Market',
          owner_name: 'Anvar',
          phone: '+998901112233',
          address: 'Chilonzor',
          current_debt: '0.00',
          advance_balance: '50000.00',
          is_blocked: false,
        },
        {
          id: 'cl-2',
          name: 'Qarzdor Do‘kon',
          owner_name: 'Bobur',
          phone: '+998902223344',
          address: 'Yunusobod',
          current_debt: '90000.00',
          advance_balance: '0.00',
          is_blocked: false,
        },
      ],
    });
    renderPage();

    expect(await screen.findByText('Baraka Market')).toBeInTheDocument();
    expect(screen.getByText('Qarzdor Do‘kon')).toBeInTheDocument();

    const advanceBtn = screen.getByRole('button', { name: /Jami mijoz haqdorligi \(avans\)/i });
    expect(advanceBtn).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(advanceBtn);

    expect(advanceBtn).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('Baraka Market')).toBeInTheDocument();
    expect(screen.queryByText('Qarzdor Do‘kon')).not.toBeInTheDocument();

    fireEvent.click(advanceBtn);
    expect(advanceBtn).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText('Qarzdor Do‘kon')).toBeInTheDocument();
  });
});
