import { describe, expect, it } from 'vitest';

import {
  amountDigits,
  dateShort,
  groupThousands,
  intQty,
  money,
  numberToWordsUz,
  packConversionLabel,
  plainIntQty,
  plainQty,
  productUnitLabel,
  qty,
} from './format';

describe('groupThousands', () => {
  it('3 xonadan bo‘sh joy bilan ajratadi', () => {
    expect(groupThousands('1250000')).toBe('1 250 000');
    expect(groupThousands('999')).toBe('999');
    expect(groupThousands('1000')).toBe('1 000');
  });
});

describe('money', () => {
  it('butun songacha yaxlitlaydi va "so‘m" qo‘shadi', () => {
    expect(money(1250000)).toBe("1 250 000 so'm");
    expect(money('12500.49')).toBe("12 500 so'm");
    expect(money('12500.5')).toBe("12 501 so'm");
  });

  it('manfiy summada minus belgisi', () => {
    expect(money(-15000)).toBe("−15 000 so'm");
  });

  it('yarim yuqoriga yaxlitlaydi (backend money_round bilan bir yo‘nalish, CALC-001)', () => {
    // backend: SaleItem.amount = "31876.28" → foydalanuvchiga butun so‘m
    expect(money('31876.28')).toBe("31 876 so'm");
    expect(money('0.5')).toBe("1 so'm");
    expect(money('2.5')).toBe("3 so'm");
  });

  it('NaN da xom qiymatni qaytaradi', () => {
    expect(money('abc')).toBe('abc');
  });

  it('nol', () => {
    expect(money(0)).toBe("0 so'm");
  });
});

describe('qty', () => {
  it('kasr qismni saqlaydi, ortiqcha nollarni oladi', () => {
    expect(qty(3)).toBe('3');
    expect(qty(2.5)).toBe('2.5');
    expect(qty('12.500')).toBe('12.5');
    expect(qty(1000.25)).toBe('1 000.25');
  });

  it('intQty va plainIntQty ombor sonlarini butun int ko‘rinishida qaytaradi', () => {
    expect(intQty('12.000')).toBe('12');
    expect(intQty(1250.4)).toBe('1 250');
    expect(intQty(-20)).toBe('−20');
    expect(plainIntQty('15.000')).toBe('15');
  });
});

describe('numberToWordsUz', () => {
  it('asosiy holatlar', () => {
    expect(numberToWordsUz(0)).toBe('nol');
    expect(numberToWordsUz(1)).toBe('bir');
    expect(numberToWordsUz(1000)).toBe('ming');
    expect(numberToWordsUz(1250000)).toBe('bir million ikki yuz ellik ming');
  });

  it('manfiy', () => {
    expect(numberToWordsUz(-5)).toBe('minus besh');
  });
});

describe('dateShort', () => {
  it('ISO sanani dd.MM.yyyy ko‘rinishiga keltiradi', () => {
    expect(dateShort('2026-09-09T10:00:00Z')).toMatch(/^\d{2}\.\d{2}\.\d{4}$/);
  });

  it('noto‘g‘ri sanada xom qiymat', () => {
    expect(dateShort('salom')).toBe('salom');
  });
});

describe('amountDigits', () => {
  it('serverdan kelgan decimal summaning kasr qismini tashlaydi (x100 bo‘lib ketmaydi)', () => {
    expect(amountDigits('30000.00')).toBe('30000');
    expect(amountDigits('2500000.50')).toBe('2500000');
  });

  it('foydalanuvchi yozgan guruhlangan raqamdan faqat raqamlarni qoldiradi', () => {
    expect(amountDigits('1 250 000')).toBe('1250000');
    expect(amountDigits('-150000')).toBe('150000');
    expect(amountDigits('')).toBe('');
  });
});

describe('productUnitLabel va packConversionLabel', () => {
  it('xalta/quti ichidagi dona sonini to‘g‘ri formatlaydi, bir xil birlikda null qaytaradi', () => {
    expect(
      productUnitLabel({ pack_quantity: '10', package_type: 'quti', unit_name: 'dona' }),
    ).toBe('quti');
    expect(
      packConversionLabel({ pack_quantity: '10', package_type: 'xalta', unit_name: 'dona' }),
    ).toBe('1 xalta = 10 dona');
    expect(
      packConversionLabel({ pack_quantity: '24', package_type: 'quti', unit_name: 'dona' }),
    ).toBe('1 quti = 24 dona');
    expect(
      packConversionLabel({ pack_quantity: '10', package_type: '', unit_name: 'xalta' }),
    ).toBeNull();
    expect(
      packConversionLabel({ pack_quantity: '10', package_type: 'quti', unit_name: 'quti' }),
    ).toBeNull();
    expect(
      packConversionLabel({ pack_quantity: '1', package_type: 'xalta', unit_name: 'dona' }),
    ).toBeNull();
  });
});

describe('plainQty', () => {
  it('input uchun ortiqcha kasr nollarini oladi', () => {
    expect(plainQty('1.000')).toBe('1');
    expect(plainQty('20.000')).toBe('20');
    expect(plainQty('2.500')).toBe('2.5');
    expect(plainQty('')).toBe('');
  });
});

describe('Toshkent vaqti — audit FE-108', async () => {
  const { dateShort, dateTimeShort, timeShort } = await import('./format');

  it('faqat sana qurilma zonasidan qat’i nazar o‘sha kun', () => {
    expect(dateShort('2026-09-30')).toBe('30.09.2026');
  });

  it('UTC vaqtni Toshkentga (+05:00) o‘giradi', () => {
    expect(timeShort('2026-09-30T20:15:00Z')).toBe('01:15');
    expect(dateTimeShort('2026-09-30T20:15:00Z')).toBe('01.10.2026 01:15');
  });
});
