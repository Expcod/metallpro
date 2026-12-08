# Metall ERP — demo qo'llanma

**Kirish:** http://localhost:8022 · login `admin` / parol `admin`
(sotuvchilar: `murod` / `murod123`, `kamola` / `kamola123`)

Ishga tushirish: `F:\odoo20e\start_metall.bat`

Demo bazada **2026-yil 28-sentabrdan bugungacha** bo'lgan ~10 haftalik "jonli" faoliyat bor: xaridlar (tonnada),
ulgurji va chakana savdo (m / dona / t / list), do'kon kassasi, buyurtma asosida ishlab chiqarish, stanoklar jurnali,
o'z transportida yetkazish, yoqilg'i va xarajatlar. Hamma hujjatlar Odoo'ning haqiqiy jarayonlari orqali o'tgan
(FIFO tannarx, faktura, to'lov), shuning uchun raqamlar bir-biri bilan to'liq bog'langan.

---

## 1. Rahbariyat paneli (5 daqiqa) — *Metall ERP → Rahbariyat paneli*

- Yuqorida davr: 7 kun / 30 kun / shu oy / 90 kun.
- KPI kartalari: savdo tushumi, yalpi foyda va marja %, ombordagi metall (tonna + tannarx, mijozniki alohida),
  debitorlik (muddati o'tgani qizil), stanoklar bandligi, xarajatlar. **Har bir karta bosiladi** — hujjatlarga o'tadi.
- Savdo dinamikasi (ulgurji / chakana / ishlab chiqarish), yo'nalishlar bo'yicha tushum-foyda-marja.
- Stanoklar: ish / salt yurish / to'xtab turish soatlari, hozirgi holati, to'xtash sabablari.
- Ishlab chiqarish voronkasi (kalkulyatsiya → kelishilgan → ishlab chiqarishda → tayyor), reja/fakt farqi.
- Bichish: chiqindi va brak %, qoldiq bo'laklar. Qatnovlar marjasi (zararli reyslar ko'rinadi).
- Ombor qoldig'i turlar bo'yicha, xarajatlar yo'nalish × modda, yirik mijozlar va qarzdorlar, AYoQSh kimga sarflangan.

## 2. Bir mahsulot — to'rt birlik (TZ 1)

*Metall ERP → Sozlamalar → Metall mahsulotlar* → masalan **Armatura Ø12 A500C**:
- Asosiy birlik **kg**, nazariy og'irlik GOST formulasi bilan (0,888 kg/m, 1 xivich 11,7 m = 10,39 kg).
- Xarid **tonnada**, sotuv **metr / dona / tonna** — narx avtomatik qayta hisoblanadi.
- *Ombor → Qoldiqlar*: bir vaqtda t / kg / m / dona / m², zonalar va yacheykalar bo'yicha (A-1 Armatura, …).

## 3. Ombor: zonalar, qoldiq bo'laklar, mijoz materiali (TZ 2)

- Sergeli ombori zonalari: Xomashyo, Ulgurji (A-1…A-4 yacheykalar), Tayyor mahsulot, Qoldiq bo'laklar, Chiqindi,
  Buyurtmachi xomashyosi. Yangiyo'l ombori (B-1, B-2) va do'kon ombori.
- *Ombor → List qoldiqlari*: har bir qoldiq bo'lagi o'lchami bilan (masalan `QLD-00012 [1500×992 mm]`), qayta bichishga
  yoki arzonroq sotishga tayyor.
- *Ombor → Kimning mahsuloti qayerda*: mijozlar olib kelgan material (Lift Texnika — AISI 304 list va b.) — o'zimizning
  balansimizda emas, qiymati 0.

## 4. Bichish hujjati (TZ 3)

*Ishlab chiqarish → Bichish hujjatlari* → istalgan bajarilgan hujjat:
- Kirim (6 list × 423,9 kg) → kesilgan buyumlar + o'lchamli qoldiqlar + chiqindi (lom) + brak (sabab bilan).
- Rangli balans chizig'i, chiqish %, chiqindi %.
- Tannarx taqsimoti: qoldiq — kirim narxida, lom — lom narxida, qolgani buyumlarga. Jami **so'mma-so'm** kirimga teng.
- "Bichish akti" PDF.

## 5. Buyurtma asosida ishlab chiqarish (TZ 4) — eng kuchli qism

*Ishlab chiqarish → Buyurtmalar (ishlab chiqarish)*:
1. Buyurtmada **Spetsifikatsiya va kalkulyatsiya** sahifasi: buyum, chizma №, soni, material, sof og'irlik, rejali chiqindi %,
   texnologik bosqichlar (lazer, listogib, payvand…) daqiqalari.
2. Tizim hisoblaydi: material sarfi, stanok vaqti va narxi (amortizatsiya + energiya + yoqilg'i + mehnat), logistika,
   umumiy xarajatlar, tannarx va **tavsiya narx** (maqsadli marja bo'yicha).
3. **«Mijoz bilan kelishilgan»** maqomisiz buyurtmani tasdiqlab bo'lmaydi (sinab ko'rsating — xato chiqadi).
4. Tasdiqlangach — ishlab chiqarish buyurtmasi (MO), bosqichlar stanoklarga tushadi.
5. **Reja / fakt** sahifasi: material, stanok, mehnat, logistika, umumiy — rejaga nisbatan farq ranglar bilan.
6. Chizmalar va fayllar sahifasi.

Taklif uchun: yangi buyurtma oching, "Kronshteyn" spetsifikatsiyasini kiriting → *Kalkulyatsiya* → narx tayyor.

## 6. Stanoklar va operator terminali (TZ 5, 8)

- *Stanoklar → Operator terminali* (to'liq ekran, planshet uchun): stanok tanlanadi → navbatdagi ishlar,
  **Boshlash / Pauza / Yakunlash**, **Salt yurish**, **To'xtab turish (sabab bilan)**, **Chiqindi / brak** kiritish.
- *Stanoklar → Holat jurnali*: har bir stanokning ish / salt / to'xtash davrlari, manbasi (Bodor API, sensor, operator),
  qayta ishlangan kg, xarajat. Pivot va grafik: kun / hafta / oy kesimida.
- Bodor lazeri API orqali (shlyuz namunasi: `metall_production/tools/bodor_gateway_example.py`),
  eski stanoklar tok sensori yoki terminal orqali.

## 7. Logistika, AYoQSh va xarajatlar (TZ 6, 7)

- *Logistika va xarajatlar → Qatnovlar*: har bir reys — transport, haydovchi, masofa, yoqilg'i (me'yor bilan solishtirish),
  yetkazilgan buyurtmalar va og'irligi, **reys marjasi**. Xarajat buyurtmalarga og'irlik bo'yicha taqsimlanadi va
  ularning fakt tannarxiga tushadi.
- *Yoqilg'i (AYoQSh)*: transport, texnika (yuklagich, kran), stanoklar (generator), isitish — alohida.
- *Xarajatlar jurnali*: ulgurji / chakana / ishlab chiqarish / umumiy yo'nalishlari bo'yicha pivot.
- Kirim xarajatlari (transport, bojxona) — **og'irlik bo'yicha** tannarxga qo'shilgan (Landed costs).

## 8. Savdo, narxlar, kredit limit, do'kon (TZ 9, 10)

- Narx varaqlari: Chakana, Ulgurji (−4%, 5 t dan −6%), VIP (−7,5%). Mijoz kartasida kredit limiti va to'lov muddati.
- *Savdo*: ulgurji buyurtmalar (t / m / dona), "Mijoz o'lchami bo'yicha kesish xizmati", "Yetkazib berish xizmati".
- *Kassa (POS)*: "Do'kon kassasi (Chilonzor)" — asbob-uskunalar va mayda metall; oflayn ishlaydi.

## 9. Ma'lumot ko'chirish (TZ 11)

Har bir ro'yxatda ⚙ → *Import* (Excel): mahsulotlar, qoldiqlar, mijozlar, qarzdorlik.
