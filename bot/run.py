"""Hayot rejasi boti: GitHub Actions ichida bir martalik ishlaydi.

Rejimlar:
  python bot/run.py morning   ertalabki savolni yuboradi
  python bot/run.py evening   kechki hisobot shablonini yuboradi
  python bot/run.py poll      kelgan javoblarni o'qib, docs/entries.enc.json ga shifrlab yozadi

Faqat standart kutubxona ishlatiladi.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import report  # noqa: E402
ENC = ROOT / "docs" / "entries.enc.json"   # parol bilan shifrlangan ma'lumot
PASSWORD = os.environ.get("DASH_PASSWORD", "")
ITER = 310000
STATE = ROOT / ".state" / "state.json"
TOKEN = os.environ.get("BOT_TOKEN", "")
FIXED_CHAT = os.environ.get("CHAT_ID", "").strip()
TZ = ZoneInfo(os.environ.get("BOT_TZ", "Asia/Tashkent"))

NUM_KEYS = ["mashq", "uyqu", "qadam", "xarajat", "jamgarma",
            "ish", "oqish", "sport", "oila", "telefon", "boshqa"]
TEXT_KEYS = ["yutuq", "qiyin"]
# (kalit, taxallus boshlanishlari): tartib muhim
ALIASES = [
    ("bajarildi", ["bajar", "done"]),
    ("mashq", ["mashq"]),
    ("uyqu", ["uyqu"]),
    ("qadam", ["qadam"]),
    ("xarajat", ["xarajat", "sarf"]),
    ("jamgarma", ["jamg"]),
    ("ish", ["ish"]),
    ("oqish", ["oqish", "oqi"]),
    ("sport", ["sport"]),
    ("oila", ["oila"]),
    ("telefon", ["telefon", "bekor"]),
    ("boshqa", ["boshqa"]),
    ("yutuq", ["yutuq", "erish"]),
    ("qiyin", ["qiyin", "muammo", "tosiq", "tosqinlik"]),
]

TEMPLATE = """bajarildi (ish raqamlari, masalan 1,3):
mashq (daqiqa):
uyqu (soat):
qadam:
xarajat (so'm):
jamg'arma (so'm):
ish (soat):
o'qish (soat):
sport (soat):
oila (soat):
telefon/bekor (soat):
boshqa (soat):
yutuq (nimaga erishdim):
qiyin (nima xalaqit berdi): """


# ---------- yordamchilar ----------
def now():
    return datetime.now(TZ)


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True),
                    encoding="utf-8")



# ---------- shifrlash (AES-GCM, kalit PBKDF2 dan) ----------
def _aes(salt):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt, ITER, 32)
    return AESGCM(key)


def load_entries():
    """Shifrlangan faylni ochadi. Fayl yo'q bo'lsa: ({}, None)."""
    if not ENC.exists():
        return {}, None
    f = json.loads(ENC.read_text(encoding="utf-8"))
    salt = base64.b64decode(f["salt"])
    try:
        raw = _aes(salt).decrypt(base64.b64decode(f["iv"]),
                                 base64.b64decode(f["data"]), None)
    except Exception:
        raise SystemExit("Parol noto'g'ri: DASH_PASSWORD bu fayl parolidan farq qiladi. "
                         "Ma'lumot ustiga yozilmadi.")
    return json.loads(raw.decode("utf-8")), salt


def save_entries(entries, salt):
    salt = salt or secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    raw = json.dumps(entries, ensure_ascii=False, sort_keys=True).encode("utf-8")
    data = _aes(salt).encrypt(iv, raw, None)
    out = {"v": 1, "iter": ITER, "salt": base64.b64encode(salt).decode(),
           "iv": base64.b64encode(iv).decode(), "data": base64.b64encode(data).decode()}
    ENC.parent.mkdir(parents=True, exist_ok=True)
    ENC.write_text(json.dumps(out), encoding="utf-8")


def tg(method, **params):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.load(r)
    if not resp.get("ok"):
        raise RuntimeError(resp)
    return resp["result"]


MENU = {"keyboard": [["📅 Bugun", "📊 Hafta"], ["📈 Oy", "🗓 Yil"],
                     ["📝 Kechki hisobot", "🗓 Bugungi reja"], ["🌱 Odatlar"]],
        "resize_keyboard": True, "is_persistent": True}


def send(chat_id, text, html=False, markup=None):
    p = {"chat_id": chat_id, "text": text}
    if html:
        p["parse_mode"] = "HTML"
    if markup:
        p["reply_markup"] = markup
    return tg("sendMessage", **p)


def send_photo(chat_id, png, caption=""):
    b = secrets.token_hex(16)
    body = b""
    for name, val in (("chat_id", str(chat_id)), ("caption", caption[:1000])):
        body += (f"--{b}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"hisobot.png\"\r\n"
             "Content-Type: image/png\r\n\r\n").encode() + png + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/sendPhoto", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if not json.load(r).get("ok"):
            raise RuntimeError("sendPhoto")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------- matnni tahlil qilish ----------
def parse_num(s):
    s = re.sub(r"(?<=\d)[ _](?=\d{3}\b)", "", s.strip())
    m = re.search(r"-?\d+(?:[.,]\d+)?", s)
    if not m:
        return None
    v = float(m.group().replace(",", "."))
    return int(v) if v == int(v) else v


def canon_key(raw):
    k = re.sub(r"[^a-z]", "", re.sub(r"[ʻ’'`]", "", raw.lower()))
    for key, starts in ALIASES:
        if any(k.startswith(s) for s in starts):
            return key
    return None


def parse_pairs(text):
    """'kalit: qiymat' qatorlarini lug'atga aylantiradi. Bo'sh qiymatlar tashlanadi."""
    out, bad = {}, []
    for line in text.splitlines():
        if ":" not in line:
            continue
        raw, val = line.split(":", 1)
        key = canon_key(raw)
        val = val.strip()
        if key is None or not val:
            continue
        if key == "bajarildi":
            if re.search(r"yo.?q|^0$", val.lower()):
                out[key] = []
            else:
                out[key] = sorted({int(x) for x in re.findall(r"[1-9]", val)})
        elif key in TEXT_KEYS:
            out[key] = val
        else:
            n = parse_num(val)
            if n is None:
                bad.append(raw.strip())
            else:
                out[key] = n
    return out, bad


def parse_tasks(text):
    tasks = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", line).strip()
        if line:
            tasks.append(line)
    return tasks[:5]


# ---------- xabarlar ----------
def evening_text(day, entries):
    tasks = entries.get(day, {}).get("tasks", [])
    lst = "\n".join(f"{i}. {esc(t)}" for i, t in enumerate(tasks, 1)) or "(ertalab ish kiritilmagan)"
    return (f"<b>Kechki hisobot, {day}</b>\n\nBugungi ishlar:\n{lst}\n\n"
            "Shablonni bosib nusxalang, to'ldirib bitta xabarda yuboring. "
            "Bilmaganingizni bo'sh qoldiring.\n\n"
            f"<pre>{esc(TEMPLATE)}</pre>")


FORM = [
    ("mashq", "Mashq", [(0, "0"), (15, "15"), (30, "30"), (45, "45"), (60, "60")]),
    ("uyqu", "Uyqu", [(5, "5"), (6, "6"), (7, "7"), (8, "8"), (9, "9")]),
    ("qadam", "Qadam", [(3000, "3k"), (5000, "5k"), (8000, "8k"), (10000, "10k")]),
    ("xarajat", "Xarajat", [(0, "0"), (50000, "50k"), (100000, "100k"), (200000, "200k")]),
    ("jamgarma", "Jamg'arma", [(0, "0"), (20000, "20k"), (50000, "50k"), (100000, "100k")]),
    ("ish", "Ish soat", [(0, "0"), (2, "2"), (4, "4"), (6, "6"), (8, "8")]),
    ("oqish", "O'qish", [(0, "0"), (1, "1"), (2, "2"), (3, "3")]),
    ("sport", "Sport", [(0, "0"), (1, "1"), (2, "2")]),
    ("oila", "Oila", [(0, "0"), (1, "1"), (2, "2"), (3, "3")]),
    ("telefon", "Telefon", [(0, "0"), (1, "1"), (2, "2"), (3, "3"), (4, "4")]),
    ("boshqa", "Boshqa", [(0, "0"), (1, "1"), (2, "2"), (3, "3"), (4, "4")]),
]


import hashlib as _h

DEFAULTS = {"mashq": 30, "uyqu": 7, "qadam": 8000, "xarajat": 0, "jamgarma": 0,
            "ish": 6, "oqish": 1, "sport": 0, "oila": 2, "telefon": 2, "boshqa": 1}
YUTUQ = ["Rejani bajardim", "Yangi narsa o'rgandim", "Sog'lom kun bo'ldi", "Pul tejadim", "Muhim ish tugadi"]
QIYIN = ["Charchoq", "Vaqt yetmadi", "Telefon chalg'itdi", "Kayfiyat yo'q", "Kutilmagan ish"]


def hid(t):
    return _h.md5(t.encode()).hexdigest()[:8]


def prev_day(day):
    return (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")


def plan_lib(day, entries):
    """Tayyor ishlar: config.json ro'yxati + kecha bajarilmay qolganlar."""
    lib = list(load(ROOT / "docs" / "config.json", {}).get("tasks", []))
    y = entries.get(prev_day(day), {})
    done = set(y.get("bajarildi", []))
    for i, t in enumerate(y.get("tasks", []), 1):
        if i not in done and t not in lib:
            lib.append(t)
    for t in entries.get(day, {}).get("tasks", []):
        if t not in lib:
            lib.append(t)
    return lib


def plan_text(day, entries):
    tasks = entries.get(day, {}).get("tasks", [])
    return (f"<b>Bugungi reja, {day}</b>\n\nIshlarni tanlang (eng ko'pi 5 ta), so'ng <b>Tasdiqlash</b>. "
            f"Kechagi bajarilmaganlar ham ro'yxatda.\nO'z ishingiz bo'lsa, shunchaki yozib yuboring.\n\n"
            f"Tanlandi: {len(tasks)}/5")


def plan_markup(day, entries):
    tasks = entries.get(day, {}).get("tasks", [])
    rows = [[{"text": ("✅ " if t in tasks else "⬜ ") + t, "callback_data": f"m:{day}:{hid(t)}"}]
            for t in plan_lib(day, entries)]
    rows.append([{"text": "🔁 Kechagi reja", "callback_data": f"q:{day}:copy"},
                 {"text": "💾 Tasdiqlash", "callback_data": f"p:{day}"}])
    return {"inline_keyboard": rows}


def send_plan(chat, day, entries):
    send(chat, plan_text(day, entries), html=True, markup=plan_markup(day, entries))


def recompute_text(e):
    for key, lib in (("yutuq", YUTUQ), ("qiyin", QIYIN)):
        tags = [lib[i] for i in e.get(key + "_t", []) if i < len(lib)]
        if e.get(key + "_x"):
            tags.append(e[key + "_x"])
        if tags:
            e[key] = ", ".join(tags)
        else:
            e.pop(key, None)


def form_text(day, entries):
    e = entries.get(day, {})
    tasks = e.get("tasks", [])
    lst = "\n".join(f"{i}. {esc(t)}" for i, t in enumerate(tasks, 1)) or "(ertalab ish kiritilmagan)"
    done = set(e.get("bajarildi", []))
    txt = (f"<b>Kechki hisobot, {day}</b>\n\nBugungi ishlar (bajarilganini bosing):\n{lst}\n\n"
           "Pastdagi tugmalarni bosib chiqing, so'ng <b>Saqlash</b>. "
           "Bosganlaringiz keyingi tekshiruvda belgilanadi (1-2 daqiqa), shoshilmasdan hammasini bosib chiqing.\n"
           "Soatlar: ish, o'qish, sport, oila, telefon, boshqa.")
    txt += ("\n\nYutuq va qiyinchiliklarni tugmalardan tanlang. Boshqa raqam yoki o'z so'zingiz: "
            "<code>xarajat: 45000</code>, <code>yutuq: ...</code>, <code>qiyin: ...</code>.")
    return txt


def form_markup(day, entries):
    e = entries.get(day, {})
    rows = [[{"text": "⚡ Odatiy kun (tez to'ldirish)", "callback_data": f"q:{day}:def"}]]
    tasks = e.get("tasks", [])
    done = set(e.get("bajarildi", []))
    if tasks:
        rows.append([{"text": ("✅" if i in done else "⬜") + f" {i}-ish", "callback_data": f"t:{day}:{i}"}
                     for i in range(1, len(tasks) + 1)])
        rows.append([{"text": "✅ Hammasi bajarildi", "callback_data": f"q:{day}:all"},
                     {"text": "⬜ Tozalash", "callback_data": f"q:{day}:none"}])
    for field, name, opts in FORM:
        cur = e.get(field)
        label = f"{name}: {cur:g}" if cur is not None else name
        row = [{"text": label, "callback_data": "n"}]
        for val, lab in opts:
            row.append({"text": ("✅" if cur == val else "") + lab, "callback_data": f"v:{day}:{field}:{val}"})
        rows.append(row)
    for key, lib, title in (("yutuq", YUTUQ, "Yutuq"), ("qiyin", QIYIN, "Qiyin")):
        sel = set(e.get(key + "_t", []))
        rows.append([{"text": f"{title}:", "callback_data": "n"}])
        for a in range(0, len(lib), 2):
            rows.append([{"text": ("✅ " if i in sel else "") + lib[i], "callback_data": f"y:{day}:{key[0]}{i}"}
                         for i in range(a, min(a + 2, len(lib)))])
    rows.append([{"text": "💾 Saqlash va natijani ko'rish", "callback_data": f"s:{day}"}])
    return {"inline_keyboard": rows}


def habit_text(day, entries):
    H = report.habits()
    n = len(entries.get(day, {}).get("odat", []))
    return (f"<b>🌱 Odatlar, {day}</b>\n\nBugun bajarganlaringizni bosing, so'ng <b>Saqlash</b>.\n\n"
            f"{report.bar(n / len(H) if H else 0)}  {n}/{len(H)}")


def habit_markup(day, entries):
    H = report.habits()
    done = set(entries.get(day, {}).get("odat", []))
    btns = [{"text": ("✅ " if i in done else "⬜ ") + h["n"], "callback_data": f"h:{day}:{i}"}
            for i, h in enumerate(H, 1)]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    rows.append([{"text": "✅ Hammasi", "callback_data": f"hq:{day}:all"},
                 {"text": "⬜ Tozalash", "callback_data": f"hq:{day}:none"}])
    rows.append([{"text": "💾 Saqlash", "callback_data": f"hs:{day}"}])
    return {"inline_keyboard": rows}


def send_habits(chat, day, entries):
    send(chat, habit_text(day, entries), html=True, markup=habit_markup(day, entries))


def send_form(chat, day, entries):
    send(chat, form_text(day, entries), html=True, markup=form_markup(day, entries))


def summary(day, entry):
    parts = []
    tasks = entry.get("tasks", [])
    if "bajarildi" in entry and tasks:
        parts.append(f"Bajarilgan ishlar: {len([i for i in entry['bajarildi'] if i <= len(tasks)])}/{len(tasks)}")
    hours = sum(entry.get(k, 0) for k in ("ish", "oqish", "sport", "oila", "telefon", "boshqa"))
    if hours:
        parts.append(f"Hisoblangan vaqt: {hours:g} soat")
    return f"Saqlandi ({day}). " + "; ".join(parts)



def send_period(chat, entries, keys, span, title, mode):
    if not keys:
        send(chat, f"{title}: ma'lumot yo'q.")
        return
    try:
        send_photo(chat, report.chart_png(entries, keys, title, mode), title)
    except Exception as e:  # rasm bo'lmasa ham matn boradi
        print("Rasm yuborilmadi:", type(e).__name__)
    send(chat, report.period_report(entries, keys, span, title), html=True)


def send_dashboard(chat, entries, kind, arg=""):
    today = now().date()
    if kind == "kun":
        day = arg if re.fullmatch(r"\d{4}-\d{2}-\d{2}", arg) else str(today)
        if day not in entries and not arg and entries:
            day = max(entries)
        send(chat, report.day_report(entries, day), html=True)
        return
    keys, span, title, mode = report.period(entries, kind, today)
    send_period(chat, entries, keys, span, title, mode)


# ---------- asosiy ish ----------
def handle(msg, state, entries):
    chat = msg["chat"]["id"]
    text = msg.get("text", "").strip()
    if FIXED_CHAT and str(chat) != FIXED_CHAT:
        return
    if state["chat_id"] is None:
        if text.startswith("/start"):
            state["chat_id"] = chat
        else:
            return
    elif chat != state["chat_id"]:
        return

    prompt = state.get("prompt") or {}
    today = now().strftime("%Y-%m-%d")
    word = re.sub(r"[^a-z]", "", re.sub(r"[ʻ’'`]", "", text.lower())) if not text.startswith("/") else ""
    if text.startswith("/start") or word in ("yordam", "menu"):
        send(chat, "Salom! Har kuni 08:00 da ishlaringizni, 21:00 da kun hisobotini so'rayman. "
                   "Hamma narsa pastdagi tugmalarda: Bugun, Hafta, Oy, Yil hisobotlari, "
                   "Kechki hisobot va Bugungi reja (hammasi tugmalar bilan). "
                   "Javob 1-2 daqiqa kechikishi mumkin.", markup=MENU)
        return
    if text.startswith("/shablon") or word == "kechkihisobot":
        send_form(chat, today, entries)
        state["prompt"] = {"kind": "evening", "date": today}
        return
    if word == "odatlar":
        send_habits(chat, today, entries)
        return
    if word in ("bugungireja", "ertalabkiishlar"):
        send_plan(chat, today, entries)
        state["prompt"] = {"kind": "morning", "date": today}
        return
    cmd = text.split()[0].split("@")[0].lstrip("/").lower() if text.startswith("/") else ""
    cmd = {"bugun": "kun", "hafta": "hafta", "oy": "oy", "yil": "yil"}.get(word, cmd)
    if cmd in ("kun", "hafta", "oy", "yil"):
        send_dashboard(chat, entries, cmd, " ".join(text.split()[1:]))
        return

    pairs, bad = parse_pairs(text)
    if pairs:
        day = prompt.get("date", today) if prompt.get("kind") == "evening" else today
        e = entries.setdefault(day, {})
        for k in ("yutuq", "qiyin"):
            if k in pairs:
                e[k + "_x"] = pairs.pop(k)
        e.update(pairs)
        recompute_text(e)
        note = f" Raqam kutilgan: {', '.join(bad)}." if bad else ""
        send(chat, summary(day, entries[day]) + note)
        send(chat, report.day_report(entries, day), html=True)
    elif prompt.get("kind") == "morning":
        day = prompt.get("date", today)
        tasks = parse_tasks(text)
        if tasks:
            cur = entries.setdefault(day, {}).setdefault("tasks", [])
            cur.extend(t for t in tasks if t not in cur)
            del cur[5:]
            send_plan(chat, day, entries)
    else:
        send(chat, "Pastdagi tugmalardan foydalaning.", markup=MENU)


def handle_cb(cb, state, entries, touched):
    msg = cb.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    try:
        tg("answerCallbackQuery", callback_query_id=cb["id"])
    except Exception:
        pass  # eskirgan so'rov: jim o'tamiz
    if chat is None or chat != state["chat_id"]:
        return
    parts = cb.get("data", "").split(":")
    if parts[0] == "n" or len(parts) < 3 and parts[0] not in ("s", "p", "hs"):
        return
    day = parts[1]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return
    e = entries.setdefault(day, {})
    if parts[0] == "v" and len(parts) == 4:
        field = parts[2]
        if field not in NUM_KEYS:
            return
        val = parse_num(parts[3])
        if val is None:
            return
        if e.get(field) == val:
            del e[field]       # qayta bosilsa belgi olinadi
        else:
            e[field] = val
    elif parts[0] == "t":
        done = set(e.get("bajarildi", []))
        i = int(parts[2])
        done.symmetric_difference_update({i})
        e["bajarildi"] = sorted(done)
    elif parts[0] == "y" and len(parts) == 3 and parts[2][:1] in "yq" and parts[2][1:].isdigit():
        key = "yutuq" if parts[2][0] == "y" else "qiyin"
        i = int(parts[2][1:])
        sel = set(e.get(key + "_t", []))
        sel.symmetric_difference_update({i})
        e[key + "_t"] = sorted(sel)
        recompute_text(e)
    elif parts[0] == "h" and len(parts) == 3 and parts[2].isdigit():
        i = int(parts[2])
        if not 1 <= i <= len(report.habits()):
            return
        sel = set(e.get("odat", []))
        sel.symmetric_difference_update({i})
        e["odat"] = sorted(sel)
        touched[(chat, msg.get("message_id"))] = (day, "habits")
        return
    elif parts[0] == "hq" and len(parts) == 3:
        e["odat"] = list(range(1, len(report.habits()) + 1)) if parts[2] == "all" else []
        touched[(chat, msg.get("message_id"))] = (day, "habits")
        return
    elif parts[0] == "hs":
        e.setdefault("odat", e.get("odat", []))
        touched[(chat, msg.get("message_id"))] = (day, "habits_ok")
        return
    elif parts[0] == "q" and len(parts) == 3:
        n = len(e.get("tasks", []))
        if parts[2] == "all":
            e["bajarildi"] = list(range(1, n + 1))
        elif parts[2] == "none":
            e["bajarildi"] = []
        elif parts[2] == "def":
            d = load(ROOT / "docs" / "config.json", {}).get("defaults", DEFAULTS)
            for k, v in d.items():
                e.setdefault(k, v)
        elif parts[2] == "copy":
            y = entries.get(prev_day(day), {}).get("tasks", [])
            cur = e.setdefault("tasks", [])
            cur.extend(t for t in y if t not in cur)
            del cur[5:]
            touched[(chat, msg.get("message_id"))] = (day, "plan")
            return
        else:
            return
    elif parts[0] == "g" and len(parts) == 3:
        if parts[2] == "plan":
            send_plan(chat, day, entries)
            state["prompt"] = {"kind": "morning", "date": day}
        elif parts[2] == "form":
            send_form(chat, day, entries)
            state["prompt"] = {"kind": "evening", "date": day}
        return
    elif parts[0] == "m" and len(parts) == 3:
        tasks = e.setdefault("tasks", [])
        t = next((x for x in plan_lib(day, entries) if hid(x) == parts[2]), None)
        if t is None:
            return
        if t in tasks:
            idx = tasks.index(t) + 1
            tasks.remove(t)
            # bajarildi raqamlari siljiydi
            e["bajarildi"] = sorted({d if d < idx else d - 1 for d in e.get("bajarildi", []) if d != idx})
        elif len(tasks) < 5:
            tasks.append(t)
        touched[(chat, msg.get("message_id"))] = (day, "plan")
        return
    elif parts[0] == "p":
        touched[(chat, msg.get("message_id"))] = (day, "plan_ok")
        return
    elif parts[0] == "s":
        touched[(chat, msg.get("message_id"))] = (day, True)
        return
    else:
        return
    touched.setdefault((chat, msg.get("message_id")), (day, False))


def finish_cb(touched, entries):
    for (chat, mid), (day, save) in touched.items():
        plan = save in ("plan", "plan_ok")
        hab = save in ("habits", "habits_ok")
        if mid is not None:
            try:
                tf, mf = (plan_text, plan_markup) if plan else (habit_text, habit_markup) if hab else (form_text, form_markup)
                tg("editMessageText", chat_id=chat, message_id=mid, text=tf(day, entries),
                   parse_mode="HTML", reply_markup=mf(day, entries))
            except Exception as e:  # o'zgarmagan xabar ham xato beradi
                print("Forma yangilanmadi:", type(e).__name__)
        if save == "habits_ok":
            send(chat, report.day_report(entries, day), html=True, markup=MENU)
        elif save == "plan_ok":
            tasks = entries.get(day, {}).get("tasks", [])
            send(chat, "Reja saqlandi. Bugungi ishlar:\n" + ("\n".join(f"{i}. {t}" for i, t in enumerate(tasks, 1))
                 or "(hech narsa tanlanmadi)") + "\n\nKechqurun 21:00 da natijani belgilaysiz.", markup=MENU)
        elif save is True:
            send(chat, summary(day, entries.get(day, {})))
            send(chat, report.day_report(entries, day), html=True, markup=MENU)


def poll(state, entries):
    for attempt in range(3):
        try:
            ups = tg("getUpdates", offset=state["offset"], timeout=0,
                     allowed_updates=["message", "callback_query"])
            break
        except urllib.error.HTTPError:
            raise  # token yoki sozlama xatosi: xabar kelaversin
        except OSError as e:  # tarmoq uzilishi: qayta urinamiz
            if attempt == 2:
                print("Telegram'ga ulanib bo'lmadi:", type(e).__name__)
                return
            time.sleep(3)
    touched = {}
    for u in ups:
        state["offset"] = u["update_id"] + 1
        if "callback_query" in u:
            try:
                handle_cb(u["callback_query"], state, entries, touched)
            except Exception as e:
                print("Tugmani qayta ishlashda xato:", type(e).__name__)
            continue
        if "message" in u and "text" in u["message"]:
            try:
                handle(u["message"], state, entries)
            except Exception as e:  # bitta xabar butun jarayonni to'xtatmasin
                print("Xabarni qayta ishlashda xato:", type(e).__name__)
    finish_cb(touched, entries)


def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN yo'q")
    if len(PASSWORD) < 8:
        raise SystemExit("DASH_PASSWORD yo'q yoki 8 belgidan qisqa. README.md ga qarang.")
    mode = sys.argv[1] if len(sys.argv) > 1 else "poll"
    state = load(STATE, {"offset": 0, "chat_id": None, "prompt": None})
    if FIXED_CHAT and state["chat_id"] is None:
        state["chat_id"] = int(FIXED_CHAT)
    entries, salt = load_entries()
    before = json.dumps(entries, sort_keys=True)
    poll(state, entries)  # avval kutib turgan javoblarni qabul qilamiz
    chat = state["chat_id"]
    day = now().strftime("%Y-%m-%d")
    if chat and mode == "morning":
        today_d = now().date()
        for kind, due in (("hafta", today_d.weekday() == 0), ("oy", today_d.day == 1)):
            if due:
                st, en, title, span = report.prev_period(kind, today_d)
                send_period(chat, entries, report.keys_between(entries, str(st), str(en)),
                            span, title, "days")
        send(chat, "Xayrli tong!", markup=MENU)
        send_plan(chat, day, entries)
        state["prompt"] = {"kind": "morning", "date": day}
    elif chat and mode == "evening":
        send_form(chat, day, entries)
        send_habits(chat, day, entries)
        state["prompt"] = {"kind": "evening", "date": day}
    if chat and state.get("kb") != 3:   # doimiy tugmalarni bir marta yoqamiz
        send(chat, "Endi hamma narsa tugmalarda. Pastdagi menyudan tanlang.", markup=MENU)
        state["kb"] = 3
    if json.dumps(entries, sort_keys=True) != before:  # o'zgarmasa, qayta shifrlamaymiz
        save_entries(entries, salt)
    dump(STATE, state)


if __name__ == "__main__":
    main()
