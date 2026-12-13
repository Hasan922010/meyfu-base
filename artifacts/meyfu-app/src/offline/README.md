# offline/

Offline-first yadro (CLAUDE.md 4):

- `db.ts` — Dexie sxemasi (`products`, `clients`, `van_stock`, `orders`, `debts`, `outbox`, `meta`)
- `outbox.ts` — outbox pattern, FIFO, exponential backoff va terminal xatolar
- `actions.ts` — lokal saqlash va keshni atomik yangilash (`saveSaleLocal`, `saveDebtPaymentLocal`, `fulfillOrderLocal` va h.k.)
- `sync.ts` — `bulk-sync` bilan yuborish (`SYNC_CHUNK = 50`), referensiya pull (`pullReferenceData`)
- `session.ts` — foydalanuvchi almashganda/chiqqanda keshni tozalash (`watchAuthSession`)
- `useSync.ts` — online/offline/navbat holati hooki (`SyncBadge` / `SyncPage` uchun)
