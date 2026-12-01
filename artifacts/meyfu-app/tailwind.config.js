/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // CLAUDE.md 20 — rang tizimi
        brand: {
          DEFAULT: '#4f46e5', // indigo
          fg: '#ffffff',
        },
        success: '#166534', // kirim / muvaffaqiyat — yashil (WCAG AA >=4.5:1)
        expense: '#c2410c', // xarajat — to'q sariq (WCAG AA >=4.5:1)
        danger: '#dc2626', // xato / qarz — qizil
        pending: '#92400e', // kutilmoqda — to'q sariq/amber (WCAG AA >=4.5:1)
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
