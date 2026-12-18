"""One-time (resumable) download of past Wordle answers, one request per date, politely throttled.
Only dates up to YESTERDAY (Arizona time) are requested, never today or future dates.
Writes data/history.json: [{"n": puzzle number, "date": "YYYY-MM-DD", "answer": "word"}]"""
import json, time, datetime as dt, urllib.request, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/history.json"
AZ = dt.timezone(dt.timedelta(hours=-7))          # Arizona: UTC-7, no daylight saving
LAUNCH = dt.date(2021, 6, 19)
today = dt.datetime.now(AZ).date()
last = today - dt.timedelta(days=1)
hist = {h["date"]: h for h in json.loads(OUT.read_text())} if OUT.exists() else {}
d = LAUNCH; todo = []
while d <= last:
    if d.isoformat() not in hist: todo.append(d)
    d += dt.timedelta(days=1)
print(len(hist), "cached;", len(todo), "to fetch", flush=True)
for k, d in enumerate(todo):
    url = f"https://www.nytimes.com/svc/wordle/v2/{d.isoformat()}.json"
    for attempt in range(4):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal hobby project)"}), timeout=20))
            hist[d.isoformat()] = {"n": r["days_since_launch"] + 1, "date": d.isoformat(), "answer": r["solution"].lower()}
            break
        except Exception as e:
            time.sleep(2 * (attempt + 1))
    else:
        print("FAILED", d, flush=True)
    if k % 100 == 99:
        OUT.write_text(json.dumps(sorted(hist.values(), key=lambda h: h["date"]))); print(k + 1, "done", flush=True)
    time.sleep(0.25)
OUT.write_text(json.dumps(sorted(hist.values(), key=lambda h: h["date"])))
print("saved", len(hist), flush=True)
