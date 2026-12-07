// CLAUDE.md 20: valyuta "1 250 000 so'm", sana dd.MM.yyyy

/** Butun qismni 3 xonadan bo'sh joy bilan ajratadi: 1250000 -> "1 250 000". */
export function groupThousands(intPart: string): string {
  return intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
}

/**
 * Pul qiymatining butun so'm raqamlari: "30000.00" -> "30000", "1 250 000" -> "1250000".
 * Kasr qismi avval kesiladi — aks holda nuqta o'chib, summa 100 barobar bo'lib qoladi.
 */
export function amountDigits(value: string): string {
  return value.split('.')[0]!.replace(/\D/g, '');
}

const _ONES = [
  '', 'bir', 'ikki', 'uch', "to'rt", 'besh', 'olti', 'yetti', 'sakkiz', "to'qqiz",
];
const _TENS = [
  '', "o'n", 'yigirma', "o'ttiz", 'qirq', 'ellik', 'oltmish', 'yetmish',
  'sakson', "to'qson",
];
const _SCALES = ['', 'ming', 'million', 'milliard', 'trillion'];

function _under1000(n: number): string {
  const out: string[] = [];
  const h = Math.floor(n / 100);
  const rest = n % 100;
  if (h) out.push(h === 1 ? 'yuz' : `${_ONES[h]} yuz`);
  const t = Math.floor(rest / 10);
  const o = rest % 10;
  if (t) out.push(_TENS[t] as string);
  if (o) out.push(_ONES[o] as string);
  return out.join(' ');
}

/** Sonni o'zbekcha so'z bilan: 1250000 -> "bir million ikki yuz ellik ming". */
export function numberToWordsUz(value: number): string {
  let n = Math.floor(Math.abs(value));
  if (n === 0) return 'nol';
  const groups: number[] = [];
  while (n > 0) {
    groups.push(n % 1000);
    n = Math.floor(n / 1000);
  }
  const parts: string[] = [];
  for (let i = groups.length - 1; i >= 0; i--) {
    const g = groups[i] ?? 0;
    if (g === 0) continue;
    const scale = _SCALES[i] ?? '';
    if (scale === 'ming' && g === 1) parts.push('ming');
    else parts.push(scale ? `${_under1000(g)} ${scale}` : _under1000(g));
  }
  return (value < 0 ? 'minus ' : '') + parts.join(' ');
}

/**
 * Pul summasi. So'mda tiyin ishlatilmaydi — butun songacha yaxlitlanadi.
 * Lokaldan mustaqil (ICU ajratgichlariga bog'liq emas).
 */
export function money(value: string | number): string {
  const n = typeof value === 'string' ? Number(value) : value;
  if (Number.isNaN(n)) return String(value);
  const sign = n < 0 ? '−' : '';
  return `${sign}${groupThousands(String(Math.round(Math.abs(n))))} so'm`;
}

/**
 * Input maydoni uchun miqdor: "1.000" -> "1", "2.500" -> "2.5". Number input
 * "1.000" ni lokalga qarab "1,000" ko'rsatadi — bu "ming" deb o'qiladi (audit m4).
 */
export function plainQty(value: string): string {
  const n = Number(value);
  return value === '' || Number.isNaN(n) ? value : String(n);
}

/** Input maydoni uchun butun miqdor: "12.000" -> "12". */
export function plainIntQty(value: string | number): string {
  if (value === '') return '';
  const n = typeof value === 'string' ? Number(value) : value;
  return Number.isNaN(n) ? String(value) : String(Math.round(n));
}

/** Ombor kirim-chiqimi uchun butun son ko'rinishi: 1200 -> "1 200". */
export function intQty(value: string | number): string {
  const n = typeof value === 'string' ? Number(value) : value;
  if (Number.isNaN(n)) return String(value);
  const sign = n < 0 ? '−' : '';
  return `${sign}${groupThousands(String(Math.round(Math.abs(n))))}`;
}

/** Miqdor — kasr qism bo'lsa saqlanadi (masalan kg): 3 -> "3", 2.5 -> "2.5". */
export function qty(value: string | number): string {
  const n = typeof value === 'string' ? Number(value) : value;
  if (Number.isNaN(n)) return String(value);
  const sign = n < 0 ? '−' : '';
  const parts = Math.abs(n).toFixed(3).replace(/\.?0+$/, '').split('.');
  const int = parts[0] ?? '0';
  const frac = parts[1];
  return `${sign}${groupThousands(int)}${frac ? `.${frac}` : ''}`;
}

/** Barcha sana/vaqtlar Toshkent vaqtida (CLAUDE.md 5.4) — qurilma zonasidan qat'i nazar. */
export const TIME_ZONE = 'Asia/Tashkent';

const dateFmt = new Intl.DateTimeFormat('ru-RU', {
  timeZone: TIME_ZONE,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
});
const timeFmt = new Intl.DateTimeFormat('ru-RU', {
  timeZone: TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
});

const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** `dd.MM.yyyy`. Faqat sana ("2026-09-30") vaqt zonasiga bog'lanmaydi —
 * `new Date()` uni UTC yarim tunda o'qib, g'arbiy zonalarda kechagi kunni berardi. */
export function dateShort(iso: string): string {
  const m = DATE_ONLY.exec(iso);
  if (m) return `${m[3]}.${m[2]}.${m[1]}`;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return dateFmt.format(d);
}

/** `HH:mm` Toshkent vaqtida. */
export function timeShort(iso: string | Date): string {
  const d = iso instanceof Date ? iso : new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return timeFmt.format(d);
}

/** `dd.MM.yyyy HH:mm` Toshkent vaqtida. */
export function dateTimeShort(iso: string | Date): string {
  const d = iso instanceof Date ? iso : new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return `${dateFmt.format(d)} ${timeFmt.format(d)}`;
}

/** Mahsulotning asosiy ko'rinadigan birligi (karopka / xalta / dona). */
export function productUnitLabel(item?: {
  pack_quantity?: string | number | undefined;
  package_type?: string | undefined;
  unit_name?: string | undefined;
  product_unit?: string | undefined;
  unit?: string | undefined;
}): string {
  const packQty = Number(item?.pack_quantity) || 1;
  const packType = item?.package_type?.trim();
  if (packQty > 1 && packType) return packType;
  return (
    item?.unit_name?.trim() ||
    item?.product_unit?.trim() ||
    item?.unit?.trim() ||
    packType ||
    'dona'
  );
}

/** Qadoqdagi ichki son tenglamasini ko'rsatadi (masalan "1 xalta = 10 dona"). Bir xil birlikda null. */
export function packConversionLabel(item?: {
  pack_quantity?: string | number | undefined;
  package_type?: string | undefined;
  unit_name?: string | undefined;
  product_unit?: string | undefined;
  unit?: string | undefined;
}): string | null {
  const packQty = Math.round(Number(item?.pack_quantity) || 1);
  if (packQty <= 1) return null;
  const outer = productUnitLabel(item).trim();
  const inner =
    item?.unit_name?.trim() ||
    item?.product_unit?.trim() ||
    item?.unit?.trim() ||
    '';
  if (!inner || outer.toLowerCase() === inner.toLowerCase()) return null;
  return `1 ${outer} = ${packQty} ${inner}`;
}

/** Buyurtma/kirim miqdorini mahsulotning o'z birligida ko'rsatadi. */
export function formatOrderQty(
  rawQty: string | number,
  item?: {
    pack_quantity?: string | number | undefined;
    package_type?: string | undefined;
    unit_name?: string | undefined;
    product_unit?: string | undefined;
    unit?: string | undefined;
  },
): string {
  const q = Number(rawQty) || 0;
  if (q === 0) return '0';
  return `${intQty(q)} ${productUnitLabel(item)}`;
}
