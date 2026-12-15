# Hayot rejasi: Telegram bot + dashboard (GitHub'da)

Hammasi GitHub'ning o'zida ishlaydi, serverning keragi yo'q.

- **Bot** (`bot/run.py`): GitHub Actions orqali har kuni 08:00 da bugungi ishlarni, 21:00 da kechki hisobot shablonini yuboradi. Javoblaringizni har 20 daqiqada yig'ib, `docs/entries.json` ga yozadi.
- **Dashboard** (`docs/index.html`): Kun, Oy, Yil ko'rinishlari, vaqt qayerga ketgani, bajarilmagan ishlar va maslahatlar. GitHub Pages'da ochiladi.
- **Maqsadlar** `docs/config.json` da (uyqu, qadam, mashq, telefon chegarasi, jamg'arma ulushi). O'zingizniki bilan almashtiring.

## Ishga tushirish (taxminan 10 daqiqa)

1. Telegramda @BotFather ga `/newbot` yozing va tokenni oling.
2. GitHub'da yangi repo yarating va shu papkadagi hamma narsani yuklang (`.github` va `.state` papkalari ham).
3. Repo: Settings > Secrets and variables > Actions > New repository secret:
   - `BOT_TOKEN`: BotFather bergan token.
   - `CHAT_ID` (ixtiyoriy): o'zingizning Telegram ID'ingiz. Bo'lmasa, botga birinchi `/start` yozgan odam egasi bo'lib qoladi.
4. Settings > Actions > General > Workflow permissions: "Read and write permissions" ni tanlang.
5. Settings > Pages: Source "Deploy from a branch", branch `main`, papka `/docs`.
6. Actions bo'limida "hayot-bot" ni oching va Run workflow tugmasini bosing (poll). So'ng botingizga Telegramda `/start` yozing va yana bir marta Run workflow bosing.

Dashboard manzili: `https://<login>.github.io/<repo>/`

## Har kungi ish tartibi

- 08:00: bot "bugungi 3 ta ish" deb so'raydi. Har birini yangi qatordan yozib yuborasiz.
- 21:00: bot ishlaringizni ro'yxat qilib, shablon yuboradi. Shablonni nusxalab, raqamlarni to'ldirib bitta xabarda qaytarasiz. Bilmaganingizni bo'sh qoldirasiz.
- Javob dashboardga 20 daqiqagacha kechikib tushadi.
- `/shablon` buyrug'i shablonni qayta yuboradi.

## Muhim: maxfiylik

GitHub Pages bepul rejada faqat **ochiq (public) repo** bilan ishlaydi. Unda `docs/entries.json` (ishlaringiz, xarajatlaringiz, sharhlaringiz) hamma uchun ochiq bo'ladi. Ikki yo'l bor:

1. Pages'ni yoqmang, reponi yopiq (private) qoldiring. Dashboardni kompyuteringizda `docs/index.html` ni ochib, o'ng yuqoridagi "Fayldan ochish" orqali `entries.json` ni tanlab ko'rasiz. (Yopiq repoda Actions bepul rejada oyiga 2000 daqiqa beradi, bu sozlama uchun yetadi.)
2. GitHub Pro/Team tarifida yopiq repoda ham Pages ishlaydi.

Shaxsiy ma'lumot uchun birinchi yo'lni tavsiya qilaman.

## Boshqa eslatmalar

- GitHub 60 kun faolsiz repoda jadvalli ishlarni o'chirib qo'yishi mumkin. Shunda Actions bo'limida workflow'ni qayta yoqing.
- Jadval ishlari (cron) bir necha daqiqa kechikishi mumkin. Bu normal.
- Ma'lumotni qo'lda tuzatish uchun `docs/entries.json` ni tahrirlang.
