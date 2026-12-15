"""Hayot rejasi boti: GitHub Actions ichida bir martalik ishlaydi.

Rejimlar:
  python bot/run.py morning   ertalabki savolni yuboradi
  python bot/run.py evening   kechki hisobot shablonini yuboradi
  python bot/run.py poll      kelgan javoblarni o'qib, docs/entries.json ga yozadi

Faqat standart kutubxona ishlatiladi.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
ENTRIES = ROOT / "docs" / "entries.json"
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
                   "Javoblar dashboardga tushadi. Javob saqlanishi bir necha daqiqa olishi mumkin.\n"
                   "/shablon - kechki shablonni qayta olish")
        return
    if text.startswith("/shablon"):
        send(chat, evening_text(today, entries), html=True)
        return

    pairs, bad = parse_pairs(text)
    if pairs:
        day = prompt.get("date", today) if prompt.get("kind") == "evening" else today
        entries.setdefault(day, {}).update(pairs)
        note = f" Raqam kutilgan: {', '.join(bad)}." if bad else ""
        send(chat, summary(day, entries[day]) + note)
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
            handle(u["message"], state, entries)


def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN yo'q")
    mode = sys.argv[1] if len(sys.argv) > 1 else "poll"
    state = load(STATE, {"offset": 0, "chat_id": None, "prompt": None})
    if FIXED_CHAT and state["chat_id"] is None:
        state["chat_id"] = int(FIXED_CHAT)
    entries = load(ENTRIES, {})
    poll(state, entries)  # avval kutib turgan javoblarni qabul qilamiz
    chat = state["chat_id"]
    day = now().strftime("%Y-%m-%d")
    if chat and mode == "morning":
        send(chat, "Xayrli tong! Bugungi 3 ta asosiy ishingizni yozing, har birini yangi qatordan.")
        state["prompt"] = {"kind": "morning", "date": day}
    elif chat and mode == "evening":
        send(chat, evening_text(day, entries), html=True)
        state["prompt"] = {"kind": "evening", "date": day}
    dump(ENTRIES, entries)
    dump(STATE, state)


if __name__ == "__main__":
    main()
