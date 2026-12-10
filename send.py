import os, sys, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("BOT_TOKEN", "")
from bot import build_message
token = os.environ["BOT_TOKEN"]
msg = build_message()
for cid in os.environ["CHAT_IDS"].split(","):
    data = urllib.parse.urlencode({"chat_id": cid.strip(), "text": msg}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=30)
print(msg)
