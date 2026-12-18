# MeyFu (`meyfu-base`) — Seans Xotirasi va Davomiylik Xaritasi (Session State)

> **Maqsad:** Har bir yangi AI seansida agent loyiha qayerdan kelganini, oxirgi marta nimalar bajarilganini, hozirgi texnik holatni va navbatdagi vazifalarni qayerdan davom ettirish kerakligini darhol bilishi uchun yagona haqiqat manbai (Single Source of Truth).

---

## 1. Qayerdan Keldik (Bajarilgan Bosqichlar va Tarix)

1. **MVP + 2-faza + 3-faza + v5 (100% Parity):**
   - Katalog, ombor (kirim, qoldiq, harakat jurnali, inventarizatsiya, ko'chirish), mijoz/marshrut, yuklama, offline sotuv (`Dexie` + `outbox`), buyurtma (zakaz), kun yopish (`DayClose`), xarajat va hamyon (`DistributorWallet`), qarzdorlik va kassa (`CashTransaction`), OCR naklit, Telegram bot, ikki bosqichli maosh (`Payroll`), 360° xodim kartasi, ABC / P&L hisobotlari, PDF + muhr, 1C eksport, Bluetooth termal printer (ESC/POS), marshrut optimizatsiyasi, Excel import va filiallar ajratilishi (`branch` isolation) to'liq yakunlangan.
   - `replica/parity.md` bo'yicha **Parity: 100.0 / 100** (barcha 20 ta feature va 16/16 must-have bajarilgan).

2. **Oxirgi Hal Qilingan Muammolar (`replica/bugs.md`):**
   - **BUG-001 (Port to'qnashuvi):** Ubuntu Linux muhitida 8000-port OnlyOffice tomonidan band qilingani sababli `start.sh` va `frontend/vite.config.ts` da Django backend porti standart **`8001`** (`http://127.0.0.1:8001`), frontend porti **`5173`** (`http://localhost:5173`) etib sozlandi.
   - **BUG-002 (Admin Test Cleanup UI):** `frontend/src/pages/admin/TestCleanupSection.tsx` da brauzer parol menejeri `TOZALASH` maydoniga telefon raqamni yozib qo'ymasligi uchun `autoComplete` himoyalari va bir bosishda `TOZALASH` tugmasi qo'shildi.
   - **BUG-003 (Orphaned CashHandover & Mid-history Cleanup):** `backend/apps/core/services/test_cleanup.py` da avval o'chirilgan manba hujjatlari (`all_objects`) va o'rtadagi operatsiyalarni tozalaganda keyingi barcha operatsiyalarning `balance_after` qiymatlarini qayta hisoblash mantiqi qo'shildi (`backend/tests/test_admin_test_cleanup.py` — 30 ta test).

3. **O'rnatilgan Agent Skill'lar Ekotizimi:**
   - **Xotira va Seans Davomiyligi (`agentmemory` + `project-memory`):** `memory-discipline`, `handoff`, `session-history`, `recap`, `remember`, `recall`, `lesson`, `forget`, `commit-context`, `commit-history`, `project-memory`.
   - **Kod Sifati va Minimalizm (`ponytail`):** `ponytail`, `ponytail-audit`, `ponytail-debt`, `ponytail-gain`, `ponytail-help`, `ponytail-review`.
   - **Ixtisoslashgan Agentlar (`agency-agents`):** Muhandislik, dizayn, xavfsizlik, testlash, mahsulot va boshqaruv bo'yicha to'liq ixtisoslashgan agent skill'lari.
   - **Replica & Security (`replica-*`, `security-audit`, `graphify`):** Arxitektura, dizayn, backend, test va audit skill'lari.

4. **Yangi Joriy Qilingan Funksiyalar (Tovarlar, Komissiyalar, Yuklama va Kamomad/Ortiqcha Hisoboti):**
   - **Yagona Tannarx:** Tovarlar profilida faqat `cost_price` (tannarx) qoldirildi, ortiqcha narx turlari formadan olib tashlandi.
   - **Bonus Tizimi:** Tovarlar uchun `has_bonus`, `bonus_trigger_qty`, `bonus_reward_qty` va `bonus_product` (o'zidan yoki boshqa tovardan) qo'shildi.
   - **Qadoq Birliklari:** Tovarlarga `package_type` (qop, xalta, pachka, karopka) va `pack_quantity` bog'landi.
   - **Tovar Komissiyasi va Oylik:** Har bir tovar profilida alohida `order_commission_rate` va `delivery_commission_rate` belgilandi, oylik maosh (`Payroll`) tovar foizlari bo'yicha yig'iladi. Xodim profilidagi umumiy komissiya foizlari kiritish maydonlari olib tashlandi.
   - **Yuklama Hujjati (PDF):** Buyurtmalardan yuklama yaratishda mijoz bilan kelishilgan buyurtma narxi olindi (`build_loading_from_orders`) hamda yuklama qog'ozining o'ng tomonida qalin shriftda Tarqatuvchi ismi va telefon raqami joylashtirildi.
   - **Kamomad va Ortiqcha Hisoboti:** `track_variance` bo'yicha belgilangan tovarlar sotuvida tannarxdan arzon (kamomad) yoki qimmat (ortiqcha) sotilganini ko'rsatuvchi hisobot va `PriceVarianceTab` jadvali joriy qilindi.

5. **Buyurtma Oluvchida Qadoq Birligi Bo'yicha Buyurtma Olish va Hisoblash (Mobile NewOrderPage):**
   - **Prompt Spetsifikatsiyasi:** `.agents/prompts/order-packaging-unit-spec.md` yaratildi.
   - **Dona vs Qadoq Tanlovi:** Qadoq ma'lumotlariga ega tovarlar (`pack_quantity > 1` yoki `package_type`) tanlanganda interfeysda "Dona (dona)" va "Qadoq (karopka — 12 dona)" tanlash tugmalari paydo bo'ladi.
   - **Avtomatik Hisob-kitob Formulasi:** Qadoq tanlanganda kiritilgan son qadoqlar soni deb olinadi va ekranda formula ko'rsatiladi: `10 karopka × 12 dona = 120 dona`, `120 dona × 25 000 so'm = 3 000 000 so'm`.
   - **Savat va Backend Muvofiqligi:** Savatda tovar qatori `10 karopka (120 dona) × 25 000 so'm = 3 000 000 so'm` deb ko'rsatiladi. `saveOrderLocal` va backend API ga asosiy o'lchov birligidagi to'liq miqdor (`quantity = 120`) uzatiladi, bu orqali ombor, yuklama va narxlar 100% to'g'ri hisoblanadi.
   - **Test Natijalari:** Frontend 217 ta test (`vitest`) barchasi muvaffaqiyatli, `tsc -b --noEmit` 0 xato, Backend 17 ta tegishli test o'tdi.

6. **Xavfsizlik Arxitekturasi va Himoya Qatlamlari Kuchaytirildi (`agency-security-architect`):**
   - **Hujjat:** `security_architecture_audit.md` xavfsizlik arxitekturasi va tahdidlar tahlili yaratildi.
   - **Haqiqiy Token Blacklisting:** `frontend/src/shared/api/auth.ts` dagi `logout()` funksiyasi orqali chiqishda refresh token backendga uzatilib, `rest_framework_simplejwt.token_blacklist` orqali darhol bekor qilinadigan qilindi.
   - **Admin Test Cleanup Scoped Throttling:** `TestCleanupExecuteView` ga `throttle_scope = "test_cleanup"` va `DEFAULT_THROTTLE_RATES` ga `"test_cleanup": "5/min"` qo'shilib, admin parolini brute-force qilish xavfi bartaraf etildi.
   - **Test Natijalari:** Backend 29 ta test (`test_auth.py`, `test_admin_test_cleanup.py`) va frontend 217 ta test 100% muvaffaqiyatli o'tdi.

7. **Frontend UI/UX Yangilanishi (`agency-frontend-developer`):**
   - **Komponentlar:** `UnitToggle.tsx` (Dona/Qadoq segmentli boshqaruv), `QuantityStepper.tsx` (48px ergonomik hisoblagich va tezkor raqamlar) hamda `PriceFormulaCard.tsx` (jonli hisoblash kartochkasi) yaratildi.
   - **Integratsiya:** `NewOrderPage.tsx` soddalashtirildi, `index.css` ga `.card-minimal` va micro-interaction animatsiyalari qo'shildi.
   - **Test Natijalari:** Frontend 51 ta test fayli, 222 ta test (`vitest`) barchasi muvaffaqiyatli, `tsc -b --noEmit` 0 xato.
   - **Sinxronizatsiya:** `artifacts/meyfu-app/` deploy nusxasi to'liq yangilandi.

8. **Mobil Yetkazish, Sotuv va Kun Yopish Ergonomikasi (`ux_architecture_design_system.md` to'liq joriy qilindi):**
   - **`SaleProductList.tsx`:** Tovar hisoblagich tugmalari to'liq ≥48px (`h-12 w-12`) ga keltirildi, van mahsulotlariga qadoq ko'rsatkichi (`1 karopka = 12 dona`) va `Package` placeholder ikonkasi qo'shildi.
   - **`NewSalePage.tsx`:** Qidiruv maydoni ikonkali qilindi, mijoz kartochkalari qarz holati bilan boyitildi, pastdagi panelda yashil Naqd tugmasi (`bg-emerald-600 min-h-[48px]`), to'lov ekranida 4 ta katta barmoqqa qulay variantlar (Naqd, Plastik, Qarzga, Aralash) hamda qarz muddati uchun tezkor chiplar (`+7 kun`, `+14 kun`, `+30 kun`) o'rnatildi.
   - **`MyOrdersPage.tsx` (FulfillScreen):** Yetkazish ekranida har bir tovar uchun -1/+1 hisoblagichlar va bir bosishda "Hammasi" to'ldirish tugmasi, yirik rangli to'lov tugmalari joriy qilindi.
   - **`DayCloseWizard.tsx`:** 3 bosqichli vizual stepper (1. Tovar -> 2. Pul -> 3. Tasdiq), tovarlarni qaytarishda "Hammasi" va "0 qoldirish" tugmalari, kassaga kutilgan summani bir bosishda kiritish ("Kutilgan summani qo'yish") va jonli kassa farqi ko'rsatkichi qo'shildi.
   - **Test Natijalari:** Yangi unit testlar yozildi (`NewSalePage.test.tsx`, `DayCloseWizard.test.tsx`, `MyOrdersPage.test.tsx`), jami frontend testlari: **54 ta test fayli, 226 ta test 100% muvaffaqiyatli**, `tsc -b --noEmit` 0 xato.
   - **Replit Sinxronizatsiyasi:** `artifacts/meyfu-app/` ga to'liq ko'chirildi va sinxronlandi.

9. **Yangi Sotishda Qadoq Bo'yicha Kiritish, Bepul Aksiya Bonusi va Tovar Harakati Hisoboti:**
   - **Qadoq Bo'yicha Sotish (`PackagingModal.tsx`, `SaleProductList.tsx`):** Yangi sotishda har bir mahsulot uchun dona yoki qadoq (qop, xalta, pachka, karopka) bo'yicha miqdorni kiritish, jonli hisoblash (`PriceFormulaCard`: masalan, `2 karopka × 12 dona = 24 dona`, `24 dona × 20 000 so'm = 480 000 so'm`), mashinadagi mavjud qoldiqqa cheklash va savatda `2 karopka (24 dona)` qilib ko'rsatish joriy qilindi.
   - **Aksiya / Bonus Tovarlar Bepul Berilishi va Qoldiq Ayirilishi:** `computePromotionalBonuses` orqali xarid hajmiga qarab tegishli bonus tovarlar avtomatik hisoblanadi, `NewSalePage.tsx` va `NewOrderPage.tsx` da bepul bonus banneri ko'rsatiladi va buyurtma/sotuvga `price: 0, is_bonus: true` bilan saqlanadi. Mashina va ombor qoldig'i bonus tovarlar uchun ham to'liq hisobdan chiqariladi.
   - **Tovar Harakati Hisoboti (`ProductMovementTab.tsx`, `product_movement.py`):** Admin panelda (`ReportsPage.tsx` -> "Tovar harakati (Sotuv / Bonus)") pullik sotuvlar (miqdor va summa), bepul aksiya bonuslari (miqdor va tannarx), jami ombor chiqimi va bonus ulushi bo'yicha batafsil hisobot va Excel (XLSX) eksporti yo'lga qo'yildi.
   - **Test Natijalari:** Frontend 57 ta test fayli, 235 ta test 100% muvaffaqiyatli (`tsc -b --noEmit` 0 xato). Backend `test_product_movement_and_bonus.py` 100% muvaffaqiyatli.
   - **Sinxronizatsiya:** `artifacts/meyfu-app/` deploy nusxasi to'liq yangilandi.

10. **Zero-Learning-Curve UI/UX va 5-Menyuli Arxitektura (`design-intuitive-ui`, `agency-ux-architect`):**
   - **`AdminLayout.tsx` (5 ta Mantiqiy Bo'lim):** 24 ta tarqoq menyu elementi 5 ta aniq biznes guruhiga birlashtirildi (1. Boshqaruv & Tahlil, 2. Ombor & Tovarlar, 3. Savdo & Yetkazish, 4. Moliya & Kassa, 5. Jamoa & Sozlamalar). Har bir guruh uchun rangli ikonka, qulay bo'lim sarlavhalari va real vaqtda tezkor menyu qidiruvi (`Search`) joriy qilindi.
   - **`MobileLayout.tsx` (5 ta Ergonomik Tab):** Pastki menyu qat'iy 5 ta tabga keltirildi (Bosh, Sotuv, Buyurtma, Hamyon, Mijozlar). O'rtadagi asosiy harakat tugmasi yashil kontrastda ajratildi, 52-56px qulay barmoq zonalari ta'minlandi.
   - **Mobil Bosh Sahifalar (`MobileHomePage.tsx`, `OrderTakerHomePage.tsx`, `WarehouseHomePage.tsx`):** "Bir ekran = Bitta asosiy harakat (Primary CTA)" qoidasi asosida katta yorqin tugmalar (`+ Yangi Sotuv`, `+ Yangi Buyurtma`, `+ Tovar Qabul Qilish`), 4 ta rangli tezkor kartochka va svetofor ranglari o'rnatildi.
   - **Test Natijalari:** Frontend 57 ta test fayli, 235 ta test 100% muvaffaqiyatli (`tsc -b --noEmit` 0 xato).
   - **Sinxronizatsiya:** `artifacts/meyfu-app/` ga to'liq ko'chirildi.

11. **Menyular O'lchamini Kengaytirish va O'qilishini Yaxshilash (Menu Sizing & Typography Ergonomics):**
   - **`AdminLayout.tsx`:** Sidebar eni `250px` dan `280px` ga kengaytirildi. Menyu elementlarining shrift o'lchami kichik `text-xs` (12px) dan to'laqonli `text-sm font-semibold` (14px) ga, ichki bo'shliqlar `px-3.5 py-2.5` ga, ikonka o'lchamlari 17px dan 20px ga oshirildi. Bo'lim sarlavhalari `text-xs font-bold` (16px ikonka), qidiruv paneli `py-2.5 pl-9 pr-3 text-sm`, logotip `h-10 w-10 text-lg` va mobil drawer `w-80` ga keltirildi.
   - **`MobileLayout.tsx`:** Pastki navigatsiya tablari balandligi `min-h-[58px] min-w-[62px]` ga, matn shrifti `text-xs font-bold` (12px) ga, ikonkalar `size={22}` (asosiy harakat `size={24}`) ga kengaytirildi va kontrast oshirildi.
   - **Mobil Bosh Sahifalar (`MobileHomePage`, `OrderTakerHomePage`, `WarehouseHomePage`, `MobileAdminHome`):** Barcha asosiy Primary CTA tugmalari `min-h-[58px] text-lg font-black` (26px ikonka), 2x2 kartochkalar `p-4 text-base font-black` (24px ikonka), qo'shimcha xizmatlar `p-3 text-xs font-bold` (22px ikonka) ga oshirildi.
   - **Test va Sinxronizatsiya:** Frontend 57 ta test fayli, 235 ta test 100% muvaffaqiyatli (`tsc -b --noEmit` 0 xato). `artifacts/meyfu-app/` ga to'liq sinxronlandi.

12. **BUG-004 (Tovar Harakati Hisobotida `categoriesQuery.data?.map is not a function` Tuzatildi):**
   - **Sabab:** `catalogApi.categories({ page_size: 200 })` DRF orqali paginatsiyalangan obyekt `{ count: number, results: Category[] }` qaytaradi. `ProductMovementTab.tsx` esa uni to'g'ridan-to'g'ri massiv deb hisoblab `categoriesQuery.data?.map` chaqirgan va ErrorBoundary ishga tushgan.
   - **Yechim:** `ProductMovementTab.tsx` da himoyalangan `useMemo` orqali `results` va to'g'ridan-to'g'ri massivni to'g'ri ajratib oluvchi `categories` keshlandi, `page_size: 200` uzatildi.
   - **Test:** Yangi unit test yozildi (`ProductMovementTab.test.tsx`), jami frontend testlari: **57 ta test fayli, 236 ta test 100% muvaffaqiyatli**. `artifacts/meyfu-app/` ga sinxronlandi.

13. **Aniqlangan Barcha Kamchiliklar va Bo'shliqlar Bo'yicha Keng Qamrovli Hisobot (`system_flaws_and_gap_analysis_report.md`):**
   - **Hisobot artefakti yaratildi:** Barcha hal qilingan xatolar (BUG-001...004), dasturiy ta'minot bo'shliqlari (GAP-001...005), ma'lumotlar muhandisligi va indekslar (GAP-006...009), test muhiti (GAP-010...011) va pilot integratsiyalari (PILOT-001...003) to'liq jamlandi.
   - **Ponytail uslubida eng kichik, to'liq yechimlar joriy etildi:**
     - `GAP-001`: `downloadBlob` da asinxron `setTimeout(1000)` qo'yildi;
     - `GAP-002`: `ProductMovementTab` qidiruvida null-safety `(r.product_name || '')` qo'shildi;
     - `GAP-003`: `PackagingModal` dagi `stock!` non-null operatori xavfsiz early-return bilan almashtirildi;
     - `GAP-004`: `ProductMovementTab` jadvaliga `min-w-[850px]` gorizontal skroll berildi;
     - `GAP-005`: Excel eksport fayl nomiga filial nomi qo'shildi (`tovar-harakati-{branch_name}-{df}-{dt}.xlsx`);
     - `GAP-006`: `SaleItem` ga kompozit indeks `(sale, is_bonus, product)` qo'shildi (`sales_0007_saleitem_sale_bonus_prod_idx` migratsiyasi);
     - `GAP-010 & GAP-011`: Ildiz `pytest.ini` yaratilib, testlar avtomatik `test.py` (InMemoryChannelLayer + No Throttling) bilan ishlashi ta'minlandi;
     - `SyncLogPage.test.tsx` qo'shildi.
   - **Test Natijalari:** Frontend **58 ta test fayli, 237 ta test 100% muvaffaqiyatli**. Backend **60 ta test 100% muvaffaqiyatli**. `artifacts/meyfu-app/` ga sinxronlandi.

14. **Foydalanish Qo'llanmalari To'liq Yangilandi (User Manual & Role Guides Overhaul):**
    - **`docs/qollanma.md`:** Asosiy qo'llanma qayta yozildi (5 ta rol, login, 4 xonali PIN-kod, Offline PWA, Qadoq birliklari, Aksiya/Bonus tizimi, Append-only o'zgarmaslik).
    - **`docs/qollanma-admin.md`:** 5 guruhli yangi menyu iyerarxiyasi, yagona tannarx (`cost_price`), aksiya sozlamalari, komissiya stavkalari va barcha 6 xil hisobotlar bilan boyitildi.
    - **`docs/qollanma-tarqatuvchi.md`:** 5-tabli mobil ilova, qadoq tanlash (dona vs karopka/qop), jonli formula, 0 so'mlik bepul aksiya bonuslari, 3 bosqichli vizual DayClose va hamyon bilan yangilandi.
    - **`docs/qollanma-zakazchi.md` (Yangi Maxsus Qo'llanma):** Pre-seller (savdo agenti) uchun: "+ Yangi Buyurtma", GPS check-in, real vaqt ombor qoldig'i (`/m/stock`), aksiya bonuslari, buyurtmalar hayotiy sikli va "Zakaz olgani uchun %" shaxsiy maosh hisobi.
    - **`docs/qollanma-omborchi.md`:** Kirim nakladnoy (qadoq va tannarx bilan), AI OCR naklit skani, kam qolgan tovar ogohlantirishlari, yuklamalar, qaytarish qabuli va bepul bonuslarning ombor qoldig'idan hisobdan chiqarilishi.
    - **`docs/qollanma-buxgalter.md`:** Append-only kassa jurnali, mijozlar qarzdorligi (Aging) va Akt-sverka PDF/Excel, "Tovar harakati (Sotuv / Bonus)" hisoboti va Excel eksporti, P&L, 2 bosqichli maosh va 1C eksport.
    - **`frontend/src/shared/help/guides.ts` & `artifacts/meyfu-app/src/shared/help/guides.ts`:** Ilova ichidagi interaktiv yo'riqnomalar to'liq sinxronlandi.
    - **Sifat Nazorati:** `tsc -b --noEmit` 0 xato, Vitest 58/58 test fayli, 237/237 test 100% muvaffaqiyatli, backend testlari 100% muvaffaqiyatli. Replit deploy nusxasi bilan 100% paritet ta'minlandi.

15. **Omborchi Mobil Profiliga Buyurtma Olish va Tarqatish (Sotuv) Imkoniyatlari Qo'shildi:**
    - **Backend API & Ruxsatlar:** `OrderViewSet` (`_WRITE`, `action_roles: cancel, fulfill, my_to_take, my_to_deliver`), `SaleViewSet` (`write_roles`, `_READ`, `action_roles: bulk_sync, my_today`), `LoadingViewSet` (`action_roles: confirm`) va `DayCloseViewSet` (`submit`, `_READ`) da `Role.WAREHOUSE` to'liq kiritildi. `_is_field_staff(user)` orqali omborchi buyurtma/sotuv olganda `taken_by`/`distributor` uning o'ziga majburlanadi.
    - **Mobil Navigatsiya (`MobileLayout.tsx`):** `WAREHOUSE_TABS` 5 ta ergonomik tabga kengaytirildi: `Bosh` (`/m`), `Buyurtma` (`/m/orders`), `Tarqatish` (`/m/sale` — markaziy highlight CTA), `Qabul` (`/m/receive`), `Qoldiq` (`/m/stock`).
    - **Bosh Sahifa (`WarehouseHomePage.tsx`):** 3 ta asosiy tezkor harakat (`+ Yangi Tarqatish / Sotuv`, `+ Buyurtma Olish`, `+ Tovar Qabuli`), 2x2 rangli bo'limlar (`Ombor Qoldig'i`, `Buyurtmalarim`, `Tarqatish Yuklamalari`, `Naklit Skani`, `Mijozlar`, `Boshlang'ich Qoldiq`) va tugayotgan tovarlar ogohlantirishi o'rnatildi.
    - **Qo'llanmalar:** `docs/qollanma-omborchi.md` va `frontend/src/shared/help/guides.ts` yangi imkoniyatlar bilan boyitildi.
    - **Test Natijalari:** Backend yangi unit testlar (`test_warehouse_can_create_order_and_sale`, `test_warehouse_can_make_sale_and_distribution`) bilan 54/54 test muvaffaqiyatli o'tdi. Frontend `tsc -b --noEmit` 0 xato, Vitest 58/58 test fayli, 237/237 test 100% muvaffaqiyatli. Replit deploy pariteti 100% ta'minlandi.

16. **Xodimlar Individual Imkoniyatlari va Ruxsatlarini Superuser Boshqaruvi (Staff Granular Permissions Matrix):**
    - **Reja Artefakti:** `staff_granular_permissions_plan.md` tasdiqlandi.
    - **Backend 8 ta Feature Flag:** `User` modelida 8 ta mustaqil bool maydon (`can_receive_stock`, `can_take_orders`, `can_make_sales`, `can_sell_on_debt`, `can_collect_debts`, `can_record_expenses`, `can_see_warehouse_stock`, `can_scan_invoices`), `has_app_permission(perm)` metodi va `0010_user_can_collect_debts_user_can_make_sales_and_more.py` migratsiyasi joriy qilindi.
    - **Avtorizatsiya Himoyasi:**
      - `OrderViewSet.create` -> `can_take_orders` (403 `ORDER_TAKING_FORBIDDEN`);
      - `create_sale` -> `can_make_sales` (403 `SALES_FORBIDDEN`) va qarzga sotuvda `can_sell_on_debt` (403 `DEBT_SALE_FORBIDDEN`);
      - `collect_debt_payment` -> `can_collect_debts` (403 `DEBT_COLLECTION_FORBIDDEN`);
      - `PurchaseViewSet.create` & `perform_create` -> `can_receive_stock` (403 `RECEIVE_STOCK_FORBIDDEN`);
      - `DistributorExpenseViewSet.create` -> `can_record_expenses` (403 `EXPENSE_RECORDING_FORBIDDEN`);
      - `StockViewSet.get_queryset` -> `can_see_warehouse_stock` (403 `WAREHOUSE_STOCK_FORBIDDEN`);
      - `InvoiceScanViewSet.create` & `ReceiptScanView.create` -> `can_scan_invoices` (403 `INVOICE_SCAN_FORBIDDEN`).
    - **Admin Boshqaruv Paneli:**
      - `SettingsPage.tsx` ga `StaffPermissionsMatrix.tsx` integratsiya qilindi: superuser har qanday xodimni tanlab, uning 8 ta imkoniyatini bir bosishda yoqib/o'chirishi mumkin (bir lahzalik PATCH so'rov va vizual holat bildirishnomasi bilan).
      - `StaffForm.tsx` (Xodim qo'shish va tahrirlash modali) da individual ruxsatlar blokiga 8 ta mustaqil almashtirgich (toggle switch) joylashtirildi.
    - **Mobil Ilova Moslashuvi:**
      - `NewSalePage.tsx` da `can_sell_on_debt` tekshiruvi: ruxsat bo'lmasa "Qarzga berish" va "Aralash to'lov" tugmalari bloklanadi hamda tushuntirish ogohlantirishi chiqadi.
      - `MobileLayout.tsx` da navigatsiya tablari va sahifalar kirish huquqlari xodimning individual `can_make_sales`, `can_take_orders`, `can_receive_stock` bayroqlariga qarab dinamik tarzda ochiladi yoki yashiriladi.
    - **Test Natijalari:**
      - Backend `test_user_permissions.py` (7 ta yangi unit test) va mavjud `test_staff.py`, `test_orders.py` 100% muvaffaqiyatli;
      - Frontend `tsc -b --noEmit` 0 xato, Vitest **58 ta test fayli, 240 ta test 100% muvaffaqiyatli**;
      - Replit nusxasi (`artifacts/meyfu-app/`) bilan 100% to'liq paritet ta'minlandi.

17. **Xodimning Shaxsiy Mijozi, Mahsulot Excel Shabloni va Mijozlar Boshlang'ich Qoldig'ini Ustun Moslab Import Qilish:**
    - **Xodimning o'z mijozi (`Client.assigned_to`):**
      - Backend: `Client.assigned_to` ForeignKey + indeks (`clients/migrations/0006_client_assigned_to_and_more.py`), `own_clients_q()` va `is_client_off_route()` yordamchilari (`clients/models.py`). `assigned_to` belgilanganda mijoz qat'iy shu xodimga tegishli bo'ladi; bo'sh (`None`) bo'lganda mavjud marshrut qoidasiga qaytadi. `ClientViewSet`, `ClientVisitViewSet`, `ClientSyncView`, `OrderViewSet`/`create_order`, `create_sale`, `bulk-sync`, `DebtViewSet` va `distributor.py` (`_debts_block`) da qo'llandi; maydon xodimlari (`DISTRIBUTOR`, `ORDER_TAKER`, `WAREHOUSE`) yaratgan mijozlar avtomatik o'ziga biriktiriladi.
      - Frontend: `ClientForm.tsx` ("Mas'ul xodim (kimning mijozi)" tanlovi), `ClientsPage.tsx` (`Xodim` filtri va saralanadigan ustun) hamda `NewClientModal.tsx` (joriy xodimni ko'rsatib avtomatik `assigned_to` biriktirish va ixtiyoriy marshrut).
    - **Mahsulot Excel Shablonini Yangilash (`product_import.py`, `catalog/views.py`, `ProductImport.tsx`):**
      - `TEMPLATE_HEADER` va namuna qator amaldagi `ProductForm.tsx` maydonlariga moslandi (18 ta ustun: `nomi`, `artikul`, `shtrix-kod`, `kategoriya`, `birlik`, `brend`, `tannarx`, `farqni kuzatish`, `zakaz komissiyasi`, `tarqatish komissiyasi`, `bonus`, `bonus sharti`, `bonus soni`, `bonus tovar`, `qadoq turi`, `qadoqdagi soni`, `kam qoldiq`, `faol`); eski optom/chakana/minimal narx nomlari esa orqaga moslik (alias) sifatida saqlanib qoldi va yangi tovarda `tannarx` bo'sh eski narxlarni to'ldiradi. Ikkinchi o'tishda (`pending_bonus`) faylda keyinroq yaratilgan `bonus tovar` artikuli bog'lanadi.
    - **Mijozlar Boshlang'ich Qoldig'ini Excel'dan Import Qilish (`opening_import.py`, `ClientOpeningImportModal.tsx`, `OpeningBalancesPage.tsx`):**
      - Faqat `Boshlang'ich qoldiqlar` -> `Mijozlar` tabida `Exceldan import` tugmasi qo'shildi (`GET /api/v1/clients/opening-import-template/` va `POST /api/v1/clients/opening-balance/import/`).
      - Yuklangan `.xlsx` fayl ustunlari tahlil qilinadi (`mode=inspect`) va foydalanuvchi har bir tizim maydoniga Excel jadvalidan qaysi ustun tushishini tanlaydi; bazada yo'q mijozlar avtomatik yaratiladi (`auto_create_missing`, mas'ul xodim Excel ustuni yoki standart tanlov orqali biriktiriladi) va boshlang'ich qarz (`Debt(sale=None)`) tranzaksion tarzda kiritiladi. Filial izolyatsiyasi (`acting_branch`) to'liq ta'minlangan.
    - **Test Natijalari va Sinxronizatsiya:**
      - Backend: 12 ta tegishli test faylida (`test_clients.py`, `test_product_import.py`, `test_client_opening_import.py`, `test_orders.py`, `test_sales.py`, `test_order_taker.py`, `test_role_permissions_expansion.py`, `test_query_counts.py`, `test_opening_bulk.py`, `test_branch_isolation.py`, `test_reports_advanced.py`, `test_user_permissions.py`) **178/178 test 100% muvaffaqiyatli**.
      - Frontend: `tsc -b --noEmit` 0 xato, Vitest **59 ta test fayli, 242 ta test 100% muvaffaqiyatli**.
      - Barcha 12 ta o'zgartirilgan/yangi `frontend/src/` fayllari `artifacts/meyfu-app/src/` bilan to'liq sinxronlandi.

18. **`/ponytail-review` Natijasi Bo'yicha Barcha Aniqlangan Kamchiliklar va Regressiyalar Tuzatildi:**
    - **Filial va Mijoz Xavfsizligi (`backend/apps/clients/views.py`, `backend/apps/clients/opening_import.py`):** Markaz admini filial xodimiga mijoz biriktirganda mijoz va yangi marshrutga xodim filiali avtomatik o'tadi; har xil filialdagi xodim, marshrut va filial aralashtirilishi rad etiladi; `opening_balance_import` va shablon yuklash `_MANAGE` rollariga cheklandi (`ACCOUNTANT` chiqarildi).
    - **Import Ishonchliligi, Konkurentlik va N+1 Tuzatishlari (`opening_import.py`, `product_import.py`, `backend/apps/core/services/excel_import.py`):** Umumiy Excel o'qish/normalizatsiya yordamchilari (`excel_import.py`) ajratildi; `opening_import.py` da `_ClientIndex`/`_RouteIndex`/`_StaffIndex` bilan `dry_run=True` yoki xatoli qatorlarda DB yozuvlari to'xtatildi, telefon to'qnashuvi va xato telefon tekshiruvlari kuchaytirildi, mavjud `Client` qatorlari `select_for_update().order_by("pk")` bilan qulflandi; `product_import.py` da qator oxiridagi bo'sh ustunlar va bo'sh `bonus tovar` katagining avvalgi bonusni tozalashi to'g'rilandi.
    - **`bulk-sync` `visit`, Bildirishnoma va Pre-existing `HEAD` Regressiyalari:** `sales/services/sync.py` `_handle_visit` da `ensure_client_in_scope`, `is_client_off_route` va `ClientVisit.checked_in_at` uchun oldindan `timezone.now()` himoyasi qo'yildi; `realtime/tasks.py` `check_overdue_debts` birinchi navbatda `client.assigned_to` xodimini xabardor qiladi; `warehouse/views.py` `LoadingViewSet.confirm` da `WAREHOUSE` faqat o'z yuklamasini tasdiqlaydi (`NOT_YOUR_LOADING` 403); `ocr/views.py` `ReceiptScanView` `can_record_expenses` yoki `can_scan_invoices` ruxsatini qabul qiladi.
    - **Frontend Offline Sinxronizatsiya, UI va ESLint Tozaligi:** `offline/sync.ts` `/clients/` ni barcha sahifalar bo'yicha (`next` tugaguncha) yuklab `db.clients` ni atomik almashtiradi; `ClientOpeningImportModal.tsx` va `ProductImport.tsx` da fayl input `value` tozalanadi (bir xil faylni qayta tanlash uchun) va modal holati reset qilinadi; barcha `eslint` xato va ogohlantirishlari (13 ta holat -> 0) tozalandi.
    - **Yakuniy Verifikatsiya:** Backend **638/638 test 100% muvaffaqiyatli**, `makemigrations --check --dry-run` ("No changes detected"); Frontend `tsc -b --noEmit` 0 xato, `eslint . --max-warnings 0` 0 xato/ogohlantirish, Vitest **59/59 test fayli, 244/244 test 100% muvaffaqiyatli**; o'zgartirilgan/yangi barcha `frontend/src/` fayllari `artifacts/meyfu-app/src/` bilan 1:1 sinxronlandi.

19. **Bir Xil Nomli Mijozlarning Qarzdorligini Telefon Raqami Orqali Farqlash (`Qarzdorlik Telefon nomeri orqali farqlansin`):**
    - **API va Qidiruv (`backend/apps/sales/serializers.py`, `backend/apps/sales/views.py`, `backend/apps/sales/services/debt.py`):** `DebtSerializer` va `DebtPaymentSerializer` ga `client_phone` (`client.phone` / `debt.client.phone`, N+1 so'rovsiz `select_related`) qo'shildi; `DebtViewSet` va `DebtPaymentViewSet` `search_fields` da `client__phone` / `debt__client__phone` bo'yicha qidiruv yoqildi; `client_opening_sheet` (`name`, `phone`, `pk`) bo'yicha saralandi. `backend/schema.yml` va `frontend/src/shared/types/api.gen.ts` qayta generatsiya qilindi.
    - **Hisobotlar, Telegram va Akt-sverka (`aggregates.py`, `digest.py`, `statement.py`):** `debt_aging()` da har bir qatorga `client_id` qo'shildi (frontenda `key` to'qnashuvini oldini olish uchun); `build_overdue_summary()` Telegram xulosasida va `statement_pdf()` Akt-sverka sarlavhasida mijoz telefoni ko'rsatildi.
    - **Excel Boshlang'ich Qarz Importi (`backend/apps/clients/opening_import.py`):** `_ClientIndex.match` da telefon raqami birlamchi ajratuvchi kalitga aylantirildi — bir xil nomli, lekin har xil telefonli mijozlar alohida mijoz sifatida farqlanadi (`auto_create_missing=true` bo'lsa yangi mijoz yaratiladi, bazadagisi bilan to'qnashmaydi; telefonsiz bir nechta mos nom bo'lsa telefon so'raladi; `seen_new_keys` ham `(name, phone)` bo'yicha ajratiladi; `ClientOpeningRowResult.client_phone` oldindan ko'rish jadvaliga qaytariladi).
    - **Web Admin va Mobil UI (`frontend/src/` + `artifacts/meyfu-app/src/` 1:1):** `DebtsPage.tsx` (`Telefon` ustuni, qidiruv, `client_id` kaliti), `DebtCollectPage.tsx` (karta va to'lov modalida telefon, telefon/nom bo'yicha qidiruv, offline outbox yozuviga telefon), `MobileAdminDebts.tsx` (telefon va qidiruv), `OpeningBalancesPage.tsx`, `ClientOpeningImportModal.tsx`, `ClientsPage.tsx`, `CheckInSheet.tsx`, `NewSalePage.tsx`, `NewOrderPage.tsx`, `MyClientsPage.tsx` yangilandi; `DebtsPage.test.tsx` va `DebtCollectPage.test.tsx` qo'shildi.
    - **Yakuniy Verifikatsiya:** Frontend `tsc -b --noEmit` 0 xato, `eslint . --max-warnings 0` 0 ogohlantirish, Vitest **61/61 test fayli, 246/246 test** (`artifacts/meyfu-app` bilan 1:1 sinxron); Backend **642/642 test** (`pytest`) 100% muvaffaqiyatli, `makemigrations --check --dry-run` ("No changes detected").

20. **`/ponytail-audit` Bo'yicha Aniqlangan Barcha 1–17 Kamchiliklar To'liq Tuzatildi (`1-17 -bandlarni tuzat`):**
    - **1. Deployable `artifacts/meyfu-app` & Paritet (1, 15):** `scripts/sync-frontend.sh` (`--sync` / `--check`) yaratildi va `frontend/{src,public}` -> `artifacts/meyfu-app/{src,public}` 1:1 baytma-bayt sinxronlandi; ortiqcha `artifacts/mockup-sandbox/` va gitda saqlangan 85 ta `*/dist/*` / `*.tsbuildinfo` fayllari olib tashlanib `.gitignore` ga qo'shildi; `replit.md` yangilandi.
    - **2. Tovar Harakati Excel Eksporti (`ProductMovementExportView`):** `title=` -> `sheet_name=` tuzatildi, `product_movement_rows_for_export` sarlavha + `list[list]` qaytaradi, filial fayl nomi haqiqiy `Warehouse` nomidan olinadi.
    - **3. `cancel_sale` va `van_expected_quantity` (`SaleReturn` ziddiyati):** Qaytarish (`SaleReturn`) mavjud sotuvni `cancel_sale` bilan bekor qilish bloklandi; `van_expected_quantity` bekor qilingan sotuvga bog'liq qaytarishlarni hisobdan chiqardi.
    - **4. `fulfill_order` va `CONFLICT` / Bekor Qilingan Yetkazish:** `CONFLICT` sotuvda buyurtma `delivered_quantity`/`status` ga yozilmaydi (faqat `resolve_conflict(accept=True)` da yoziladi), noma'lum qator ID (`ORDER_LINE_NOT_FOUND`) xato beradi, `cancel_sale` yetkazilgan buyurtma miqdori va statusini orqaga qaytaradi.
    - **5 va 9. Maosh (`pay_payroll`) va `CommissionRule`:** `final_amount <= 0` bo'lsa kassaga 0/manfiy xarajat yozmay `PAID` ga o'tadi; `resolve_two_stage`, `_commission_rows` va 360° xodim kartasi (`distributor.py`) `CommissionRule` qoidalari va `SaleReturnItem` chegiruvlarini to'liq hisoblaydi.
    - **6. Katalog CSV Eksporti va `stock` (`catalog/views.py`):** `export` `(*_CATALOG_WRITE, Role.ACCOUNTANT)` ga cheklandi, barcha matn kataklari `_safe_cell` bilan formula inyeksiyasidan himoyalandi, `stock` `scope_queryset` bilan filial omboriga cheklandi.
    - **7. Filial Rahbari (`BRANCH_MANAGER`) Chegarasi (`users/views.py`):** `toggle_active` va `perform_destroy` da yuqori/boshqa boshqaruv rollarini (`BRANCH_STAFF_ROLES` dan tashqari) bloklash/o'chirish 403 bilan taqiqlandi.
    - **8. Omborchi (`WAREHOUSE`) va Oflayn `bulk-sync` Ruxsatlari:** `WAREHOUSE` roli `DebtPaymentViewSet`, `SaleReturnViewSet`, `DistributorExpenseViewSet`, `WalletViewSet`, `DayCloseViewSet` va `OrderViewSet` (`place`/`cancel`) da qo'llab-quvvatlandi va `_is_self_only` izolyatsiyasi joriy qilindi; `bulk-sync` `_handle_expense` (`can_record_expenses`) va `_handle_order_create` (`can_take_orders`) ruxsatlarini tekshiradi.
    - **10. Zaxiradan Tiklash (`backup.py`):** `.sqlite3.gz` atomik fayl almashtirish (`connections.close_all()` bilan) tiklashi qo'shildi, JSON tiklashdan oldin jadvallar `_clear_non_system_rows` bilan tozalanadi, PostgreSQL `psql` chaqiruviga `-v ON_ERROR_STOP=1 --single-transaction` qo'shildi.
    - **12. OCR Async va Tranzaksiya (`ocr/services/scan.py`, `ocr/views.py`):** `process_scan` tashqi provayder chaqiruvini `transaction.atomic()` dan tashqariga chiqardi; view'larda Celery faol bo'lganda `transaction.on_commit` bilan `process_scan_task.delay(...)` ishga tushiriladi.
    - **13. N+1 Optimallashtirish (`integrity.py`, `core/views.py`, `distributor.py`):** `run_integrity_check` guruhlangan `Sum`/`GROUP BY` so'rovlariga o'tkazildi, `apply_integrity_fixes` (`bulk_update`) joriy etilib `IntegrityCheckView.post` dagi ortiqcha ikkinchi to'liq tekshiruv olib tashlandi; `distributor_comparison` guruhlangan agregatsiyalarga o'tkazildi.
    - **14. Oflayn Katalog, PDF va Filial Bildirishnomalari:** `pullReferenceData` (`frontend/` + `artifacts/meyfu-app/`) `next` bo'yicha to'liq sahifalab yuklaydi; `rows_to_pdf` sarlavha va hujayralarni XML-escape qiladi; `check_overdue_debts` hamda `_notify_flagged` `business_date()` va filial kesimida ishlaydi.
    - **16 va 17. Tozalash va Lint:** `ClientViewSet.debts` haqiqiy `Debt` yozuvlariga ulandi; o'lik kod va ishlatilmagan 3 ta paket (`@replit/connectors-sdk`, `@hookform/resolvers`, `django-extensions`) olib tashlandi; `ruff` ogohlantirishlari (`--ignore E501`) 0 ga tushirildi.
    - **11. Regressiya Testlari va Yakuniy Verifikatsiya:** 12 ta backend test fayliga barcha yuqoridagi bandlar uchun 22 ta yangi regressiya testi qo'shildi. Backend: **664/664 test (`pytest`)**, `ruff` 0 xato, `makemigrations --check --dry-run` ("No changes detected"); `frontend/`: `tsc -b --noEmit` 0 xato, `eslint . --max-warnings 0` 0 ogohlantirish, Vitest **62/62 test fayli (256/256 test)**, `vite build` muvaffaqiyatli; `artifacts/meyfu-app/`: Vitest **62/62 (256/256)**, `tsc -b --noEmit` 0 xato, `vite build` muvaffaqiyatli, `scripts/sync-frontend.sh --check` OK; `pnpm run typecheck` (`tsc --build`, `manage.py check`, `scripts`, `meyfu-app`) 0 xato.

21. **Mobil Qarz Undirish va Modal Inputda Klaviatura Yopilishi Tuzatildi (`Modal.tsx`, `DebtCollectPage.tsx`):**
    - **Asosiy Sabab (`frontend/src/shared/components/Modal.tsx`):** `Modal` komponentidagi `useEffect` `[open, onClose]` ga bog'langan edi. Ichki inputga har bir belgi yozilganda (`setAmount` va h.k.) ota komponent qayta render bo'lib yangi `onClose` funksiyasini uzatar, natijada `useEffect` cleanup (`previous?.focus()`) ishga tushib input fokusini tortib olar va mobil klaviaturani yopib qo'yar edi.
    - **Yechim:** `onCloseRef` (`useRef`) joriy etilib, fokus/Escape `useEffect` faqat `[open]` ga bog'landi; agar fokus allaqachon dialog ichida bo'lsa, qayta fokuslanmasligi ta'minlandi. `DebtCollectPage.tsx` dagi summa maydoniga `aria-label="To'lov summasi"`, `min`/`max` va xato xabari (`mutation.isError`) qo'shildi.
    - **Test va Sinxronizatsiya:** `Modal.test.tsx` va `DebtCollectPage.test.tsx` ga fokus saqlanishi bo'yicha regressiya testlari qo'shildi; `tsc -b --noEmit` 0 xato, `eslint . --max-warnings 0` 0 ogohlantirish, Vitest **62/62 test fayli (257/257 test)**; `bash scripts/sync-frontend.sh --sync` va `--check` bilan `artifacts/meyfu-app/` 1:1 sinxronlandi.

22. **`/ponytail-audit` Bo'yicha Aniqlangan 1–6 Kamchiliklar To'liq Tuzatildi:**
    - **1. Hamyon `reverse_reference` qulfi (`backend/apps/wallet/services.py`):** `DistributorWallet.objects.select_for_update().get_or_create(...)` orqali `net` hisoblanishidan oldin hamyon qulflandi (parallel bekor qilish poygasi bartaraf etildi).
    - **2. Offline Qarz Undirish Keshi (`db.ts` v3, `sync.ts`, `actions.ts`, `DebtCollectPage.tsx`):** `debts` Dexie jadvali qo'shildi, `pullReferenceData` da keshlanadi, offline paytda `DebtCollectPage` keshdan o'qiydi va `saveDebtPaymentLocal` lokal `remaining` ni kamaytiradi.
    - **3. `bulk-sync` O'chirilgan Tovar (`backend/apps/sales/services/sync.py`):** `_handle_sale` va `_handle_return` da `products.get(...)` bilan `NOT_FOUND` qaytariladi (`KeyError` -> `INTERNAL` o'rniga).
    - **4. `PinLockGate.tsx` Akkaunt Almashtirish:** `[userId]` o'zgarganda `locked` holati qayta hisoblanadi.
    - **5. Manfiy `cash_handed` Himoyasi (`backend/apps/dayclose/services/close.py`):** `submit_day_close` servis darajasida manfiy `cash_handed` ni `INVALID_AMOUNT` bilan rad etadi.
    - **6. Ortiqcha Ichma-ich Dexie Tranzaksiyasi (`actions.ts`):** `saveSaleLocal` dagi ortiqcha ichki `db.transaction` olib tashlandi.
    - **Verifikatsiya:** Backend `ruff` 0 xato, `test_wallet.py` + `test_dayclose.py` + `test_sales.py` (**48/48 test**); Frontend `tsc -b --noEmit` 0 xato, `eslint . --max-warnings 0` 0 ogohlantirish, Vitest **62/62 (258/258)**; `artifacts/meyfu-app/` 1:1 sinxronlandi.

23. **Mahsulotlar Ro'yxatidagi Qidiruv Maydoni (`ProductFiltersBar.tsx`) Tuzatildi:**
    - **Asosiy Sabab:** `frontend/src/admin/products/ProductFiltersBar.tsx` da `localSearch`, `localPriceMin`, `localPriceMax` va URL (`filters.*`) o'rtasida ikki tomonlama `useEffect` poygasi (race condition) bor edi — URL yangilanganda davom etayotgan yozuv ustiga eski qiymat yozilib ketar, tozalash (`clearFilters`) dan keyin esa kechikkan `debouncedSearch` qayta URL ga yozilar edi.
    - **Yechim:** Umumiy `useDebouncedUrlFilter` hooki (`lastCommittedRef` bilan) joriy etilib, tashqi URL o'zgarishlari va foydalanuvchi kiritishi ajratildi; qidiruv maydoniga `aria-label="Mahsulot qidirish"`, tozalash tugmasiga `type="button"` hamda darhol tozalash qo'shildi.
    - **Verifikatsiya:** `ProductsPage.test.tsx` ga regressiya testi qo'shildi; `tsc -b --noEmit` 0 xato, `eslint . --max-warnings 0` 0 ogohlantirish, Vitest **63/63 test fayli (261/261 test)**; `bash scripts/sync-frontend.sh --sync` va `--check` bilan `artifacts/meyfu-app/` 1:1 sinxronlandi.

24. **Xavfsizlik Auditi, Qadoq Narxida Sotish/Buyurtma va SuperAdmin 24 Soatlik Qarz To'lovini Bekor Qilish:**
    - **Xavfsizlik va `/ponytail-audit` Tuzatishlari:** `give_order_on_debt` (`order.py`) `can_sell_on_debt`, `ensure_client_in_scope`, `is_blocked`, `debt_limit > 0`, `advance_balance` va `LOADED` holatini rad etish bilan himoyalandi; `create_sale` (`sale.py`) `debt_limit > 0` ga moslandi; `warehouse/pdf.py` da ReportLab `Paragraph` XML-escape (`_esc`) qo'shildi; `opening_balance` (`clients/views.py`) maydon xodimlari uchun `is_client_off_route` ni tekshiradi; `MyOrdersPage.tsx` va `MyClientsPage.tsx` da modal xatoliklari (`extractApiError`, `reset()`) tuzatildi; takroriy `activeStaff` olib tashlandi.
    - **Qadoq Narxi (`NewOrderPage.tsx`, `PackagingModal.tsx`, `SaleProductList.tsx`):** Barcha mobil profillarda buyurtma olish va sotishda qadoq narxi kiritilganda birlik narxi (`qadoqNarxi / packQty`, 2 kasr xonagacha) avtomatik hisoblanadi; `PackagingModal` da `price <= 0` bloklandi.
    - **SuperAdmin 24 Soatlik Qarz To'lovini Bekor Qilish (`debt.py`, `views.py`, `DebtsPage.tsx`):** `POST /api/v1/debt-payments/{id}/cancel/` faqat `SUPER_ADMIN` uchun 24 soat ichida to'lovni bekor qilib (`is_deleted=True`), `NAQD` bo'lsa hamyonga `CORRECTION` yozadi va `recalc_debt_and_client` bilan mijoz qarzini avvalgi holiga qaytaradi. `schema.yml` va `api.gen.ts` yangilandi.
    - **Verifikatsiya:** Backend **681/681** pytest, `ruff` 0 xato; Frontend `tsc -b --noEmit` 0 xato, `eslint --max-warnings 0` 0 ogohlantirish, Vitest **67/67 fayl (279/279 test)**, `artifacts/meyfu-app/` 1:1 sinxron.

25. **Qarzdorlik Tablari, Mobil Mijozlardan Qarz Undirish va Buyurtma Ombor Zaxirasi (`DebtsPage`, `MyClientsPage`, `order.py`, `sale.py`):**
    - **Admin `DebtsPage.tsx`:** `WarehousePage` uslubida 3 ta alohida tabga ajratildi (`Umumiy va muddati o'tganlar`, `Barcha qarzlar`, `Qarz to'lovlari`).
    - **Mobil Qarz Undirish Birlashtirildi:** Barcha mobil bosh sahifalar (`MobileHomePage`, `OrderTakerHomePage`, `WarehouseHomePage`, `MobileLayout`) dan `/m/debts` havolalari olib tashlanib (`router.tsx` -> `/m/clients`), to'lov qabul qilish `MyClientsPage.tsx` dagi mijoz kartochkasiga (`To'lov qabul qilish`) biriktirildi.
    - **Buyurtma Zaxirasi va Ombor Chiqimi (`orders/models.py`, `0003_orderitem_reserved_quantity.py`, `order.py`, `sale.py`):** `create_order` omborda mavjud erkin qoldiqni `OrderItem.reserved_quantity` orqali band qiladi (`cancel_order` / `build_loading_from_orders` / `fulfill_order` bo'shatadi); `give_order_on_debt` ombordan `OUT_SALE` chiqim qiladi, `Sale`/`SaleItem` va `due_date` (`+14 kun` zaxira bilan) yaratadi; `cancel_sale` `loading_id is None` bo'lgan buyurtma sotuvlarini omborga (`IN_RETURN`) qaytaradi.

26. **Barcha Hujjatlarni Qadoq (`qadoq`) Birligiga O'tkazish va Tarixiy Harakatlarni Qayta Hisoblash:**
    - **Backend (`StockSerializer`, `stock.py`, `convert_stock_to_packages.py`):** `StockSerializer` ga `package_type` va `pack_quantity` qo'shildi; `convert_warehouse_history_to_packages()` (`AuditLog(action="stock.converted_to_packages")` orqali idempotent) va `python manage.py convert_stock_to_packages` buyrug'i yaratildi (`test_convert_warehouse_history_to_packages_is_idempotent` qo'shildi). Replit deploy skriptlari (`replit-start.sh`, `replit-dev.sh`, `start.sh`) ga avtomatik qo'shildi.
    - **Frontend (`StockTab.tsx`, `MobileStockPage.tsx`, `MobileReceivePage.tsx`, `PurchaseForm.tsx`, `NewOrderPage.tsx`, `PackagingModal.tsx`, `SaleProductList.tsx`, `bonusCalculator.ts`):** Ombor qoldig'ida qadoq birligi ko'rsatiladigan bo'ldi; Kirim, Buyurtma va Sotuv hujjatlari qadoq soni va qadoq narxi bilan ishlaydigan qilindi; `computePromotionalBonuses` qadoq rejimida `effectiveQty = line.quantity * line.pack_quantity` orqali aksiya bonusini to'g'ri hisoblaydi.

27. **Barcha Qarzdorlik Sahifalarida Mijoz Qarzini Umumlashtirish (`by-client` + FIFO To'lov):**
    - **Backend (`views.py`, `serializers.py`, `debt.py`, `sync.py`):** `GET /api/v1/debts/by-client/` har bir mijozning barcha qarzlarini (`debt_count`, `amount`, `paid_amount`, `remaining`, `due_date`, `status`) bitta qatorda umumlashtirib qaytaradi; `collect_client_debt_payment` esa `client` bo'yicha to'lovni ochiq qarzlarga FIFO tartibida taqsimlaydi (`DebtPaymentViewSet` va `bulk-sync` qo'llab-quvvatlaydi).
    - **Frontend (`DebtsPage.tsx`, `MobileAdminDebts.tsx`, `DebtCollectPage.tsx`, `MyClientsPage.tsx`, `actions.ts`):** Barcha qarzdorlik va qarz undirish sahifalari har bir mijozni bitta umumiy qarz bilan ko'rsatadi va umumiy qoldiq bo'yicha to'lov qabul qiladi.

28. **Bitta Birlik = Bitta Narx (`Karopka` / `Xalta` / `Dona` Qat'iy Ajratildi va Narx Ko'paytirish Xatosi Tuzatildi):**
    - **Backend (`seed_base.py`, `0006_seed_karopka_xalta_units.py`, `serializers.py`, `stock.py`, `convert_stock_to_packages.py`, `pdf.py`):** `Unit` ga `Karopka` va `Xalta` qo'shildi; `VanStockSerializer` ga `package_type`/`pack_quantity` kiritildi; `convert_product_prices_to_packages()` (`AuditLog(action="product.prices_converted_to_packages")` orqali idempotent) katalog narxlarini `× pack_quantity` qilib konvertatsiya qiladi; `pdf.py` dagi `_format_pack_qty` va `loading_to_pdf` to'g'ridan-to'g'ri kelgan birlik va birlik narxini chiqaradi (`Ichidagi soni` ustunida faqat son va `Jami` dan keyin `5 * mm` bo'shliq).
    - **Frontend (`format.ts`, `ProductForm.tsx`, `ProductTable.tsx`, `ProductLineEditor.tsx`, `PurchaseForm.tsx`, `MobileReceivePage.tsx`, `NewOrderPage.tsx`, `SaleProductList.tsx`, `NewSalePage.tsx`, `bonusCalculator.ts`):** `productUnitLabel()` yagona helperi qo'shildi; `ProductForm` da `Qadoq turi` aniq `<select>` (`Karopka`, `Xalta`, `Qop`, `Pachka`, `Blok`) va tannarx bevosita kelgan birlik narxi bo'ldi (`boxCost`, `PackagingModal`, `UnitToggle` va barcha `× pack_quantity` ko'paytirishlari olib tashlandi).

29. **Barcha Miqdor Ustunlari va Ombor Kirim-Chiqimi UI Butun Son (`int`) Tipiga O'tkazildi:**
    - `format.ts` ga `intQty()` va `plainIntQty()` qo'shildi; ombor (`StockTab`, `MobileStockPage`, `ProductLineEditor`, `LoadingForm`, `MobileReceivePage`, `TransferForm`, `TransferReceiveForm`, `InventoryRows`, `ReorderTab`, `DocumentModal`) hamda boshqa barcha miqdor ustunlari (`ProductTable`, `ProductMobileCards`, `OpeningBalancesPage`, `SaleReturnsTable`, `DistributorCardPage`, `DayClosePage`, `MobileAdminDayClose`, `PriceVarianceTab`, `ProductMovementTab`, `ReportsPage`, `Branch*`, `WarehouseHomePage`, `MyVanStockPage`, `MyLoadingPage`, `MyOrdersPage`) `intQty` / `step="1" inputMode="numeric"` ga o'tkazildi (**65/65** vitest, **276/276** test).

30. **Ombor Bo'yicha Tovar Qoldig'i Summasi (`StockViewSet.summary` + `StockTab` / `MobileStockPage`):**
    - `StockSerializer` ga `cost_price` va `stock_value` qo'shildi; `GET /api/v1/stock/summary/` har bir ombor bo'yicha `items_count`, `total_quantity`, `total_value` va umumiy summani qaytaradi (`test_stock_summary_per_warehouse` — 21/21 `test_warehouse.py`). `StockTab.tsx` va `MobileStockPage.tsx` da ombor kartochkalari (bosilganda filtrlaydi) va jadvalda `Tannarx` / `Jami summa` ustunlari qo'shildi.

31. **Tarqatuvchi Bosh Sahifasiga «Barcha Mijozlar» Kartochkasi va Qarz Summa Inputi Tuzatildi:**
    - `MobileHomePage.tsx`: 2×2 tezkor harakatlar panjarasida «Xarajat Yozish» yoniga «Barcha Mijozlar» (`/m/clients`) kartochkasi qo'shildi.
    - `MyClientsPage.tsx`: `payInitializedFor` holati bilan «To'lov qabul qilish» modalida summa inputi faqat bir marta to'ldiriladigan qilindi — foydalanuvchi summani o'chirganda qaytadan avtomatik yozilib qolmaydi (`MyClientsPage.test.tsx` — 4/4 test).

32. **Mahsulotlarni Ombor Bo'yicha Ajratish va Buyurtmani Yetkazgandan So'ng «Buyurtmani berish» Tasdig'i:**
    - **Backend Katalog (`catalog/models.py`, `0007_product_warehouse.py`, `filters.py`, `serializers.py`, `views.py`):** `Product.warehouse` (`SET_NULL`) FK qo'shildi; `ProductFilter` (`warehouse`, `unassigned`) va `POST /api/v1/products/assign-warehouse/` (ommaviy/yagona biriktirish, `MANAGER`/`SUPER_ADMIN`/`WAREHOUSE`) yaratildi; `ProductSerializer` va `ProductLiteSerializer` hamda XLSX eksport ombor maydoni bilan boyitildi (`schema.yml` va `api.gen.ts` yangilandi).
    - **Frontend Mahsulotlar va Ombor (`ProductFiltersBar.tsx`, `ProductForm.tsx`, `ProductTable.tsx`, `ProductMobileCards.tsx`, `AssignProductsTab.tsx`, `WarehousePage.tsx`):** Mahsulotlar ro'yxatida ombor filtri (`Barcha omborlar`, `Biriktirilmagan`, omborlar), ombor ustuni/karta belgisi va formadagi ombor tanlovi qo'shildi; Ombor sahifasida alohida **«Mahsulotlarni ombor bo'yicha ajratish»** tabi (ommaviy va satr ichida tezkor o'zgartirish, unassigned filtri) joriy qilindi.
    - **Buyurtmani Berish Tasdig'i (`users/models.py`, `0012_order_taker_can_sell_on_debt.py`, `permissions.ts`, `orders/services/order.py`, `MyOrdersPage.tsx`):** `ORDER_TAKER` uchun birlamchi `can_sell_on_debt=True` yoqildi; `give_order_on_debt` `DRAFT`/`PLACED`/`APPROVED`/`LOADED`/`PARTIALLY_DELIVERED` holatlarni (shu jumladan `CONFIRMED` yuklamali buyurtmalarda `VanStock` orqali va mahsulotning o'z ombori bo'yicha) yakunlaydigan qilindi; `TakenTab` muvaffaqiyatli tasdiqdan so'ng `db.orders` ni yangilaydi va `Buyurtma tasdiqlandi` toastini chiqaradi.
    - **Verifikatsiya:** Backend **686/686** pytest, `ruff` (o'zgartirilgan fayllarda) 0 xato; Frontend `tsc -b --noEmit` 0 xato, `eslint --max-warnings 0` 0 ogohlantirish, Vitest **66/66 fayl (277/277 test)**, `artifacts/meyfu-app/` 1:1 sinxron.

33. **Yuklama Hujjatida «Dona narxi» Ustuni (`pdf.py`, `DocumentModal.tsx`):**
    - `backend/apps/warehouse/pdf.py` (`loading_to_pdf`): jadvalga `"Dona narxi"` ustuni (`item.price / pack_qty`) qo'shildi va ustun kengliklari (`180 mm`) muvozanatlandi.
    - `frontend/src/admin/documents/DocumentModal.tsx`: yuklama ko'rish modaliga `'Ichidagi soni'`, `'Narx'`, `'Dona narxi'` (`price / pack_quantity`) va `'Summa'` ustunlari qo'shildi (`DocumentModal.test.tsx`, `test_loading.py`).

34. **Kunni Yopganda «Qo'limdagi pul» Darhol 0 Bo'lishi Tuzatildi (`wallet`, `dayclose`, `DayCloseWizard.tsx`):**
    - `backend/apps/wallet/views.py` (`_pending_handover_total`, `WalletViewSet.my`) va `serializers.py`: `live_balance = wallet.balance - pending_expenses - pending_handover` qilindi (`pending_handover_amount` ham qaytariladi), shu sababli tarqatuvchi kunni yopishi bilanoq («Tasdiq kutilmoqda» holatida ham) «Qo'limdagi pul» `0` bo'ladi va admin tasdiqlagach ikki marta ayirilmaydi.
    - `backend/apps/dayclose/services/close.py`: `submit_day_close` `distributor_{id}` kanaliga `wallet.updated` yuboradi; `DayCloseWizard.tsx` va `DayClosePage.tsx` `onSuccess` da `['wallet']` keshini invalidatsiya qiladi; `WalletCard.tsx` va `WalletPage.tsx` kun yopishda topshirilgan naqd qatorini ko'rsatadi (`test_dayclose.py`, `wallet.test.tsx`, `DayCloseWizard.test.tsx`).

35. **Qarzdorlikda Xodim Bo'yicha Filtr, Mobil Mijozlar Qarzi Jami va Summani Guruhlab Yozish:**
    - **Backend (`clients/models.py`, `reports/services/aggregates.py`, `reports/views.py`, `sales/views.py`):** `staff_clients_q()` helper qo'shildi; `GET /api/v1/reports/debt-aging/?staff=`, `GET /api/v1/debts/by-client/?staff=` va `GET /api/v1/debt-payments/?staff=` xodim mijozlari bo'yicha filtrlab jami qarzdorlikni hisoblaydi (`test_debt_aging_and_by_client_filter_by_staff`).
    - **Admin va Mobil Admin (`DebtsPage.tsx`, `MobileAdminDebts.tsx`, `finance2.ts`):** «Xodim mijozlari» filtri va shu filtrga mos jami qarzdorlik kartochkalari qo'shildi (`DebtsPage.test.tsx`).
    - **Mobil Profil va Guruhlab Yozish (`MyClientsPage.tsx`, `MobileHomePage.tsx`, `OrderTakerHomePage.tsx`, `AmountInput.tsx`):** `MyClientsPage` da «Mijozlarimdan jami qarzdorlik» kartochkasi va bosh sahifalarda qarzdorlik ko'rsatkichi qo'shildi; `AmountInput` da `1000000 -> 1 000 000` guruhlash paytida kursor pozitsiyasi saqlanadigan qilindi (`AmountInput.test.tsx`, `MyClientsPage.test.tsx`).

36. **Mahsulot Omborini O'zgartirganda Avvalgi Ombor Qoldig'ini Avtomatik Ko'chirish va Yashirish:**
    - `warehouse/services/stock.py` (`sync_product_warehouse_stock`): mahsulot boshqa omborga biriktirilganda (`assign-warehouse` yoki `ProductForm` tahriri) avvalgi filial bo'lmagan ombor(lar)dagi mavjud qoldiq `MovementType.TRANSFER` orqali yangi omborga o'tkaziladi (jurnal butunligi saqlanadi).
    - `warehouse/views.py` (`StockViewSet`), `catalog/views.py` (`ProductViewSet.stock`) va `warehouse/services/opening.py` (`_stock_products`): boshqa omborga biriktirilgan mahsulotlar hamda 0 qoldiqli/bandsiz qatorlar avvalgi ombor qoldig'i, xulosa (`summary`), kam qoldiq va boshlang'ich qoldiq ro'yxatlarida ko'rinmaydigan qilindi; `AssignProductsTab.tsx` va `ProductForm.tsx` `['stock']` keshini invalidatsiya qiladi (`test_reassign_product_warehouse_moves_stock_and_hides_from_old_warehouse`).

37. **`/ponytail-audit` Bo'yicha 4 ta «Must Fix» Band Tuzatildi (`order.py`, `debt.py`, `backup.py`, `sync.py`):**
    - **`give_order_on_debt` + `DRAFT` Yuklama (`backend/apps/orders/services/order.py`):** `order.loading` (`Loading.all_objects.select_for_update()`) tekshirilib, faol (`not is_deleted`) `DRAFT` yoki `SENT` yuklamadagi buyurtmalar 2x ombor chiqimini oldini olish uchun `LOADING_NOT_CONFIRMED` bilan bloklandi (`test_give_order_on_debt_rejects_draft_loading_and_allows_after_cancel`).
    - **Bo'lingan Qarz To'lovini Bekor Qilish (`backend/apps/sales/models.py`, `0010_debtpayment_collection_id.py`, `backend/apps/sales/services/debt.py`):** `DebtPayment.collection_id` maydoni qo'shildi; `collect_client_debt_payment` bir martalik yig'im qatorlarini umumiy `collection_id` ga bog'laydi va `DebtPaymentResult.total_amount` da to'liq summani qaytaradi; `cancel_debt_payment` bir `collection_id` dagi barcha faol qatorlarni hamyon `CORRECTION` i va `recalc_debt_and_client` bilan birga bekor qiladi (`test_cancel_client_debt_payment_reverses_all_split_rows`).
    - **PostgreSQL SQL Zaxira Tiklash (`backend/apps/core/services/backup.py`):** `_dump_postgres_sql` endi `--clean --if-exists` bayroqlari bilan dump yaratadi (`test_dump_postgres_sql_uses_clean_and_if_exists`).
    - **Oflayn `order_create` Mahsulot Topilmaganda (`backend/apps/sales/services/sync.py`):** `_handle_order_create` yo'q mahsulotda `KeyError` (`INTERNAL`) o‘rniga `BusinessError(..., code="NOT_FOUND")` qaytaradi (`test_bulk_sync_order_create_missing_product_returns_not_found`).

38. **Live `/a11y-debugging` Auditi va Barcha Accessibility Kamchiliklari Tuzatildi:**
    - **Landmark, Link & Bildirishnomalar (`LoginPage.tsx`, `SyncBadge.tsx`, `NotificationBell.tsx`):** `/login` ga `<main>` qo'shildi; `SyncBadge` da `role="status"` `<Link>` dan ichki `<span>` ga ko'chirildi (`link-name` tuzatildi); `NotificationBell` `<span className="sr-only">` orqali `label-content-name-mismatch` dan tozalandi.
    - **WCAG AA Kontrast (`tailwind.config.js`, `AdminLayout.tsx`, `DashboardPage.tsx`, `DistributorsMap.tsx`, `MobileHomePage.tsx`, `ConnectionBadge.tsx`):** `success` (`#166534`), `expense` (`#c2410c`), `pending` (`#92400e`) va yordamchi matn/kartochka kontrastlari `>= 4.5:1` darajaga ko'tarildi.
    - **Jadval, Sarlavha, Label va Tap Targetlar (`ProductTable.tsx`, `DayCloseWizard.tsx`, `WarehouseHomePage.tsx`, `MobileReceivePage.tsx`, `MobileStockPage.tsx`, `ScanInvoicePage.tsx`, `MobileOpeningStockPage.tsx`, `ExpensesPage.tsx`, `StaffPage.tsx`, `ReportsPage.tsx`, `StaffPermissionsMatrix.tsx`, `MyClientsPage.tsx`, `MyVanStockPage.tsx`, `MyOrdersPage.tsx`, `LanguageSwitch.tsx`, `ThemeToggle.tsx`, `MobileLayout.tsx`):** `ProductTable` bo'sh `<th>` lariga `.sr-only` sarlavha berildi; `DayCloseWizard` ga `<h1>Kunni yopish</h1>` qo'shildi; admin va mobil qidiruv/filtr/narx inputlariga `aria-label`/`<label>`/`id`/`name` qo'shildi; mobil tugma/havolalar `min-h-[44px]` ga, `WarehouseHomePage` ranglari WCAG AA kontrastga keltirildi.
    - **Verifikatsiya:** Frontend `tsc -b --noEmit` 0 xato, `eslint --max-warnings 0` 0 ogohlantirish, Vitest **66/66 (280/280 test)**, `artifacts/meyfu-app/` 1:1 sinxron; Lighthouse Accessibility `/login`, `/admin`, `/m` (Tarqatuvchi va Omborchi `+998902000000`) barchasi **100/100**.

39. **Buyurtmada Ombor Qoldig'i, Sotuvda Mashina Qoldig'i va Mijozlar Jami Haqdorligi (Avans):**
    - **Buyurtmada Mahsulot Qoldig'i (`db.ts`, `sync.ts`, `NewOrderPage.tsx`):** `CachedProduct.available_stock` qo'shildi; `pullReferenceData` uni keshlaydi va `NewOrderPage` onlayn paytda `/products/` dan jonli yangilaydi; barcha rollar uchun tovarlar ro'yxatida (qidiruvsiz ham) va tanlangan tovar kartasida `Qoldiq: X birlik` ko'rsatiladi (`NewOrderPage.test.tsx`).
    - **Sotishda Mashina Qoldig'i (`NewSalePage.tsx`, `SaleProductList.tsx`, `MobileLayout.tsx`):** `NewSalePage` tovarlar qadamida mashina qoldig'ini (`pullVanStock`) yangilaydi; `SaleProductList` da `Mashinada: X birlik` (`intQty`, WCAG AA kontrastli rang bilan) ko'rsatiladi (`SaleProductList.test.tsx`). Live `/m/sale` tekshiruvida topilgan kontrast (`bg-emerald-700`, `bg-amber-700`, `text-gray-600`) va 44px touch-target (`O'zgartirish`, `Qoldiqni yangilash`) kamchiliklari tuzatilib, `/m/clients`, `/m/order/new` va `/m/sale` sahifalarida Lighthouse Accessibility **100/100** va Best Practices **100/100** ga yetkazildi.
    - **Jami Mijoz Haqdorligi / Avans (`MyClientsPage.tsx`):** `Mijozlarimdan jami qarzdorlik` ostida `Jami mijoz haqdorligi (avans)` va haqdor mijozlar soni alohida qatorda yashil (`text-emerald-700`) rangda ko'rsatiladi (`MyClientsPage.test.tsx`).

40. **To'liq Clean Code & Best Practices Auditi va Tuzatishlar (`/ponytail`, `/agency-frontend-developer`, `/agency-backend-architect`):**
    - **Backend tuzatishlar:**
      - `clients/migrations/0008_remove_clientadvance_deleted_at_and_more.py` va `wallet/migrations/0003_alter_distributorwallet_options.py` (`DistributorWallet.Meta(BaseModel.Meta)`): schema drift va paginatsiya `UnorderedObjectListWarning` bartaraf etildi.
      - `warehouse/services/purchase.py` (`pay_purchase`) + `warehouse/views.py`: `PurchaseViewSet.pay` atomik, `select_for_update()`, `OVERPAYMENT` cheki va `AuditLog` bilan himoyalandi; `LoadingViewSet.confirm` da `BRANCH_MANAGER` ruxsati tiklandi; `WarehouseViewSet`, `PurchaseViewSet`, `LoadingViewSet` N+1 so'rovlari tuzatildi.
      - `core/services/backup.py`: `pg_dump`/`psql` pipe deadlock (`stderr` temp fayl) bartaraf etildi, `"admin.logentry"` FK to'qnashuvi olib tashlandi va `restore_backup` himoya nusxasi yaratishdan oldin format/engine mosligini tekshiradigan qilindi.
      - `sales/views.py`, `orders/views.py`, `catalog/views.py`, `clients/services.py` (`record_client_advance`), `clients/views.py`, `sales/services/sale.py`, `orders/services/order.py`, `reports/services/branch.py`, `config/settings/{base,replit}.py`, `users/views.py` (`RefreshView` throttle): 404 `NOT_FOUND` (500 `KeyError`/`DoesNotExist` o'rniga), deterministik `select_for_update()` tartibi, `@transaction.atomic`, `branch_cards` (54 so'rovdan 2 davriy agregatga), `CONN_HEALTH_CHECKS=True` va Redis timeoutlar joriy etildi (`backend/tests/test_clean_code_fixes.py`).
    - **Frontend tuzatishlar:**
      - `Toaster.tsx`: `{ push }` `useMemo` + taymer tozalash (har toastda WebSocket qayta ulanishi bartaraf etildi, `Toaster.test.tsx`).
      - `offline/session.ts` & `SyncPage.tsx` & `offline/sync.ts` & `offline/actions.ts` & `offline/useSync.ts`: `db.debts` foydalanuvchi almashganda/chiqqanda tozalanadi (`session.test.ts`), `SyncPage` `listOutbox()` dan foydalanadi, `pullOrdersToDeliver` tranzaksiyaga olindi, `pushOutbox` tablararo `navigator.locks` bilan himoyalandi, `useSync` xatoni `SyncState.error` ga chiqaradi.
      - `app/router.tsx` & `ClientStatement.tsx` & `openBlob.ts` (`downloadBlob`) & `CompanySettingsForm.tsx` & `BackupsSection.tsx` & `DistributorCardPage.tsx` & `NewOrderPage.tsx` & `MyOrdersPage.tsx` & `NewSalePage.tsx` & `SaleProductList.tsx` & `DayCloseWizard.tsx` & `ReportsPage.tsx` & `AdminLayout.tsx`: barcha mobil/admin sahifalar lazy-load (`index` chunk `568.98 kB` -> `171.74 kB`), `ObjectURL` sizib chiqishi bartaraf etildi, `catch` + toast xato xabarlari va `useMemo` qo'shildi.
    - **Verifikatsiya:** `pytest` (**698 test**, 0 ogohlantirish), `ruff check --select F,B,DJ,I` (0 xato), `manage.py check` va `makemigrations --check` (0 drift), `tsc`, `eslint`, `vitest` (**67 fayl / 281 test**), `vite build`, `sync-frontend.sh --check` 100% muvaffaqiyatli.

41. **Ko‘p Omborli Yuklama va «Yuklamaga yig‘ish» (`/ponytail`, `/agency-frontend-developer`, `/agency-backend-architect`):**
    - **Backend (`LoadingItem.warehouse`, `loading.py`, `serializers.py`, `warehouse/views.py`, `pdf.py`, `orders/serializers.py`, `orders/views.py`, `orders/services/order.py`):**
      - `LoadingItem` ga ixtiyoriy `warehouse` FK qo‘shildi (`0011_loadingitem_warehouse.py`); `send_loading`, `confirm_loading`, `cancel_loading` har bir qatorni `item.warehouse or loading.warehouse` bo‘yicha deterministik tartibda bandlaydi/chiqim qiladi/bekor qiladi va barcha tegishli omborlarga WS yuboradi.
      - `LoadingItemSerializer` (`warehouse`, `warehouse_name`) va `LoadingSerializer` (`warehouse_names`) hamda `loading_to_pdf` ko‘p omborli qatorlarni ko‘rsatadigan qilindi.
      - `LoadingFromOrdersSerializer`, `OrderViewSet.build_loading` va `build_loading_from_orders` `warehouses: UUID[]` hamda aniq `allocations` (`{product, warehouse, quantity}`) ni qabul qiladi; tanlangan omborlar bo‘yicha mavjud qoldiqqa ko‘ra avtomatik taqsimlaydi yoki qo‘lda bo‘lish imkonini beradi (`test_multi_warehouse_loading.py`).
    - **Frontend (`OrdersPage.tsx`, `LoadingForm.tsx`, `ProductLineEditor.tsx`, `LoadingsTab.tsx`, `warehouse.ts`, `orders.ts`):**
      - «Buyurtmalar → Yuklamaga yig‘ish» da bir nechta omborni bir vaqtda tanlash, har mahsulot uchun ombor bo‘yicha qoldiq va taqsimotni ko‘rish/tahrirlash hamda boshqa omborga bo‘lish qo‘shildi (`OrdersPage.test.tsx`).
      - «Ombor → Yuklamalar → + Yuklama / Tahrirlash» da qo‘shimcha omborlar tanlash va har qatorda alohida ombor hamda qoldiq ko‘rsatkichidan chiqim qilish qo‘shildi (`LoadingsTab.test.tsx`).
    - **Verifikatsiya:** `pytest` (**62 fayl / 701 test**), `ruff check --select F,B,DJ,I` (0 xato), `manage.py check` va `makemigrations --check` (`No changes detected`), `tsc`, `eslint`, `vitest` (**68 fayl / 283 test**), `vite build`, `sync-frontend.sh --check` 100% muvaffaqiyatli.

42. **Production Deploy Uchun `.env` va Docker Compose Moslashtirildi:**
    - Ildiz `.env` fayli kuchli kriptografik kalitlar (`SECRET_KEY`, `POSTGRES_PASSWORD`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `TELEGRAM_CREDENTIAL_KEYS`, `TELEGRAM_WEBHOOK_SECRET`, `HEALTH_DETAIL_TOKEN`) hamda `DATABASE_URL` bilan yaratildi (`chmod 600`, `.gitignore` orqali himoyalangan).
    - `docker-compose.yml` da `TELEGRAM_CREDENTIAL_KEY_VERSION` va `TELEGRAM_CREDENTIAL_KEYS` `x-backend-env` ga qo‘shildi, `.env.example` esa `DATABASE_URL`, `TELEGRAM_CREDENTIAL_KEYS` va tirnoqlangan `DJANGO_SUPERUSER_NAME` bilan yangilandi.

43. **VPS Serverga Production Deploy Qilindi (`51.161.176.221`, `/opt/meyfu`, `replica/deploy.md`):**
    - `docker/nginx/Dockerfile`, `.dockerignore`, `docker/nginx/nginx.conf` va `docker-compose.yml` orqali React SPA (`frontend/`) Nginx konteynerida multi-stage build bilan `/`, `/api/` va `/ws/` uchun sozlandi; `ADMIN_URL=api/django-admin/` etib belgilandi.
    - `backend/config/settings/prod.py` ga `USE_HTTPS` bayrog'i qo'shildi (`USE_HTTPS=False` hozircha HTTP IP `http://51.161.176.221` uchun; domen DNS va TLS ulangach `True` qilinadi).
    - Docker Hub `minio/minio` va `minio/mc` tasvirlari yopilgani sababli `docker-compose.yml` da `cgr.dev/chainguard/minio:latest` va `pgsty/mc:latest` ishlatildi.
    - Ubuntu 26.04 LTS serverda (`51.161.176.221`) Docker `29.1.3`, Docker Compose `v2.40.3`, UFW (`OpenSSH`, `80/tcp`, `443/tcp`) o'rnatildi, `/opt/meyfu` ga tozalangan `.env` (`600`) yuklandi, stack ishga tushirildi va `seed_base` bajarildi.
    - Jonli HTTP endpointlar (`http://51.161.176.221/`, `/login`, `/api/v1/health/`, `/api/django-admin/login/`, `/static/admin/css/base.css`) HTTP 200 bilan tasdiqlandi.
    - HTTP nosekur kontekstda (`http://51.161.176.221`) `crypto.randomUUID()` yo'qligi sabab yuzaga kelgan login/outbox xatosi `frontend/src/shared/lib/uuid.ts` (`generateUuid`: `crypto.randomUUID` -> `crypto.getRandomValues` RFC-4122 v4 fallback) orqali `device.ts` va `outbox.ts` da tuzatildi, `uuid.test.ts` qo'shildi hamda VPS Nginx/frontend qayta deploy qilindi.
    - Post-edit verifikatsiya: `pytest` (**701/701**), `ruff` (0 xato), `vitest` (**69 fayl / 284 test**), `eslint` & `tsc -b` & `vite build` (0 xato), `sync-frontend.sh --sync` & `--check` OK.

44. **GitHub Actions Orqali VPS ga Avtomatik Deploy (`deploy.yml`):**
    - `.github/workflows/deploy.yml` yaratildi: `main` branchga har `push` qilinganda (`verify` bosqichidan keyin) `rsync` bilan `/opt/meyfu` ni yangilaydi (`.env`, `backups/`, `*.sql`, `*.sqlite3` saqlab qolinadi), `docker compose up -d --build --remove-orphans` bajaradi va `http://127.0.0.1/api/v1/health/` ni tekshiradi.
    - VPS da maxsus SSH deploy kaliti (`/home/ubuntu/.ssh/github_actions_deploy`) yaratilib `~/.ssh/authorized_keys` ga qo'shildi.

45. **Neon PostgreSQL Ma'lumotlar Bazasi VPS (`51.161.176.221`) Serverga Tiklandi:**
    - Neon (`ep-curly-hall-b3mg8iap`) bazasidan `pg_dump` orqali `backups/neon-production.sql` (`3.9 MB`, `24 028` qator) yuklab olindi.
    - PostgreSQL 16 mosligi uchun `pg_dump 18` direktivalari (`\restrict`, `\unrestrict`, `SET transaction_timeout = 0;`) tozalanib, avval `meyfu_staging` bazasida `-v ON_ERROR_STOP=1` bilan tekshirildi.
    - Schema taqqoslash (`information_schema.columns` va `pg_indexes`) 100% mos (`0` farq) chiqqanidan so‘ng qolgan `70` ta Django migratsiya yozuvi `migrate --fake` orqali sinxronlandi (`makemigrations --check --dry-run`: `No changes detected`), avvalgi baza `/opt/meyfu/backups/pre-neon-restore.sql` ga saqlanib `meyfu_staging` -> `meyfu` (`ALTER DATABASE RENAME`) qilindi va `_system` sxemasi tozalandi.
    - Jonli natija: `13` foydalanuvchi, `118` faol mahsulot, `421` faol mijoz, `163` buyurtma, `121` sotuv, `610` qarz, `3` faol ombor, `142` ombor qoldig‘i, `48` yuklama tiklandi; `http://51.161.176.221/api/v1/health/` → `200 OK`. `check_integrity` Neonning o‘zidan kelgan tarixiy 19 ta jurnal farqini (10 mashina qoldig‘i, 1 kassa, 8 eski buyurtma `ZAK-2026-00004..00011`) ko‘rsatdi.

46. **`/ponytail-audit` Bo'yicha Topilgan Server va Runtime Kamchiliklari Tuzatildi:**
    - **MinIO S3 Tashqi Proxy (`backend/apps/core/storage.py`, `base.py`, `docker/nginx/nginx.conf`, `docker-compose.yml`):** `ProxiedS3Storage` (`AWS_S3_PUBLIC_PREFIX=/s3`) + Nginx `location /s3/` (`Host minio:9000`) bilan imzolangan media havolalari brauzerdan `200 OK`, imzosiz so‘rovlar `403` bo‘ladigan qilindi (`test_storage_proxy.py`).
    - **JWT Refresh `404` Tsikli (`backend/apps/users/views.py`, `frontend/src/shared/api/client.ts`):** `RefreshView` da `ObjectDoesNotExist` → `401 InvalidToken`, `isRefreshRejected` da esa `404` ham `/login` ga chiqarib yuboradigan qilindi (`test_auth.py`, `client.refresh.test.ts`).
    - **HTTP PIN Himoyasi (`frontend/src/shared/lib/pinLock.ts`, `PinSettings.tsx`):** `isPinSupported()` (`crypto.subtle`) tekshiruvi qo‘shilib, HTTP da PIN o‘rnatish xavfsiz xabar bilan cheklandi (`pinLock.test.ts`).
    - **Backup, Restart, Security Headers, Gzip, Swap, `LOGIN_URL`:** `backup` konteyneri dublikati olib tashlanib (`Celery scheduled_backup_task` → haqiqiy `db_20261206_134355.sql.gz` 1.03 MB + `.meta.json` tasdiqlandi), `scripts/backup.sh` atomik qilindi; barcha servislarga `restart: unless-stopped` va Redis `--maxmemory 256mb --maxmemory-policy noeviction` qo‘shildi; Nginx da `gzip` va `X-Frame-Options`/`nosniff`/`Referrer-Policy` headerlari yoqildi; `LOGIN_URL` → `/api/django-admin/login/` qilindi; VPS da `2 GiB` `/swapfile` yoqildi.
    - **Verifikatsiya:** `pytest` (**704/704**), `ruff` (0 xato), `eslint` & `tsc -b` & `vite build` (0 xato), `vitest` (**69 fayl / 286 test**), `sync-frontend.sh --check` OK; VPS jonli testlarda barchasi tasdiqlandi.

47. **`meyfubase.uz` Domeni va Caddy Avtomatik HTTPS Reverse Proxy Sozlandi:**
    - `.env` va `/opt/meyfu/.env` da `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` ga `meyfubase.uz` va `www.meyfubase.uz` qo‘shildi (`HTTP_BIND=127.0.0.1`, `HTTP_PORT=8080`, `NUM_PROXIES=2`).
    - `docker/nginx/nginx.conf` da `server_name meyfubase.uz www.meyfubase.uz _;` va `map $http_x_forwarded_proto $proxy_proto` qo‘shilib, tashqi TLS proxy (`https`) sxemasi saqlanadigan qilindi; `docker-compose.yml` da `${HTTP_BIND:-0.0.0.0}` va `${NUM_PROXIES:-1}` parametrlashtirildi.
    - VPS da `caddy` (`2.6.2-14`) `:80/:443` ga o‘rnatilib `/etc/caddy/Caddyfile` sozlandi (`http://51.161.176.221` va `meyfubase.uz, www.meyfubase.uz` -> `127.0.0.1:8080`). DNS tarqalgach avtomatik SSL olinadi.

48. **WebSocket `redis.exceptions.TimeoutError` (#3) va Caddy Let's Encrypt (#4) Tuzatildi:**
    - `backend/config/settings/base.py`: `CHANNEL_LAYERS` ga `socket_timeout: 15`, `socket_connect_timeout: 5` qo‘shildi (`redis-py 8.2` da `DEFAULT_SOCKET_TIMEOUT=5` `channels_redis` `brpop_timeout=5` bilan to‘qnashib WebSocket’ni har 6-10s da uzib yuborayotgan edi); `backend/tests/test_realtime.py` da regressiya testi qo‘shildi (`705/705 pytest` + `ruff` 0 xato).
    - VPS `/etc/caddy/Caddyfile` ga `acme_ca https://acme-v02.api.letsencrypt.org/directory` qo‘shilib ZeroSSL 422 xatoliklari yo‘qotildi; VPS da `7.5s` bo‘sh kutishdan keyingi `WS_REDIS_ROUNDTRIP_OK` hamda uzluksiz `WSCONNECT` tasdiqlandi.
    - Caddy backoff reset (`systemctl restart caddy`), `http://127.0.0.1, http://localhost` HTTP healthcheck ruxsati (`LOCAL_HTTP:200`, `PUBLIC_HTTP:200`) va o‘z-o‘zini o‘chiruvchi 5 daqiqalik `/usr/local/sbin/caddy-cert-watch.sh` (`/etc/cron.d/caddy-cert-watch`) qo‘shildi — `.uz` bosh serverlari (`ns1..ns4.uz`) `meyfubase.uz` ni chiqarishi bilanoq SSL avtomatik olinadi (`whois` `Status: ACTIVE`, `Updated Date: 07-Dec-2026`).

49. **Performance `/ponytail-audit` `Must fix` Bandlari Tuzatildi:**
    - **HTTP vs WebSocket ajratildi (#1):** `docker-compose.yml` va `docker-compose.dev.yml` da HTTP API/Admin uchun alohida `api` servisi (`gunicorn config.wsgi:application --bind 0.0.0.0:8001 --workers 3 --threads 2 --timeout 120`) qo‘shildi, `web` (`daphne`) faqat `/ws/` uchun qoldirildi (`docker/nginx/nginx.conf`); `backend/apps/warehouse/pdf.py` (`purchase_to_pdf`) tayyor `ProductImage.thumbnail` va `prefetch_related("product__images")` dan foydalanadigan qilindi.
    - **SQL Qarz Guruhlash (#2):** `DebtViewSet.by_client` (`backend/apps/sales/views.py`) Python sikli/saralashidan PostgreSQL `GROUP BY` + `Case`/`When` + SQL `Paginator` ga o‘tkazildi (`backend/tests/test_sales.py::test_debts_by_client_sql_pagination_ordering_and_filters` qo‘shildi).
    - **Search Debounce va Dashboard Tick (#3–#4):** `MyClientsPage.tsx`, `DebtsPage.tsx`, `MobileAdminDebts.tsx` ga `useDebounce(..., 300)` ulandi, `ClientsPage.tsx` `ClientsMap` ga debounced `table.params.search ?? ''` beradi; `useEventStream.ts` da `dashboard.tick` endi `['admin-sales']` ni invalidatsiya qilmaydi va `['dashboard']` KPI ni joyida yangilaydi; `DashboardPage.tsx` polling `60_000`ms ga tushirildi; `_DASHBOARD_TTL = 35`s (`aggregates.py`) va `dashboard_tick` `dashboard(refresh=True)` (`realtime/tasks.py`) ga o‘tkazildi.
    - **Paginatsiya Cheklovi (#5):** `DefaultPagination.max_page_size` `200` dan `500` ga oshirildi (`backend/apps/core/pagination.py`).
    - **Verifikatsiya:** `ruff` (`0` xato), `makemigrations --check` (`No changes`), `pytest` (`706` test 100% o‘tdi), `eslint` (`0` xato), `tsc -b --noEmit` (`0` xato), `vitest` (`69` fayl / `286` test), `vite build` (`OK`), `sync-frontend.sh --sync & --check` (`OK`), `docker compose config -q` (prod va dev valid).

50. **O'lchov birligi va Qadoq Turi ("1 xalta ichida 10 xalta") Muammosi Tuzatildi:**
    - **Backend (`backend/apps/catalog/serializers.py`, `product_import.py`, `migrations/0008_fix_container_unit_products.py`):** `ProductSerializer.validate` endi `pack_quantity > 1` holatida `package_type` bo‘sh bo‘lishini yoki `unit.short_name` bilan bir xil bo‘lishini rad etadi (`400`); Excel import va `0008` idempotent data migratsiyasi esa konteyner birligi (`xalta`, `quti`, `karopka`, `qop`, `pachka`, `blok`) + `pack_quantity > 1` bo‘lgan eski yozuvlarni avtomatik `package_type=<konteyner>, unit=dona` ga normalizatsiya qiladi (qoldiq va narx birligi saqlangan holda).
    - **Frontend (`format.ts`, `ProductForm.tsx`, `ProductTable.tsx`, `ProductLineEditor.tsx`, `SaleProductList.tsx`, `NewOrderPage.tsx`, `PriceFormulaCard.tsx`):** `packConversionLabel` umumiy helperi qo‘shildi (bir xil birliklarda tenglama ko‘rsatilmaydi); `ProductForm` ga `quti` qadoq turi hamda `xalta`/`quti` + `pack_quantity > 1` kiritilganda avtomatik `Qadoq turi: xalta/quti, Ichki birlik: dona` moslashishi va qadoqsiz holatda `pack_quantity=1` qoidalari qo‘shildi.
    - **Verifikatsiya:** `pytest` (**708/708**), `ruff` (`0` xato), `makemigrations --check` (`No changes`), `eslint` (`0` xato), `tsc -b --noEmit` (`0` xato), `vitest` (**69 fayl / 289 test**), `vite build` (`OK`), `sync-frontend.sh --sync & --check` (`OK`).

51. **OpenStreetMap Xarita `403 Access blocked` (`Referrer-Policy`) Muammosi Tuzatildi:**
    - `docker/nginx/nginx.conf`: Barcha 5 ta blokdagi `Referrer-Policy "same-origin"` -> `"strict-origin-when-cross-origin"` ga o‘zgartirildi, shunda `https://tile.openstreetmap.org` ga ketadigan xarita so‘rovlarida domen `Referer` yuboriladi.
    - `backend/tests/test_deploy_config.py`: `test_nginx_referrer_policy_allows_external_map_tiles` qo‘shildi (`27/27 passed`, `ruff` 0 xato).

52. **Mijoz Avans Balansi (`advance_balance`) — Mobil Sotuv, Buyurtma Topshirish, `resolve_conflict` va `check_integrity` To‘liq Tuzatildi:**
    - **Backend (`backend/apps/sales/services/sale.py`, `backend/apps/core/services/integrity.py`):**
      - `_split_payment` ajratilib, `resolve_conflict(..., accept=True)` ham `create_sale` kabi locked `Client.advance_balance` dan `advance_used` yechadigan hamda `paid_amount`/`debt_amount` ni qayta hisoblaydigan qilindi; `create_sale` ichida `CONFLICT` holatda ham mijoz qatori `select_for_update()` bilan bazadan yangilanadigan qilindi.
      - `integrity.py`: `_client_advance_mismatches()` (`SUM(ClientAdvance) - SUM(Sale.advance_used)`) hamda `--fix` uchun `_FIX_TARGETS["client_advance"]` qo‘shildi.
    - **Frontend & Offline (`actions.ts`, `NewSalePage.tsx`, `MyOrdersPage.tsx`, `receiptPdf.ts`, `escpos.ts`, `SalesPage.tsx`):**
      - `saveSaleLocal` va `fulfillOrderLocal` Dexie tranzaksiyasida lokal `db.clients.advance_balance` ni ham kamaytiradigan qilindi; `NewSalePage` va `MyOrdersPage` (`FulfillScreen`) `advanceUsed`/`payable` hisob-kitobi, `ARALASH` qarz validatsiyasi, UI ko‘rsatkichlari va `ReceiptDoc` (`Avansdan yechildi` qatori) qo‘shildi; admin `SalesPage.tsx` da `advance_used > 0` holati ko‘rsatildi.
    - **Verifikatsiya:** `pytest` (`711` test yig‘ildi va 100% o‘tdi), `ruff` (`0` xato), `makemigrations --check` (`No changes`), `eslint` (`0` xato), `tsc -b --noEmit` (`0` xato), `vitest` (`69` fayl / `291` test), `vite build` (`OK`), `sync-frontend.sh --sync & --check` (`OK`).

53. **Minimal Narx (`min_price`) Butunlay Olib Tashlandi va Omborchi Uchun Haqdor Mijozlar Filtri Qo‘shildi:**
    - **Backend (`catalog`, `sales`, `users`, `warehouse`, `core`):**
      - `Product.min_price`, `ProductPrice.min_price`, `BranchPrice.min_price` (`catalog/0009`), `SaleItem.below_min_price` (`sales/0011`) va `DistributorProfile.can_sell_below_price` (`users/0013`) maydonlari hamda migratsiyalar bilan butunlay olib tashlandi.
      - `create_sale` (va uning ichida buyurtmani yetkazish/tasdiqlash `fulfill_order` hamda `give_order_on_debt`), `ProductSerializer`, `BranchPriceSerializer`, `product_import.py`, `pricing.py`, `filters.py` va `PriceBelowMinimum` xatosidan minimal narx tekshiruvi to‘liq chiqarib tashlandi.
    - **Frontend (`SaleProductList.tsx`, `NewSalePage.tsx`, `BranchPricesPage.tsx`, `StaffForm.tsx`, `offline/db.ts`, `sync.ts`, `guides.ts`, `MyClientsPage.tsx`):**
      - Barcha `min_price`, `can_sell_below_price` maydonlari va sotuvdagi minimal narx ogohlantirishi olib tashlandi.
      - `MyClientsPage.tsx`: `Jami mijoz haqdorligi (avans)` qatori bosiladigan tugmaga aylantirilib, ustiga bosilganda faqat haqdor (`advance_balance > 0`) mijozlarni filterlab ko‘rsatadigan (`aria-pressed`) toggle qo‘shildi.
    - **Verifikatsiya:** `pytest` (`708` test yig‘ildi va 100% o‘tdi), `ruff` (`0` xato), `makemigrations --check` (`No changes`), `eslint` (`0` xato), `tsc -b --noEmit` (`0` xato), `vitest` (`69` fayl / `292` test), `vite build` (`OK`, 132 entries), `sync-frontend.sh --sync & --check` (`OK`).

54. **"Olganlarim" ("Buyurtmani berish") va "Yetkazishim" (`fulfill`) da Marshrut Tekshiruvi Olib Tashlandi:**
    - `backend/apps/sales/services/sale.py` (`create_sale`) va `backend/apps/orders/services/order.py` (`fulfill_order`, `give_order_on_debt`): `create_sale` ga `check_route: bool = True` qo‘shildi va `fulfill_order` ichida `check_route=False` uzatildi. Natijada ham **Olganlarim -> Buyurtmani berish** (`give_order_on_debt`), ham **Yetkazishim -> fulfill** (online va offline `bulk-sync`) boshqa marshrutdagi haydovchiga yuklangan buyurtmalarda `CLIENT_NOT_ON_ROUTE` bermaydi (buyurtma yaratish va to‘g‘ridan-to‘g‘ri sotuvlarda marshrut tekshiruvi saqlandi).
    - `backend/tests/test_orders.py`: `test_give_order_on_debt_ignores_route_check_on_confirmed_loading` va `test_fulfill_order_ignores_route_check_for_assigned_driver` qo‘shildi (`67 passed` in `test_orders.py`+`test_sales.py`; to‘liq `pytest`: `710` test yig‘ildi va 100% o‘tdi, `ruff` `0` xato).

55. **Marshrut Tekshiruvi Auditi (#1–#6 Bandlar) To‘liq Tuzatildi:**
    - **Backend (`order.py`, `orders/views.py`, `sale.py`, `debt.py`, `sale_return.py`, `sync.py`, `clients/views.py`):**
      - (#1) `give_order_on_debt` tasdiqlangan yuklamadan yopilganda `AuditLog` (`order.given_on_debt_loaded`) yozadigan va mashina egasi boshqa bo‘lsa unga `order.delivered` bildirishnomasi yuboradigan qilindi.
      - (#2) `collect_debt_payment` va `create_sale_return` marshrutdan tashqari yetkazilgan buyurtmadan kelgan qarz/sotuv bo‘yicha to‘lov va qaytarishga ruxsat beradigan qilindi.
      - (#3) Offline `bulk-sync` (`strict=False` / `offline=True`) da mijoz marshruti o‘zgarib qolgan qarz to‘lovi va qaytarishlar tashlab yuborilmasdan `AuditLog` (`debt_payment.off_route_sync`, `sale_return.off_route_sync`) bilan saqlanadigan qilindi.
      - (#4, #6) `ensure_client_accessible` umumiy helperi yaratilib `create_order`, `sync.py` (`_handle_visit`, `_handle_order_create`), `clients/views.py` dagi takroriy tekshiruvlar va `orders/views.py` dagi dublikat blok olib tashlandi.
      - (#5) `_guard_loading_confirmed` ajratilib `fulfill_order` ham `DRAFT`/`SENT` yuklamali buyurtmani (`LOADING_NOT_CONFIRMED`) bloklaydigan qilindi.
    - **Verifikatsiya:** `ruff` (`0` xato), `makemigrations --check` (`No changes`), `test_orders.py + test_sales.py + test_clients.py + test_order_taker.py` (`113 passed`), to‘liq `pytest` (`712` test yig‘ildi va 100% o‘tdi).

56. **Xavfsizlik Auditi (#1–#5 Bandlar) Tuzatildi va Qayta Skanlandi:**
    - **Backend (`ocr/views.py`, `ocr/serializers.py`, `ocr/services/preprocess.py`, `providers.py`, `scan.py`, `users/views.py`):**
      - (#1) `InvoiceScanViewSet.create` ga `ensure_same_branch` va `WAREHOUSE` xodimi uchun `WAREHOUSE_MISMATCH` (`403`) tekshiruvi qo‘shildi.
      - (#2) `UserViewSet._branch_extra` va `perform_update`: `BRANCH_MANAGER` o‘z ruxsat bayroqlari (`can_*`) hamda `is_active` ni o‘zgartira olmaydi (`403`); ruxsat/ombor/parol o‘zgarishlari `AuditLog` ga yoziladi.
      - (#3) OCR tasvirlari uchun 10 MB hajm chegarasi, `>2048px` kichraytirish, magic-byte MIME aniqlash (`png`/`webp`/`gif`/`jpeg`) hamda LLM natijalarida `items[:200]`, `confidence ∈ [0,1]` va manfiy sonlarni (`qty<=0`, `price<0` -> `None`) cheklash joriy qilindi.
      - (#5) `docker-compose.yml` (`minio-init`) da `AWS_SECRET_ACCESS_KEY:?required` majburiy qilindi.
    - **Frontend (`authStore.ts`):**
      - (#4) `useAuthStore.clear()` chaqirilganda `pinLock.lock()` ham ishga tushib, `sessionStorage` dagi PIN unlock holati tozalanadigan qilindi (offline PWA talabi sababli `localStorage` dagi cross-tab refresh mexanizmi saqlandi).
    - **Verifikatsiya:** `ruff` (`0` xato), `makemigrations --check` (`No changes`), `test_ocr.py + test_branch_isolation.py` (`61 passed`), to‘liq `pytest` (`715` test yig‘ildi va 100% o‘tdi), `eslint` (`0` xato), `tsc -b --noEmit` (`0` xato), `vitest` (`69` fayl / `293` test), `vite build` (`OK`, 132 entries), `sync-frontend.sh --sync & --check` (`OK`).

57. **Ma’lumotlar Bazasi va ORM Optimizatsiyasi (`/ponytail` + `/agency-data-engineer`):**
    - **Hisobot va Dashboard N+1/Scan Tuzatishlari (`branch_compare.py`, `aggregates.py`):**
      - `branch_comparison` har filial uchun ~9 ta alohida so‘rov yuborish o‘rniga `_group_sum` / `values(...).annotate(...)` orqali barcha filiallarni doimiy (~9 ta) batch so‘rovda yig‘adigan qilindi.
      - `debt_aging` Python siklida barcha qarzlarni aylanish o‘rniga PostgreSQL shartli agregatsiyasi (`Sum(..., filter=Q(...))`) hamda guruhlangan `values("client_id", ...).annotate(Min("due_date"))` ga o‘tkazildi.
      - `_dashboard_compute` (30 soniyalik `dashboard_tick`) da `active_distributors` va `flagged_sales` asosiy `sales.aggregate(...)` ichiga birlashtirilib (`-2` skan), `ClientVisit.checked_in_at__date=day` indeksdan foydalanuvchi kunlik `[day_start, day_end)` oralig‘iga almashtirildi.
    - **Yangi Indekslar va PostgreSQL `pg_trgm` (`sales`, `clients`, `warehouse`, `orders`):**
      - `Sale` (`(branch, date, status)`, `(branch, -created_at)`), `SaleReturn` (`(branch, -date)`), `Debt` (ochiq qarzlar uchun partial indekslar: `debt_open_status_due_idx`, `debt_client_open_due_idx`), `Client` (`(branch, name)`), `ClientVisit` (`(-checked_in_at)`), `ClientAdvance` (`(client, -date)`), `Stock` (`stock_active_prod_wh_idx` partial `is_deleted=False`), `Purchase`/`Loading`/`Transfer` (`warehouse`/`from_warehouse`/`to_warehouse` + `status` + `-date`), `Order` (`(client, -date)`, `(loading, status)`) qo‘shildi va migratsiyalar yaratildi (`clients/0009`, `orders/0004`, `sales/0012`, `warehouse/0012`).
      - PostgreSQL `icontains` qidiruvlari (`Client.name`, `Client.phone`, `Product.name`, `Sale.number`) uchun `sales/0013_pg_trgm_search_indexes.py` (`atomic=False`, `TrigramExtension` + `CREATE INDEX CONCURRENTLY`) qo‘shildi (SQLite test muhitida xavfsiz o‘tkazib yuboriladi).
    - **PostgreSQL 16 Docker Tuning (`docker-compose.yml`):** `db` servisiga `shared_buffers=256MB`, `effective_cache_size=768MB`, `work_mem=8MB`, `maintenance_work_mem=64MB`, `random_page_cost=1.1`, `effective_io_concurrency=200`, `shared_preload_libraries=pg_stat_statements`, `log_min_duration_statement=500` qo‘shildi (`docker compose config --quiet` OK).
    - **Verifikatsiya:** `test_query_counts.py` ga `test_branch_comparison_query_count_is_bounded` va `test_debt_aging_buckets_and_query_count` qo‘shildi; `ruff` (`0` xato), `makemigrations --check --dry-run` (`No changes detected`), to‘liq `pytest backend/` (**717 passed in 45.86s**).

58. **Docker va Docker Compose Yig‘ildi (`docker/Dockerfile`):**
    - `docker/Dockerfile` da `pip install` tarmoq timeout sababli yiqilmasligi uchun `--default-timeout=120 --retries 5` qo‘shildi.
    - `docker compose config --quiet`, `docker compose -f docker-compose.yml -f docker-compose.dev.yml config --quiet`, `bash scripts/sync-frontend.sh --check` va `docker compose build` (`web`, `api`, `worker`, `beat`, `nginx` — 5/5 tasvir) muvaffaqiyatli yig‘ildi.

59. **Django Admin Orqali Mijoz Joriy Qarzini (`current_debt`) Tuzatish (`clients/admin.py`, `sales/services/debt.py`):**
    - `adjust_client_debt()` servisi qo‘shildi: `current_debt` oshirilsa `create_opening_debt` orqali sotuvsiz `Debt` ochadi, kamaytirilsa avval boshlang‘ich qarzlarni (`sale=None`), yetmasa oxirgi ochiq sotuv qarzlarining `amount`/`remaining`/`status` qiymatlarini moslashtiradi va `AuditLog` (`client.debt_adjusted`) yozadi (`SUM(Debt.remaining) == Client.current_debt` yaxlitligi saqlanadi).
    - `ClientAdmin` da `readonly_fields = ("current_debt",)` olib tashlandi, `list_editable = ("current_debt",)` hamda manfiy qiymatni bloklovchi `ClientAdminForm.clean_current_debt` qo‘shildi; boshqa maydonlar saqlanganda parallel sotuv/to‘lovdan kelgan `current_debt` ustiga yozilib ketmasligi ta’minlandi.
    - **Verifikatsiya:** `test_clients.py` ga `test_django_admin_can_adjust_client_current_debt` qo‘shildi; `ruff` (`0` xato), `makemigrations --check --dry-run` (`No changes detected`), `pytest backend/tests/test_clients.py backend/tests/test_sales.py backend/tests/test_finance.py` (`75 passed in 11.28s`).

60. **Mobil Qarz To‘lovida PostgreSQL «Ichki xatolik», Kesh Yangilanishi va Summa Tuzatildi (`debt.py`, `MyClientsPage.tsx`, `DebtCollectPage.tsx`, `sync.ts`):**
    - `collect_debt_payment` da `Debt.objects.select_for_update().select_related("sale", "sale__order")` nullable FK outer join bilan PostgreSQL `NotSupportedError` berib `bulk-sync` da `"Ichki xatolik"` chiqarayotgani tuzatildi: `Debt` avval `select_for_update().get(...)` bilan qulflanadi, `Sale`/`Order` faqat `_off_route` holatida alohida o‘qiladi.
    - `MyClientsPage.tsx` (`collectMut.onSuccess`, `Math.floor(totalClientDebt)`), `DebtCollectPage.tsx` (`mutation.reset()`, `mutation.onSuccess`, `Math.floor`), va `offline/sync.ts` (`activePush` umumiy promise) yangilandi: kasrli qarzlarda tugma bloklanmaydi, onlayn to‘lovdan so‘ng `pushOutbox()` tugashi bilan mijoz qarzi darhol qayta yuklanadi; `artifacts/meyfu-app/` bilan 1:1 sinxronlandi.
    - **Verifikatsiya:** `test_collect_debt_payment_avoids_outer_join_on_select_for_update` qo‘shildi; to‘liq `.venv/bin/pytest backend/` (**719 passed in 48.97s**), `ruff` (`0` xato), `makemigrations --check --dry-run` (`No changes detected`), `sync-frontend.sh --check` (`OK`), `docker compose build` (`web`, `api`, `worker`, `beat`, `nginx` — 5/5 tasvir hamda `tsc -b && vite build` OK).

61. **Sinxronizatsiya Auditidagi Barcha Muammolar Tuzatildi (`sync.py`, `actions.ts`, `outbox.ts`, `sync.ts`, `useSync.ts`, `SyncBadge.tsx`, `MobileLayout.tsx`, `useEventStream.ts`):**
    - `actions.ts`: `applyLocalSaleEffects` umumiy helperi chiqarildi; `fulfillOrderLocal` `db.orders` dan yetkazilgan buyurtmani o‘chiradi va offline avans deltasini kuzatish uchun `client` ni saqlaydi.
    - `outbox.ts` & `sync.ts`: `unsentClientDeltas()` qo‘shilib `pullReferenceData()` / `pullDebts()` yuborilmagan qarz to‘lovi va avans ayirmalarini saqlab qoladi; `TERMINAL_CODES` kengaytirildi (`DEBT_ALREADY_PAID`, `RETURN_EXCEEDS_SOLD`, `*_FORBIDDEN`, `CLIENT_NOT_ON_ROUTE`, `BAD_NUMBER`, `UNKNOWN_OP_TYPE` va b.); `sendChunk` HTTP `400`/`413`/`422` da paketni ikkiga bo‘lib yuboradi (yoki bitta noto‘g‘ri operatsiyani `DEAD` qiladi).
    - `sync.py` & `expenses/services.py`: `(KeyError, TypeError, ValueError)` `VALIDATION_ERROR` sifatida, parallel `client_uuid` `IntegrityError` esa `DUPLICATE` sifatida qaytariladi; `expenses/services.py` izohi yangilandi.
    - `useSync.ts`, `SyncBadge.tsx`, `MobileLayout.tsx`, `useEventStream.ts`, `offline/README.md`: birinchi `FAILED`/`CONFLICT` xatoda `SyncBadge` darhol ogohlantiradi (`attentionCount`), `MobileLayout` da `fullSync(3 * 60_000)` TTL qo‘llandi, WebSocket `loading.confirmed` (`pullVanStock`) va `order.*` (`pullOrdersToDeliver`) keshni yangilaydi; `artifacts/meyfu-app/` bilan 1:1 sinxronlandi.
    - **Verifikatsiya:** `.venv/bin/pytest backend/` (**720 passed in 46.66s**), `ruff` (`0` xato), `makemigrations --check --dry-run` (`No changes`), `sync-frontend.sh --check` (`OK`), Docker frontend builder (`tsc -b && vite build`, `eslint . --max-warnings 0`, `vitest run`: **69 fayl / 296 test 100% o‘tdi**) hamda `docker compose build` (`web`, `api`, `worker`, `beat`, `nginx` — 5/5 tasvir OK).

62. **Kunni Yopishda (`DayCloseWizard`) Topshiriladigan Pul Maydoni Guruhlab Ko‘rsatildi:**
    - `DayCloseWizard.tsx` da oddiy `<input type="number">` mavjud `AmountInput` komponentiga almashtirildi (`500000` -> `500 000` + pastda so‘z bilan), `cash_expected` initialization `Math.round` bilan butun so‘mga moslandi; `artifacts/meyfu-app/` bilan 1:1 sinxronlandi.
    - **Verifikatsiya:** `DayCloseWizard.test.tsx` da `500000` → `500 000` testi qo‘shildi; Docker builder ichida `eslint . --max-warnings 0` (0 xato), `tsc -b && vite build`, `vitest run` (**69 fayl / 296 test**), `sync-frontend.sh --check` (`OK`), `docker compose build nginx` (OK).

63. **Katalog SKU/Brend/Birlik Soft-Delete `500` Xatosi va Narx Saqlash Tuzatildi (`catalog`, `core/exceptions.py`, `ProductForm.tsx`, `client.ts`):**
    - `Product.sku`, `Brand.name`, `Unit.name` dan global `unique=True` olib tashlanib, faqat `is_deleted=False` qatorlar uchun qisman unikal cheklov (`UniqueConstraint(..., condition=Q(is_deleted=False))`, migratsiya `catalog/0010`) qo‘yildi; `BrandSerializer`, `UnitSerializer`, `ProductSerializer` da faol yozuvlar uchun `UniqueValidator(queryset=...objects.all())` saqlandi va `product_import.py` da faol SKU ustuvorligi qo‘shildi.
    - `ProductSerializer.validate()` endi faqat yangi mahsulot yaratilganda yoki `cost_price` haqiqatda o‘zgarganda `wholesale_price`/`retail_price` ni tenglaydi.
    - `api_exception_handler` da kutilmagan `IntegrityError` `409 CONFLICT` JSON xatoga o‘tkazildi; frontendda `client.ts` `500` xabar matni va `ProductForm.tsx` da `SKU (qisqa nom) *` yorlig‘i aniqlashtirildi, `artifacts/meyfu-app/` bilan 1:1 sinxronlandi.
    - **Verifikatsiya:** `test_catalog.py` (3 ta yangi test, `13 passed`), to‘liq `.venv/bin/pytest backend/` (**723 passed in 60.57s**), `ruff check --ignore E501` (`0` xato), `makemigrations --check --dry-run` (`No changes detected`), Docker builder (`tsc -b && vite build` `OK` 132 entries, `eslint . --max-warnings 0` `0` xato, `vitest run`: **69 fayl / 297 test**), `sync-frontend.sh --check` (`OK`).

64. **Buyurtma Yetkazish Offline/Real-Vaqt Sinxi va `INVALID_ORDER_STATE` (`outbox.ts`, `sync.ts`, `useEventStream.ts`, `MyOrdersPage.tsx`):**
    - `outbox.ts`: `TERMINAL_CODES` ga `'INVALID_ORDER_STATE'`, `'CLIENT_BLOCKED'`, `'WAREHOUSE_REQUIRED'`, `'NO_DISTRIBUTOR'`, `'NO_PAYMENT_TYPE'` qo‘shildi — allaqachon yetkazilgan/bekor qilingan buyurtma darhol `DEAD` bo‘ladi (navbatdan o‘chirish tugmasi chiqadi va `van_stock` / `advance_balance` dan ikki marta ayirilmaydi); `unsentOrderFulfillIds()` qo‘shildi.
    - `sync.ts`: `pullOrdersToDeliver()` endi `unsentOrderFulfillIds()` ni chiqarib tashlab, hali yuborilmagan yetkazishlarni `db.orders` ga qayta tiklamaydi.
    - `useEventStream.ts` va `MyOrdersPage.tsx`: `notification.new` (`type` `order.*` bo‘lsa) va `DeliverTab` ochilishida `pullOrdersToDeliver()` chaqiriladi; `TakenTab` `giveOnDebt` da `DELIVERED` buyurtma `db.orders` dan o‘chiriladi; `artifacts/meyfu-app/` sinxronlandi.
    - **Verifikatsiya:** `outbox.test.ts` (21 test) va `sync.test.ts` (11 test) ga yangi testlar qo‘shildi; Docker builder (`tsc -b && vite build` `OK` 132 entries, `eslint . --max-warnings 0` `0` xato, `vitest run`: **69 fayl / 299 test 100% o‘tdi**), `sync-frontend.sh --check` (`OK`).

65. **Kunni Yopishda «Qo‘limdagi Pul» (`live_balance`) Avtomatik Kiritilishi (`wallet`, `dayclose`, `DayCloseWizard.tsx`):**
    - `wallet/services.py`: `live_wallet_summary()` ajratilib `wallet/views.py` dagi takroriy yordamchi funksiyalar olib tashlandi va `dayclose/views.py` (`my-today`) ga `wallet_live_balance` maydoni qo‘shildi (`DayClosePreviewSerializer` va `types/dayclose.ts` yangilandi).
    - `DayCloseWizard.tsx`: `my-today` `refetchOnMount: 'always'` bilan yangilanadi; `Topshirilayotgan naqd` avtomatik `wallet_live_balance` («Qo‘limdagi pul») bilan to‘ldiriladi (manfiy bo‘lsa `0`), 2-bosqich kartochkasida `Qo'limdagi pul (jami)` ko‘rsatildi va tezkor tugma `"Qo'limdagi pulni qo'yish"` ga yangilandi; `artifacts/meyfu-app/` bilan 1:1 sinxronlandi.
    - **Verifikatsiya:** `test_dayclose.py` + `test_wallet.py` (`23 passed in 9.31s`), to‘liq `pytest -q` (`100%` exit 0, `724` test), `ruff check --ignore E501` (`0` xato), `makemigrations --check --dry-run` (`No changes detected`), Docker builder (`tsc -b && vite build` `OK` 132 entries, `eslint . --max-warnings 0` `0` xato, `vitest run`: **69 fayl / 300 test**), `sync-frontend.sh --check` (`OK`).

---

## 2. Joriy Texnik Holat (Current Environment & State)

- **Backend:** Python 3.14 · Django 5.2 · DRF · Channels/Daphne (`backend/`) — lokal port: `8001` (`724` test), production VPS: `http://51.161.176.221` (`/opt/meyfu`, Docker Compose + Caddy)
- **Frontend (GitHub source):** React 18 · TypeScript · Vite · Dexie PWA (`frontend/`) — lokal port: `5173` (`69` test fayli / `300` test)
- **Deployable Web Artifact (Replit):** `artifacts/meyfu-app/` — `bash scripts/sync-frontend.sh --check` orqali `frontend/{src,public}` bilan 1:1 paritet (`69` test fayli / `300` test)
- **Deploy hujjati:** `replica/deploy.md`
- **Ishga tushirish:** `./start.sh` (Backend `:8001`, Frontend `:5173`) yoki pnpm workspace skriptlari
- **Bilimlar grafi:** `graphify-out/` (kod o'zgarganda `graphify update .` bilan yangilanadi)

---

## 3. Qayerdan Davom Etish Kerak (Next Steps & Priorities)

Yangi seansda foydalanuvchi aniq topshiriq bermasa yoki "qayerdan davom etamiz?" deb so'rasa, quyidagi ustuvor yo'nalishlar bo'yicha davom etiladi:

1. **Production VPS (`51.161.176.221`) Post-Deploy Sozlash (`replica/deploy.md`):**
   - `meyfubase.uz` va `www.meyfubase.uz` DNS `A` yozuvlarini `51.161.176.221` ga yo‘naltirish, `sudo systemctl reload caddy` orqali avtomatik SSL olish va `/opt/meyfu/.env` da `USE_HTTPS=True` yoqish.
2. **Production Pilot va Real Qurilma Sinovlari (`docs/pilot.md`):**
   - Android Chrome'da Web Bluetooth termal printer (`ESC/POS` 58/80mm) sinovi;
   - Buxgalter bilan 1C XML/CSV import formatini yakuniy tasdiqlash;
   - Anthropic API kaliti (OCR kerak bo‘lsa) va Telegram bot tokenini sozlash.

---

## 4. Seansni Yangilash Qoidasi (Har Bir Seans Yakunida)

Har bir vazifa yoki seans yakunida AI agent ushbu `SESSION_STATE.md` faylini yangilashi shart:
- **1-bo'limga:** Bajarilgan ish, o'zgartirilgan fayllar va commit/test natijasini qo'shish;
- **2-bo'limga:** Testlar soni, portlar yoki muhit o'zgargan bo'lsa yangilash;
- **3-bo'limga:** Tugallangan bandni olib tashlab, keyingi navbatdagi vazifani yozib qo'yish.
