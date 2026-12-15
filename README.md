# Hayot rejasi boti (dashboard Telegramning o'zida)

Bot har kuni ertalab ishlaringizni, kechqurun kun hisobotini so'raydi. Natijalarni Telegramning o'zida grafik va matn ko'rinishida ko'rsatadi. Alohida sayt kerak emas.

## Telegram buyruqlari

| Buyruq | Nima beradi |
| --- | --- |
| /kun | Bugungi natija: bajarilgan ishlar, mashq, uyqu, vaqt qayerga ketgani, maslahatlar. `/kun 2026-12-10` bilan istalgan kun |
| /hafta | Oxirgi 7 kun: grafik rasm va tahlil |
| /oy | Joriy oy: grafik rasm va tahlil |
| /yil | Joriy yil: oylar bo'yicha grafik va tahlil |
| /shablon | Kechki hisobot shablonini qayta yuborish |

Avtomatik: kechki javobingiz saqlangach, kun natijasi o'zi keladi. Har dushanba ertalab o'tgan hafta, oyning 1-kuni o'tgan oy hisoboti yuboriladi.

## Sirlar (Settings > Secrets and variables > Actions)

- `BOT_TOKEN`: BotFather bergan token.
- `DASH_PASSWORD`: kamida 8 belgili parol. Ma'lumot shu parol bilan shifrlanib `docs/entries.enc.json` ga yoziladi. Parolni faqat shu yerga qo'yasiz, boshqa joyga kiritmaysiz, lekin nusxasini saqlab qo'ying: yo'qolsa, eski ma'lumotni ochib bo'lmaydi.
- `CHAT_ID` (ixtiyoriy): Telegram ID'ingiz.

Settings > Actions > General > Workflow permissions: "Read and write permissions".

## Botni aniq vaqtda ishga tushirish

GitHub'ning o'z jadvali (cron) kafolatsiz, yangi repolarda soatlab kechikadi. Shuning uchun botni tashqi bepul xizmat (cron-job.org) orqali ishga tushiring:

1. GitHub: Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token. Faqat shu repoga ruxsat bering, Repository permissions > **Actions: Read and write**.
2. cron-job.org da ro'yxatdan o'ting va uchta ish yarating. Hammasida:
   - URL: `https://api.github.com/repos/asilbekh400-create/ozingitop/actions/workflows/bot.yml/dispatches`
   - Method: POST
   - Headers: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`, `Content-Type: application/json`
   - Time zone: Asia/Tashkent
3. Ishlar:
   - **poll**: har 5 daqiqada, 07:00-23:59. Body: `{"ref":"main","inputs":{"mode":"poll"}}`
   - **morning**: har kuni 08:00. Body: `{"ref":"main","inputs":{"mode":"morning"}}`
   - **evening**: har kuni 21:00. Body: `{"ref":"main","inputs":{"mode":"evening"}}`

## Xarajat va maxfiylik

Har bir ishga tushish GitHub'ning hisobiga bir daqiqa yozadi. Yopiq repoda bepul limit oyiga 2000 daqiqa, 5 daqiqalik poll uchun bu yetmaydi. Ochiq repoda Actions cheksiz bepul. Ma'lumot parol bilan shifrlangani uchun ochiq repoda ham o'qib bo'lmaydi (ochiq qoladi: kod, Telegram chat raqami va commit vaqtlari). Yopiq repoda qolsangiz, pollni 15 daqiqada bir marta qiling.

## Maqsadlarni o'zgartirish

`docs/config.json`: uyqu, qadam, mashq, telefon chegarasi va jamg'arma ulushi maqsadlari.
