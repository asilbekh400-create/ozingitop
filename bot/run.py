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


def send(chat_id, text, html=False):
    p = {"chat_id": chat_id, "text": text}
    if html:
        p["parse_mode"] = "HTML"
    tg("sendMessage", **p)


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
    send(chat, report.period_report(entries, keys, span, title))


def send_dashboard(chat, entries, kind, arg=""):
    today = now().date()
    if kind == "kun":
        day = arg if re.fullmatch(r"\d{4}-\d{2}-\d{2}", arg) else str(today)
        if day not in entries and not arg and entries:
            day = max(entries)
        send(chat, report.day_report(entries, day))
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
    if text.startswith("/start"):
        send(chat, "Salom! Har kuni 08:00 da ishlaringizni, 21:00 da kun hisobotini so'rayman. "
                   "Dashboard shu yerning o'zida: /kun, /hafta, /oy, /yil. "
                   "Javob bir necha daqiqa kechikishi mumkin.\n"
                   "/shablon - kechki shablonni qayta olish")
        return
    if text.startswith("/shablon"):
        send(chat, evening_text(today, entries), html=True)
        return
    cmd = text.split()[0].split("@")[0].lstrip("/").lower() if text.startswith("/") else ""
    if cmd in ("kun", "hafta", "oy", "yil"):
        send_dashboard(chat, entries, cmd, " ".join(text.split()[1:]))
        return

    pairs, bad = parse_pairs(text)
    if pairs:
        day = prompt.get("date", today) if prompt.get("kind") == "evening" else today
        entries.setdefault(day, {}).update(pairs)
        note = f" Raqam kutilgan: {', '.join(bad)}." if bad else ""
        send(chat, summary(day, entries[day]) + note)
        send(chat, report.day_report(entries, day))
    elif prompt.get("kind") == "morning":
        day = prompt.get("date", today)
        tasks = parse_tasks(text)
        if tasks:
            entries.setdefault(day, {})["tasks"] = tasks
            send(chat, "Saqlandi. Bugungi ishlar:\n" +
                 "\n".join(f"{i}. {t}" for i, t in enumerate(tasks, 1)))
    else:
        send(chat, "Tushunmadim. Kechki shablon uchun /shablon yozing.")


def poll(state, entries):
    ups = tg("getUpdates", offset=state["offset"], timeout=0, allowed_updates=["message"])
    for u in ups:
        state["offset"] = u["update_id"] + 1
        if "message" in u and "text" in u["message"]:
            try:
                handle(u["message"], state, entries)
            except Exception as e:  # bitta xabar butun jarayonni to'xtatmasin
                print("Xabarni qayta ishlashda xato:", type(e).__name__)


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
        send(chat, "Xayrli tong! Bugungi 3 ta asosiy ishingizni yozing, har birini yangi qatordan.")
        state["prompt"] = {"kind": "morning", "date": day}
    elif chat and mode == "evening":
        send(chat, evening_text(day, entries), html=True)
        state["prompt"] = {"kind": "evening", "date": day}
    if json.dumps(entries, sort_keys=True) != before:  # o'zgarmasa, qayta shifrlamaymiz
        save_entries(entries, salt)
    dump(STATE, state)


if __name__ == "__main__":
    main()
