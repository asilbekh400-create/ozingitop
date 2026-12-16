"""Telegram ichidagi dashboard: matnli hisobot va grafik rasm.

run.py dan chaqiriladi. Matplotlib faqat rasm kerak bo'lganda yuklanadi.
"""
import io
import json
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

CATS = [("ish", "Ish", "#2a6fdb"), ("oqish", "O'qish", "#7b4fd6"),
        ("sport", "Sport", "#1a9e6e"), ("oila", "Oila", "#e0832a"),
        ("telefon", "Telefon/bekor", "#d6455d"), ("boshqa", "Boshqa", "#8a8f98")]
MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul",
          "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
SHORT = ["Yan", "Fev", "Mar", "Apr", "May", "Iyn", "Iyl", "Avg", "Sen", "Okt", "Noy", "Dek"]
DEFAULT_CFG = {"completion": 0.7, "sleep": 7, "exerciseMin": 30, "exerciseDaysShare": 0.5,
               "steps": 8000, "phoneMax": 2, "saveRate": 0.2}
ICON = {"ok": "🟢", "warn": "🟡", "bad": "🔴"}


def cfg():
    p = Path(__file__).resolve().parent.parent / "docs" / "config.json"
    try:
        return {**DEFAULT_CFG, **json.loads(p.read_text(encoding="utf-8"))}
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(DEFAULT_CFG)


def f1(x):
    return f"{x:.1f}".rstrip("0").rstrip(".").replace(".", ",") if x % 1 else f"{int(x)}"


def nf(x):
    return f"{round(x):,}".replace(",", " ")


def avg(xs):
    return sum(xs) / len(xs) if xs else None


def done_count(e):
    n = len(e.get("tasks", []))
    return len([i for i in e.get("bajarildi", []) if 1 <= i <= n])


def agg(entries, keys):
    a = {"n": len(keys), "tt": 0, "td": 0, "sl": [], "ex": [], "st": [], "spent": 0,
         "saved": 0, "h": {c[0]: 0 for c in CATS}, "ph": [], "wk": []}
    for k in keys:
        e = entries[k]
        a["tt"] += len(e.get("tasks", []))
        a["td"] += done_count(e)
        for key, lst in (("uyqu", "sl"), ("mashq", "ex"), ("qadam", "st")):
            if e.get(key) is not None:
                a[lst].append(float(e[key]))
        a["spent"] += e.get("xarajat", 0) or 0
        a["saved"] += e.get("jamgarma", 0) or 0
        for c in CATS:
            a["h"][c[0]] += e.get(c[0], 0) or 0
        if e.get("telefon") is not None:
            a["ph"].append(float(e["telefon"]))
        if e.get("ish") is not None:
            a["wk"].append(float(e["ish"]))
    a["tracked"] = sum(a["h"].values())
    return a


def insights(a, span):
    T = cfg()
    out = []

    def add(level, title, text):
        out.append((level, title, text))

    if not a["n"]:
        return [("warn", "Ma'lumot yo'q", "Bu davrda hisobot kiritilmagan.")]
    if span > 1 and (span - a["n"]) / span > 0.3:
        add("warn", f"{span - a['n']} kun hisobotsiz",
            "Kuzatuv bo'lmasa, tahlil ham ishlamaydi. Kechki hisobot 2 daqiqa oladi.")
    if a["tt"]:
        r = a["td"] / a["tt"]
        lvl = "ok" if r >= T["completion"] else "warn" if r >= T["completion"] - 0.2 else "bad"
        add(lvl, f"Ishlarning {round(r * 100)}% bajarilgan (maqsad {round(T['completion'] * 100)}%)",
            "Reja real. Shu sur'atni saqlang." if lvl == "ok" else
            "Kuniga 1-2 ta eng muhim ishni qo'ying va birinchisini soat 11 gacha bajaring.")
    sl = avg(a["sl"])
    if sl is not None:
        lvl = "ok" if sl >= T["sleep"] else "warn" if sl >= T["sleep"] - 1 else "bad"
        add(lvl, f"Uyqu o'rtacha {f1(sl)} soat (maqsad {T['sleep']}+)",
            "Yetarli uyqu energiyani ushlab turadi." if lvl == "ok" else
            "Uxlash vaqtini har kuni bir xil qiling, yotishdan 30 daqiqa oldin ekranni o'chiring.")
    if a["ex"]:
        if span == 1:
            m = a["ex"][0]
            add("ok" if m >= T["exerciseMin"] else "bad", f"Mashq: {f1(m)} daqiqa",
                "Maqsad bajarildi." if m >= T["exerciseMin"] else
                f"Kamida {T['exerciseMin']} daqiqa harakat qiling, yurish ham hisoblanadi.")
        else:
            s = len([x for x in a["ex"] if x >= T["exerciseMin"]]) / len(a["ex"])
            lvl = "ok" if s >= T["exerciseDaysShare"] else "warn" if s >= T["exerciseDaysShare"] - 0.2 else "bad"
            add(lvl, f"{round(s * 100)}% kunda {T['exerciseMin']}+ daqiqa mashq",
                "Mashq odati barqaror." if lvl == "ok" else
                "Mashqni belgilangan soatga qo'ying va haftasiga 3 kun bilan boshlang.")
    st = avg(a["st"])
    if st is not None:
        lvl = "ok" if st >= T["steps"] else "warn" if st >= T["steps"] * 0.7 else "bad"
        add(lvl, f"Qadam o'rtacha {nf(st)} (maqsad {nf(T['steps'])})",
            "A'lo." if lvl == "ok" else
            "Tushlikdan keyin 15 daqiqa yuring, qo'ng'iroqlarni yurib gaplashing.")
    ph, wk = avg(a["ph"]), avg(a["wk"])
    if ph is not None:
        bad = ph > T["phoneMax"] or (wk is not None and ph > wk)
        lvl = ("bad" if ph > T["phoneMax"] * 1.5 else "warn") if bad else "ok"
        add(lvl, f"Telefon/bekor vaqt: kuniga {f1(ph)} soat (chegara {T['phoneMax']})",
            "Ilovalarga kunlik limit qo'ying, ish vaqtida telefonni boshqa xonada qoldiring."
            if bad else "Nazorat ostida.")
    if a["spent"] + a["saved"] > 0:
        r = a["saved"] / (a["spent"] + a["saved"])
        lvl = "ok" if r >= T["saveRate"] else "warn" if r >= T["saveRate"] / 2 else "bad"
        add(lvl, f"Jamg'arma ulushi {round(r * 100)}% (maqsad {round(T['saveRate'] * 100)}%)",
            "Moliya rejasi yo'lida." if lvl == "ok" else
            "Maosh tushgan kuni jamg'armaga avtomatik o'tkazma qo'ying, qolganiga yashang.")
    if a["tracked"] > 0:
        top = max(CATS, key=lambda c: a["h"][c[0]])
        sh = a["h"][top[0]] / a["tracked"]
        lost = (a["h"]["telefon"] + a["h"]["boshqa"]) / a["tracked"]
        add("warn" if lost > 0.3 else "ok", f"Eng ko'p vaqt: {top[1]} ({round(sh * 100)}%)",
            f"Telefon va \"boshqa\" jami {round(lost * 100)}%. Bir qismini o'qish yoki sportga o'tkazing."
            if lost > 0.3 else "Vaqt asosan maqsadli ishlarga ketyapti.")
    order = {"bad": 0, "warn": 1, "ok": 2}
    return sorted(out, key=lambda x: order[x[0]])


def insight_text(items):
    return "\n\n".join(f"{ICON[l]} {t}\n{d}" for l, t, d in items)


def time_bars(h):
    tot = sum(h.values())
    if not tot:
        return "Vaqt kiritilmagan."
    rows = []
    for key, name, _ in sorted(CATS, key=lambda c: -h[c[0]]):
        if h[key] <= 0:
            continue
        n = max(1, round(h[key] / tot * 12))
        rows.append(f"{name:<14}{'█' * n} {f1(h[key])} s ({round(h[key] / tot * 100)}%)")
    return "\n".join(rows)


# ---------- matnli hisobotlar (HTML) ----------
WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
LINE = "━━━━━━━━━━━━━━"


def habits():
    try:
        return json.loads((Path(__file__).resolve().parent.parent / "docs" / "config.json")
                          .read_text(encoding="utf-8")).get("habits", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def habit_lines(entries, keys, span):
    H = habits()
    if not H or not any(entries[k].get("odat") for k in keys):
        return []
    L = ["🌱 <b>Odatlar</b>"]
    for i, h in enumerate(H, 1):
        n = sum(1 for k in keys if i in entries[k].get("odat", []))
        goal = min(h["g"], span) if span <= 31 else h["g"] * round(span / 30.4)
        L.append(f"{bar(min(1, n / goal) if goal else 0, 8)} {n}/{goal}  {esc(h['n'])}")
    L.append("")
    return L


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bar(p, n=10):
    k = max(0, min(n, round(p * n)))
    return "▰" * k + "▱" * (n - k)


def streak(entries, day):
    """Necha kun ketma-ket hisobot to'ldirilgan (day dan orqaga)."""
    d = date.fromisoformat(day)
    n = 0
    while True:
        e = entries.get(str(d))
        if not e or not any(k in e for k in ("bajarildi", "uyqu", "mashq", "qadam", "ish")):
            break
        n += 1
        d -= timedelta(days=1)
    return n


def day_title(day):
    d = date.fromisoformat(day)
    return f"{d.day}-{MONTHS[d.month - 1].lower()}, {WEEKDAYS[d.weekday()].lower()}"


def day_report(entries, day):
    e = entries.get(day)
    if not e:
        return f"{day} uchun ma'lumot yo'q."
    tasks = e.get("tasks", [])
    done = set(e.get("bajarildi", []))
    L = [f"📅 <b>{day_title(day)}</b>", LINE]
    if tasks:
        dc = done_count(e)
        L.append(f"🎯 <b>Ishlar</b>  {bar(dc / len(tasks))}  {dc}/{len(tasks)}")
        L += [f"{'✅' if i in done else '▫️'} {esc(t)}" for i, t in enumerate(tasks, 1)]
        L.append("")
    body = []
    if e.get("uyqu") is not None:
        body.append(f"😴 {f1(e['uyqu'])} s")
    if e.get("mashq") is not None:
        body.append(f"🏃 {f1(e['mashq'])} daq")
    if e.get("qadam") is not None:
        body.append(f"👟 {nf(e['qadam'])}")
    if body:
        L.append("  ·  ".join(body))
    money = []
    if e.get("xarajat") is not None:
        money.append(f"💸 {nf(e['xarajat'])}")
    if e.get("jamgarma") is not None:
        money.append(f"🏦 {nf(e['jamgarma'])}")
    if money:
        L.append("  ·  ".join(money))
    if body or money:
        L.append("")
    if e.get("odat") is not None and habits():
        nh = len(habits())
        L += [f"🌱 <b>Odatlar</b>  {bar(len(e['odat']) / nh)}  {len(e['odat'])}/{nh}", ""]
    if sum(e.get(c[0], 0) or 0 for c in CATS):
        L += ["⏱ <b>Vaqt qayerga ketdi</b>",
              "<pre>" + esc(time_bars({c[0]: e.get(c[0], 0) or 0 for c in CATS})) + "</pre>"]
    if e.get("yutuq"):
        L.append(f"🏆 {esc(e['yutuq'])}")
    if e.get("qiyin"):
        L.append(f"🚧 {esc(e['qiyin'])}")
    st = streak(entries, day)
    if st >= 2:
        L += ["", f"🔥 <b>{st} kun ketma-ket</b> hisobot to'ldiryapsiz"]
    L += ["", "💡 <b>Maslahat</b>", esc(insight_text(insights(agg(entries, [day]), 1)))]
    return "\n".join(L).strip()


def period_report(entries, keys, span, title):
    a = agg(entries, keys)
    L = [f"📊 <b>{esc(title)}</b>", LINE]
    L.append(f"🗓 Hisobot kunlari  {bar(a['n'] / span if span else 0)}  {a['n']}/{span}")
    if a["tt"]:
        r = a["td"] / a["tt"]
        L.append(f"🎯 Ishlar bajarilishi  {bar(r)}  {round(r * 100)}%")
    extra = []
    if a["sl"]:
        extra.append(f"😴 {f1(avg(a['sl']))} s")
    if a["st"]:
        extra.append(f"👟 {nf(avg(a['st']))}")
    if extra:
        L.append("  ·  ".join(extra))
    L.append(f"💸 {nf(a['spent'])}  ·  🏦 {nf(a['saved'])}")
    L += [""] + habit_lines(entries, keys, span)
    L += ["⏱ <b>Vaqt qayerga ketdi</b>", "<pre>" + esc(time_bars(a["h"])) + "</pre>"]
    undone = [f"{k[5:]} {t}" for k in reversed(keys)
              for i, t in enumerate(entries[k].get("tasks", []), 1)
              if i not in entries[k].get("bajarildi", [])][:6]
    if undone:
        L += ["⏳ <b>Bajarilmagan ishlar</b>"] + [f"▫️ {esc(u)}" for u in undone] + [""]
    hard = [f"{k[5:]}: {entries[k]['qiyin']}" for k in reversed(keys) if entries[k].get("qiyin")][:4]
    if hard:
        L += ["🚧 <b>Xalaqit bergan narsalar</b>"] + [f"▫️ {esc(h)}" for h in hard] + [""]
    L += ["💡 <b>Qayerda orqada qoldim va nima qilish kerak</b>", "", esc(insight_text(insights(a, span)))]
    return "\n".join(L).strip()


# ---------- davrlar ----------
def keys_between(entries, start, end):
    return sorted(k for k in entries if start <= k <= end)


def period(entries, kind, today):
    """kind: hafta | oy | yil. Qaytaradi: (keys, span, sarlavha, grafik_rejimi)"""
    if kind == "hafta":
        s = today - timedelta(days=6)
        return keys_between(entries, str(s), str(today)), 7, f"Oxirgi 7 kun ({s:%m-%d} .. {today:%m-%d})", "days"
    if kind == "oy":
        s = today.replace(day=1)
        return (keys_between(entries, str(s), str(today)), today.day,
                f"{MONTHS[today.month - 1]} {today.year}", "days")
    s = today.replace(month=1, day=1)
    span = (today - s).days + 1
    return keys_between(entries, str(s), str(today)), span, f"{today.year}-yil", "months"


def prev_period(kind, today):
    """O'tgan hafta/oy uchun (start, end, sarlavha, span)."""
    if kind == "hafta":
        end = today - timedelta(days=1)
        return end - timedelta(days=6), end, "O'tgan hafta", 7
    last = today.replace(day=1) - timedelta(days=1)
    return last.replace(day=1), last, f"{MONTHS[last.month - 1]} {last.year}", last.day


# ---------- grafik ----------
def chart_png(entries, keys, title, mode):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, mute, line = "#1c2230", "#667085", "#e4e7ec"
    if mode == "months":
        groups = {}
        for k in keys:
            groups.setdefault(k[:7], []).append(k)
        order = sorted(groups)
        labels = [SHORT[int(m[5:]) - 1] for m in order]
        aggs = [agg(entries, groups[m]) for m in order]
    else:
        labels = [k[8:] for k in keys]
        aggs = [agg(entries, [k]) for k in keys]

    def comp(a):
        return a["td"] / a["tt"] * 100 if a["tt"] else None

    fig = plt.figure(figsize=(9, 8.2), dpi=110, facecolor="white")
    gs = fig.add_gridspec(3, 2, height_ratios=[1.1, 1, 0.9], hspace=0.55, wspace=0.28)
    x = list(range(len(labels)))
    step = max(1, len(labels) // 12)

    def style(ax, t):
        ax.set_title(t, loc="left", fontsize=11, color=ink, fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(line)
        ax.tick_params(colors=mute, labelsize=8)
        ax.grid(axis="y", color=line, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_xticks(x[::step])
        ax.set_xticklabels(labels[::step])

    ax = fig.add_subplot(gs[0, :])
    bottom = [0] * len(x)
    for key, name, col in CATS:
        vals = [a["h"][key] for a in aggs]
        ax.bar(x, vals, bottom=bottom, color=col, label=name, width=0.8)
        bottom = [b + v for b, v in zip(bottom, vals)]
    style(ax, "Vaqt qayerga ketdi (soat)")
    ax.legend(ncol=6, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12))

    ax = fig.add_subplot(gs[1, 0])
    c = [comp(a) for a in aggs]
    pts = [(i, v) for i, v in zip(x, c) if v is not None]
    if pts:
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#2a6fdb", marker="o", ms=3, lw=2)
        ax.axhline(cfg()["completion"] * 100, color="#1a9e6e", ls="--", lw=1)
    ax.set_ylim(0, 105)
    style(ax, "Ishlar bajarilishi, %")

    ax = fig.add_subplot(gs[1, 1])
    sl = [(i, avg(a["sl"])) for i, a in zip(x, aggs) if a["sl"]]
    if sl:
        ax.plot([p[0] for p in sl], [p[1] for p in sl], color="#7b4fd6", marker="o", ms=3, lw=2)
        ax.axhline(cfg()["sleep"], color="#1a9e6e", ls="--", lw=1)
    ax.set_ylim(4, 10)
    style(ax, "Uyqu, soat")

    ax = fig.add_subplot(gs[2, 0])
    ax.bar([i - 0.2 for i in x], [a["spent"] for a in aggs], width=0.4, color="#d6455d", label="Xarajat")
    ax.bar([i + 0.2 for i in x], [a["saved"] for a in aggs], width=0.4, color="#1a9e6e", label="Jamg'arma")
    style(ax, "Xarajat va jamg'arma, so'm")
    ax.ticklabel_format(axis="y", style="plain")
    ax.legend(fontsize=8, frameon=False)

    ax = fig.add_subplot(gs[2, 1])
    st = [(i, avg(a["st"])) for i, a in zip(x, aggs) if a["st"]]
    if st:
        ax.bar([p[0] for p in st], [p[1] for p in st], color="#e0832a", width=0.8)
        ax.axhline(cfg()["steps"], color="#1a9e6e", ls="--", lw=1)
    style(ax, "Qadam")
    fig.suptitle(title, x=0.01, ha="left", fontsize=14, color=ink, fontweight="bold")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()
