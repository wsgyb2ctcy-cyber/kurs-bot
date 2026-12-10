#!/usr/bin/env python3
"""Telegram-бот: курсы USD, CNY, EUR к тенге (Нацбанк РК), рассылка каждый час."""
import json, os, time, threading, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

TOKEN = os.environ["BOT_TOKEN"]
API = f"https://api.telegram.org/bot{TOKEN}/"
FEED = "https://nationalbank.kz/rss/rates_all.xml"
TZ = timezone(timedelta(hours=5))  # Алматы
SUBS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subscribers.json")
CURRENCIES = [("USD", "🇺🇸 Доллар"), ("EUR", "🇪🇺 Евро"), ("CNY", "🇨🇳 Юань")]
lock = threading.Lock()


def tg(method, **params):
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(API + method, data=data, timeout=70) as r:
        return json.load(r)


def load_subs():
    try:
        with open(SUBS_FILE) as f:
            return set(json.load(f))
    except Exception:
        return set()


def save_subs(subs):
    with open(SUBS_FILE, "w") as f:
        json.dump(sorted(subs), f)


def fmt(x, sign=False):
    s = f"{x:+,.2f}" if sign else f"{x:,.2f}"
    return s.replace(",", " ").replace(".", ",")


def build_message():
    req = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    items = {i.findtext("title"): i for i in root.iter("item")}
    now = datetime.now(TZ).strftime("%d.%m.%Y %H:%M")
    lines = [f"💱 Курс тенге (Нацбанк РК)\n🕐 {now}\n"]
    date = "—"
    for code, name in CURRENCIES:
        it = items.get(code)
        if it is None:
            lines.append(f"{name}: —")
            continue
        try:
            quant = float(it.findtext("quant") or 1)
            rate = float(it.findtext("description")) / quant
            change = float(it.findtext("change") or 0) / quant
            prev = rate - change
            pct = change / prev * 100 if prev else 0
            arrow = "🔺" if change > 0 else ("🔻" if change < 0 else "⏺")
            date = it.findtext("pubDate") or date
            lines.append(f"{name}: {fmt(rate)} ₸  {arrow} {fmt(change, True)} ₸ ({fmt(pct, True)}%)")
        except Exception:
            lines.append(f"{name}: —")
    lines.append(f"\n📅 Официальный курс на {date}. Изменение — к предыдущему курсу.")
    return "\n".join(lines)


def send(chat_id, text):
    try:
        tg("sendMessage", chat_id=chat_id, text=text)
    except Exception as e:
        print("send error", chat_id, e, flush=True)


def broadcaster():
    while True:
        now = datetime.now(TZ)
        nxt = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        time.sleep((nxt - now).total_seconds())
        try:
            msg = build_message()
        except Exception as e:
            print("feed error", e, flush=True)
            continue
        with lock:
            subs = load_subs()
        for cid in subs:
            send(cid, msg)


def poller():
    offset = 0
    while True:
        try:
            res = tg("getUpdates", offset=offset, timeout=50)
        except Exception as e:
            print("poll error", e, flush=True)
            time.sleep(5)
            continue
        for upd in res.get("result", []):
            offset = upd["update_id"] + 1
            m = upd.get("message") or {}
            text = (m.get("text") or "").strip().lower()
            cid = (m.get("chat") or {}).get("id")
            if not cid:
                continue
            if text.startswith("/stop"):
                with lock:
                    subs = load_subs(); subs.discard(cid); save_subs(subs)
                send(cid, "Рассылка отключена. Чтобы включить снова — /start")
                continue
            if text.startswith("/start"):
                with lock:
                    subs = load_subs(); subs.add(cid); save_subs(subs)
                send(cid, "Готово. Буду присылать курс USD, EUR, CNY к тенге каждый час.\n/kurs — курс сейчас, /stop — отключить.")
            try:
                send(cid, build_message())
            except Exception as e:
                send(cid, "Не удалось получить курс, попробуйте позже.")
                print("feed error", e, flush=True)


if __name__ == "__main__":
    threading.Thread(target=broadcaster, daemon=True).start()
    poller()
