"""Работает ~до конца часа: отвечает на команды и делает ежечасную рассылку."""
import json, os, time, subprocess
from datetime import datetime, timedelta
import bot

STATE = "state/state.json"
os.makedirs("state", exist_ok=True)
try:
    state = json.load(open(STATE))
except Exception:
    state = {"subs": [], "last_hour": "", "offset": 0}
subs = set(state["subs"]) | {int(x) for x in os.environ.get("CHAT_IDS", "").split(",") if x.strip()}

def save():
    state["subs"] = sorted(subs)
    json.dump(state, open(STATE, "w"))

now = datetime.now(bot.TZ)
deadline = now.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=59)
if (deadline - now).total_seconds() < 20 * 60:
    deadline += timedelta(hours=1)

msg_cache = {"t": 0, "m": None}
def message():
    if time.time() - msg_cache["t"] > 300:
        msg_cache["m"], msg_cache["t"] = bot.build_message(), time.time()
    return msg_cache["m"]

HELLO = "Готово. Буду присылать курс USD, EUR, CNY к тенге каждый час.\n/kurs — курс сейчас, /stop — отключить."
while datetime.now(bot.TZ) < deadline:
    hour = datetime.now(bot.TZ).strftime("%Y-%m-%d %H")
    if hour != state["last_hour"]:
        try:
            m = message()
            for cid in list(subs):
                bot.send(cid, m)
            state["last_hour"] = hour
            save()
        except Exception as e:
            print("broadcast error", e, flush=True)
    left = int((deadline - datetime.now(bot.TZ)).total_seconds())
    try:
        res = bot.tg("getUpdates", offset=state["offset"], timeout=max(1, min(50, left)))
    except Exception as e:
        print("poll error", e, flush=True); time.sleep(5); continue
    for upd in res.get("result", []):
        state["offset"] = upd["update_id"] + 1
        m = upd.get("message") or {}
        text = (m.get("text") or "").strip().lower()
        cid = (m.get("chat") or {}).get("id")
        if not cid:
            continue
        if text.startswith("/stop"):
            subs.discard(cid); bot.send(cid, "Рассылка отключена. Чтобы включить снова — /start"); continue
        if text.startswith("/start"):
            subs.add(cid); bot.send(cid, HELLO)
        try:
            bot.send(cid, message())
        except Exception as e:
            bot.send(cid, "Не удалось получить курс, попробуйте позже.")
    save()

try:
    bot.tg("getUpdates", offset=state["offset"], timeout=0)
except Exception:
    pass
save()
print("subscribers:", len(subs))

# не даём GitHub отключить расписание из-за 60 дней без активности
last = int(subprocess.run(["git", "log", "-1", "--format=%ct"], capture_output=True, text=True).stdout or 0)
if time.time() - last > 30 * 86400:
    subprocess.run("git -c user.name=kurs-bot -c user.email=kurs-bot@users.noreply.github.com "
                   "commit --allow-empty -m keepalive && git push", shell=True)
