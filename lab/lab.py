"""Wordle Prediction Lab: backtest, daily job, and site-data builder.

    python3 lab/lab.py backtest     # walk-forward replay of the whole history (not live; labelled as such)
    python3 lab/lab.py daily        # what GitHub Actions runs at ~00:10 Arizona time

Daily rule (X = today in Arizona):
    1. fetch the answer for YESTERDAY (X-1) only. Never today's or tomorrow's.
    2. score the frozen forecast for X-1, if one exists.
    3. freeze a forecast for TOMORROW (X+1) using answers through X-1. Existing forecasts are never overwritten.
    4. rebuild data/state.json for the website.
"""
import datetime as dt, gzip, hashlib, json, math, pathlib, sys, time, urllib.request
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import model as M
import calendar_words as CAL

ROOT = M.ROOT; DATA = ROOT / "data"; PRED = DATA / "predictions"
AZ = dt.timezone(dt.timedelta(hours=-7)); LAUNCH = dt.date(2021, 6, 19)
OOS_START = dt.date(2025, 1, 1); FIT_START = dt.date(2022, 6, 1); FIT_END = dt.date(2024, 12, 31)
ALL = M.MODELS + M.BASELINES


def az_today(): return dt.datetime.now(M.dt.timezone(dt.timedelta(hours=-7))).date()
def jload(p, default=None):
    p = pathlib.Path(p); return json.loads(p.read_text()) if p.exists() else default
def jsave(p, obj, indent=None):
    pathlib.Path(p).parent.mkdir(parents=True, exist_ok=True); pathlib.Path(p).write_text(json.dumps(obj, indent=indent, separators=(",", ":") if indent is None else None))
def puzzle_no(d): return (d - LAUNCH).days + 1


# ---------------------------------------------------------------- scoring helpers
def evaluate(lp_by_model, a, n, out_rate, V):
    """rank and log-probability of the actual word under each model. a = index in pool or -1."""
    rec = {}
    for m, lp in lp_by_model.items():
        if a >= 0:
            gt, eq = int((lp > lp[a]).sum()), int((lp == lp[a]).sum())
            rec[m] = (1 + gt + (eq - 1) / 2, float(math.log(1 - out_rate) + lp[a]), gt, eq)   # ties share their rank
        else:
            rec[m] = (n + 1, float(math.log(out_rate / max(V - n, 1))), n, V - n)
    return rec


def summarize(recs, models=ALL):
    """recs: list of {date, n, ranks:{m:r}, lp:{m:logp}}. Returns metrics per model."""
    out = {}
    if not recs: return out
    n_days = len(recs)
    for m in models:
        r = np.array([x["ranks"][m] for x in recs]); lp = np.array([x["lp"][m] for x in recs]); lr = np.array([x["lp"]["random"] for x in recs])
        gt = np.array([x["ties"][m][0] for x in recs]); eq = np.array([x["ties"][m][1] for x in recs])
        hit = lambda k: float(np.clip((k - gt) / eq, 0, 1).mean())     # chance the answer sits inside the first k, splitting ties fairly
        streak = best = 0
        for v in r:
            streak = streak + 1 if v == 1 else 0; best = max(best, streak)
        cur = 0
        for v in r[::-1]:
            if v == 1: cur += 1
            else: break
        out[m] = {"days": n_days, "top1": hit(1), "top3": hit(3), "top5": hit(5), "top10": hit(10),
                  "top20": hit(20), "mean_rank": float(r.mean()), "median_rank": float(np.median(r)), "mean_prob": float(np.exp(lp).mean()),
                  "skill_vs_random": float((lp - lr).mean()),       # average extra log-probability (nats/day) vs picking at random
                  "best_streak": int(best), "cur_streak": int(cur)}
    return out


# ---------------------------------------------------------------- kind-of-word forecast (orig / new / comeback)
KINDS = ["orig", "new", "used"]


def class_list(hist):
    seen, out = set(), []
    for h in hist:
        w = h["answer"]
        out.append("used" if w in seen else ("orig" if w in set_orig() else "new")); seen.add(w)
    return out


_ORIG = None
def set_orig():
    global _ORIG
    if _ORIG is None: _ORIG = set((ROOT / "inputs/original_answers.txt").read_text().split())
    return _ORIG


def mass_from(prior, cls, out_rate):
    p = np.exp(prior) * (1 - out_rate)
    return [float(p[cls == 0].sum()), float(p[cls == 1].sum() + out_rate), float(p[cls == -1].sum())]


def static_mix(cl, i):
    """plain last-365-days average mix known 2 days before position i: the simple baseline to beat"""
    w = cl[max(0, i - 2 - 365): max(0, i - 1)]
    c = np.array([sum(1 for x in w if x == k) for k in KINDS], float) + .5
    return (c / c.sum()).tolist()


def summarize_kind(recs):
    if not recs: return None
    pm = np.array([[r["kind"]["p"][KINDS.index(r["kind"]["actual"])], r["kind"]["ps"][KINDS.index(r["kind"]["actual"])]] for r in recs])
    hit = np.mean([KINDS[int(np.argmax(r["kind"]["p"]))] == r["kind"]["actual"] for r in recs])
    return {"days": len(recs), "prob_true_kind": float(pm[:, 0].mean()), "prob_true_kind_baseline": float(pm[:, 1].mean()),
            "logloss": float(-np.log(pm[:, 0]).mean()), "logloss_baseline": float(-np.log(pm[:, 1]).mean()), "top_kind_right": float(hit),
            "actual_share": {k: float(np.mean([r["kind"]["actual"] == k for r in recs])) for k in KINDS}}


# ---------------------------------------------------------------- backtest
def collect_days(W, hist, start_i, verbose=True):
    days = []; CL = class_list(hist)
    t0 = time.time()
    for i in range(start_i, len(hist)):
        past, tgt = hist[: i - 1], hist[i]          # 2-day lag, exactly like the live job
        F = M.forecast(W, past, tgt["d"])
        wi = W.idx[tgt["answer"]]; pos = np.searchsorted(F["pool"], wi)
        a = int(pos) if pos < F["n"] and F["pool"][pos] == wi else -1
        days.append(dict(i=i, d=tgt["d"], answer=tgt["answer"], a=a, n=F["n"], out=F["out_rate"], prior=F["logD"].astype(np.float32),
                         A=F["A"].astype(np.float32), B=F["B"].astype(np.float32), C=F["C"].astype(np.float32), E=F["E"].astype(np.float32), cls=F["cls"].astype(np.int8), used=F["used"], nu=F["nu"], nused=F["n_used_pool"],
                         kmass=mass_from(F["logD"], F["cls"], F["out_rate"]), kstatic=static_mix(CL, i), kact=CL[i]))
        if verbose and (i - start_i) % 200 == 0: print(f"  backtest day {i - start_i}/{len(hist) - start_i}  {time.time() - t0:.0f}s", flush=True)
    return days


def records_from(W, days, weights):
    recs = []
    for d in days:
        F = dict(n=d["n"], logD=d["prior"].astype(float), A=d["A"].astype(float), B=d["B"].astype(float), C=d["C"].astype(float), E=d["E"].astype(float), cls=d["cls"], used=d["used"], nu=d["nu"], n_used_pool=d["nused"])
        lps = M.model_logprobs(F, weights); ev = evaluate(lps, d["a"], d["n"], d["out"], W.V)
        recs.append({"date": d["d"].isoformat(), "n": puzzle_no(d["d"]), "answer": d["answer"], "pool": d["n"], "in_pool": d["a"] >= 0,
                     "ranks": {m: ev[m][0] for m in ev}, "lp": {m: ev[m][1] for m in ev}, "ties": {m: [int(ev[m][2]), int(ev[m][3])] for m in ev},
                     "kind": {"actual": d["kact"], "p": d["kmass"], "ps": d["kstatic"]}})
    return recs


def cmd_backtest():
    hist = M.prep_history(jload(DATA / "history.json"))
    W = M.World(hist)
    print("history", len(hist), "to", hist[-1]["date"], "vocab", W.V)
    days = collect_days(W, hist, 250)
    fitd = [dict(prior=d["prior"].astype(float), A=d["A"].astype(float), B=d["B"].astype(float), C=d["C"].astype(float), E=d["E"].astype(float), cls=d["cls"], a=d["a"]) for d in days if FIT_START <= d["d"] <= FIT_END]
    wbt = M.fit_weights(fitd); wbt.update(fit_from=FIT_START.isoformat(), fit_to=FIT_END.isoformat())
    print("backtest weights", wbt)
    recs = records_from(W, days, wbt)
    oos = [r for r in recs if r["date"] >= OOS_START.isoformat()]
    insample = [r for r in recs if FIT_START.isoformat() <= r["date"] <= FIT_END.isoformat()]
    # live weights: refit on the trailing 730 walk-forward days (all of it is past data)
    last = days[-1]["d"]; tw = [dict(prior=d["prior"].astype(float), A=d["A"].astype(float), B=d["B"].astype(float), C=d["C"].astype(float), E=d["E"].astype(float), cls=d["cls"], a=d["a"]) for d in days if d["d"] > last - dt.timedelta(days=730)]
    wl = M.fit_weights(tw); wl.update(fit_from=(last - dt.timedelta(days=729)).isoformat(), fit_to=last.isoformat(), refit_on=az_today().isoformat())
    jsave(DATA / "calendar.json", calendar_check(hist))
    jsave(DATA / "weights.json", {"live": wl, "backtest": wbt, "version": M.VERSION, "history": [{"date": az_today().isoformat(), "joint": wl["joint"], "single": wl["single"]}]}, indent=1)
    out = {"version": M.VERSION, "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "oos_from": OOS_START.isoformat(), "oos_to": oos[-1]["date"],
           "weights": wbt, "metrics_oos": summarize(oos), "metrics_fit_window": summarize(insample), "kind_oos": summarize_kind(oos), "days": oos,
           "pool_note": f"candidates = original 2,315 list + {M.TOPK_FREQ} most common English words + every past answer",
           "outside_pool_share_oos": float(np.mean([not r["in_pool"] for r in oos]))}
    jsave(DATA / "backtest.json", out)
    for m in ALL: print(f"{m:11s}", {k: round(v, 3) for k, v in out["metrics_oos"][m].items() if k in ('top1', 'top5', 'top10', 'top20', 'mean_rank', 'skill_vs_random')})
    print("outside-pool share (OOS):", out["outside_pool_share_oos"])


# ---------------------------------------------------------------- live
def fetch_answer(d):
    url = f"https://www.nytimes.com/svc/wordle/v2/{d.isoformat()}.json"
    for k in range(4):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal hobby project)"}), timeout=20))
            return r["solution"].lower()
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def phrase(term, delta):
    return {"A": "its letter pattern", "B": "how common the word is", "C": "how it fits the recent run of answers", "prior": "whether it has been an answer before"}[term]


def top_list(lp, W, pool, out_rate, k=20):
    o = np.argsort(-lp)[:k]
    return [[W.words[pool[j]], round(float(math.exp(lp[j]) * (1 - out_rate)), 5)] for j in o]


def percentile(x, v): return int(round(100 * (x < v).mean()))


def freeze_forecast(W, hist, target, weights, why_top=3):
    """Create and freeze the forecast for `target` (date) from `hist` (answers through target-2)."""
    f = PRED / f"{target.isoformat()}.json"
    if f.exists(): return json.loads(f.read_text())          # NEVER overwrite
    F = M.forecast(W, hist, target); w = weights["live"]
    lps = M.model_logprobs(F, w); pool = F["pool"]; oo = F["out_rate"]
    comb = lps["combined"]; p = np.exp(comb); H = float(-(p * comb).sum()); eff = math.exp(H)
    top10 = float(np.sort(p)[::-1][:10].sum() * (1 - oo))
    conf = "Very low" if top10 < 0.08 else "Low" if top10 < 0.15 else "Low–Medium" if top10 < 0.25 else "Medium" if top10 < 0.4 else "Higher"
    order = np.argsort(-comb)[:why_top]
    contrib = {"A": w["joint"]["A"] * F["A"], "B": w["joint"]["B"] * F["B"], "C": w["joint"]["C"] * F["C"], "prior": F["logD"] - F["logD"].mean()}
    if w["joint"].get("E", 0) > 0 and F["E"].any(): contrib["E"] = w["joint"]["E"] * F["E"]
    why = []
    for j in order:
        why.append({"word": W.words[pool[j]], "scores": {k: percentile(v, v[j]) for k, v in contrib.items()}})
    meta = {"date": target.isoformat(), "number": puzzle_no(target), "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "history_through": hist[-1]["date"], "model_version": M.VERSION, "weights": w, "pool_size": F["n"], "unused_in_pool": F["nu"],
            "repeat_rate": round(F["rate"], 4), "out_rate": round(oo, 4), "effective_candidates": round(eff), "top10_mass": round(top10, 4), "confidence": conf,
            "top": {m: top_list(lps[m], W, pool, oo, 20) for m in ALL}, "why": why, "occasion": F.get("occasion")}
    full = {"pool": [W.words[i] for i in pool], "prior": np.round(F["logD"], 4).tolist(), "A": np.round(F["A"], 3).tolist(), "B": np.round(F["B"], 3).tolist(),
            "C": np.round(F["C"], 3).tolist(), "E": np.nonzero(F["E"])[0].tolist(), "cls": F["cls"].tolist(), "occasion": F.get("occasion"), "used": F["used"].astype(int).tolist(), "vocab_size": W.V}
    raw = json.dumps(full, separators=(",", ":")).encode()
    (PRED / "full").mkdir(parents=True, exist_ok=True)
    with gzip.open(PRED / "full" / f"{target.isoformat()}.json.gz", "wb") as g: g.write(raw)
    meta["full_sha256"] = hashlib.sha256(raw).hexdigest()
    jsave(f, meta); return meta


def W_cls(W, pool, used):
    o = np.array([bool(W.orig[W.idx[w]]) for w in pool]); return np.where(used, -1, np.where(o, 0, 1))


def score_live(W, hist_all, d, answer, results):
    f = PRED / f"{d.isoformat()}.json"
    if not f.exists(): return None
    meta = json.loads(f.read_text()); full = json.loads(gzip.open(PRED / "full" / f"{d.isoformat()}.json.gz").read())
    pool = full["pool"]; n = len(pool)
    E = np.zeros(n); E[full.get("E", [])] = 1.0
    F = dict(n=n, logD=np.array(full["prior"]), A=np.array(full["A"]), B=np.array(full["B"]), C=np.array(full["C"]), E=E, cls=np.array(full["cls"]) if "cls" in full else None, used=np.array(full["used"], bool),
             nu=meta["unused_in_pool"], n_used_pool=n - meta["unused_in_pool"])
    lps = M.model_logprobs(F, meta["weights"]); a = pool.index(answer) if answer in pool else -1
    ev = evaluate(lps, a, n, meta["out_rate"], full["vocab_size"])
    cl = class_list(hist_all); di = next((j for j, h in enumerate(hist_all) if h["date"] == d.isoformat()), None)
    kind = {"actual": cl[di], "p": mass_from(F["logD"], np.where(F["cls"] is None, 0, F["cls"]) if F["cls"] is not None else W_cls(W, pool, F["used"]), meta["out_rate"]), "ps": static_mix(cl, di)} if di is not None else None
    return {"date": d.isoformat(), "kind": kind, "n": meta["number"], "answer": answer, "pool": n, "in_pool": a >= 0, "ranks": {m: ev[m][0] for m in ev}, "lp": {m: ev[m][1] for m in ev}, "ties": {m: [int(ev[m][2]), int(ev[m][3])] for m in ev},
            "locked_at": meta["created_at_utc"], "top5": meta["top"]["combined"][:5], "top10": meta["top"]["combined"][:10]}


def postmortem(W, rec, hist):
    """Plain-language review of one scored day, built only from facts."""
    d = dt.date.fromisoformat(rec["date"]); a = rec["answer"]; r = rec["ranks"]["combined"]
    meta = json.loads((PRED / f"{rec['date']}.json").read_text()); full = json.loads(gzip.open(PRED / "full" / f"{rec['date']}.json.gz").read())
    pool = full["pool"]; wts = meta["weights"]["joint"]
    out = {"date": rec["date"], "answer": a.upper(), "rank": r, "pool": rec["pool"], "prob": round(math.exp(rec["lp"]["combined"]), 5), "in_pool": rec["in_pool"], "points": []}
    prev = [h for h in hist if h["date"] < rec["date"]]
    earlier = [h["date"] for h in prev if h["answer"] == a]
    out["points"].append(f"{a.upper()} had {'already been an answer on ' + earlier[-1] if earlier else 'never been a Wordle answer before'}.")
    if not rec["in_pool"]:
        out["points"].append("It was outside the model's candidate list (a brand-new, less common word), so no model could have ranked it. That is counted as a miss, honestly.")
        out["points"].append(f"Best-ranked model today: {M.LABEL[min(M.MODELS, key=lambda m: rec['ranks'][m])]} (all tied at rank {rec['pool'] + 1}).")
        return out
    ai = pool.index(a); top = int(np.argmax(np.array(full["prior"]) + wts["A"] * np.array(full["A"]) + wts["B"] * np.array(full["B"]) + wts["C"] * np.array(full["C"])))
    pr, A, B, C = (np.array(full[k]) for k in ("prior", "A", "B", "C"))
    diffs = {"prior": pr[top] - pr[ai], "A": wts["A"] * (A[top] - A[ai]), "B": wts["B"] * (B[top] - B[ai]), "C": wts["C"] * (C[top] - C[ai])}
    big = sorted(((k, v) for k, v in diffs.items() if v > 0.25), key=lambda kv: -kv[1])
    if r == 1: out["points"].append("The model's first choice was right.")
    elif big: out["points"].append(f"The model preferred {pool[top].upper()} mainly because of " + " and ".join(phrase(k, v) for k, v in big[:2]) + ".")
    else: out["points"].append(f"{a.upper()} and the model's first choice {pool[top].upper()} scored about the same on every signal; it was a near coin-flip between thousands of candidates.")
    fr = percentile(W.logf[[W.idx[w] for w in pool]], W.logf[W.idx[a]])
    out["points"].append(f"{a.upper()} is more common in English than {fr}% of the candidate words; it has {int(W.vow[W.idx[a]])} vowel(s){' and a repeated letter' if W.rep[W.idx[a]] else ''}.")
    best = min(M.MODELS, key=lambda m: rec["ranks"][m])
    out["points"].append(f"Best-ranked model today: {M.LABEL[best]} (rank {rec['ranks'][best]}). Worst: {M.LABEL[max(M.MODELS, key=lambda m: rec['ranks'][m])]} (rank {max(rec['ranks'][m] for m in M.MODELS)}).")
    out["points"].append("No model settings were changed because of this result. Settings are only re-fit once a month, on past data, and only adopted after a walk-forward test.")
    return out


def calendar_check(hist):
    rows = {}; hits = n = 0
    for h in hist:
        o = CAL.occasion(h["d"])
        if not o: continue
        n += 1; th = h["answer"] in o[1]; hits += th
        rows.setdefault(o[0], []).append({"date": h["date"], "answer": h["answer"], "themed": bool(th)})
    exp = n * float(np.mean([len(ws) for _, _, ws in CAL.OCC])) / 4500
    return {"occasion_days": n, "themed_hits": int(hits), "expected_by_chance": round(exp, 2), "by_occasion": rows,
            "caveat": "The theme lists were written by hand after some past holiday answers had already been seen, so this check flatters the idea. The model's Calendar signal stays at weight 0 unless it earns more than 1 nat of extra score on past festive days."}


def build_replay(W, hist, n_days=45, extra=None):
    """What the lab WOULD have forecast for each of the last days (information cutoff 2 days earlier). Not locked in advance."""
    weights = jload(DATA / "weights.json"); w = weights["backtest"]
    rows = list(hist) + ([extra] if extra else [])
    out = []
    for i in range(len(rows) - n_days, len(rows)):
        past, tgt = rows[: i - 1], rows[i]
        F = M.forecast(W, past, tgt["d"]); lps = M.model_logprobs(F, w); pool = F["pool"]; wi = W.idx[tgt["answer"]]; pos = np.searchsorted(pool, wi)
        a = int(pos) if pos < F["n"] and pool[pos] == wi else -1
        ev = evaluate(lps, a, F["n"], F["out_rate"], W.V)
        out.append({"date": tgt["d"].isoformat(), "n": puzzle_no(tgt["d"]), "answer": tgt["answer"], "pool": F["n"], "in_pool": a >= 0, "history_through": past[-1]["date"],
                    "top": top_list(lps["combined"], W, pool, F["out_rate"], 10), "ranks": {m: ev[m][0] for m in ev},
                    "prob": round(float(math.exp(ev["combined"][1])), 5), "occasion": F.get("occasion"),
                    "ties": [int(x) for x in ev["combined"][2:]]})
    jsave(DATA / "replay.json", {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "weights": w, "days": out, "note": "Replayed with the information available 2 days before each date. These were NOT locked in advance."})
    return out


def cmd_replay():
    """Manual: python3 lab/lab.py replay [YYYY-MM-DD]  - optional extra day (must be <= today in Arizona) for a backdated demo."""
    hist_raw = jload(DATA / "history.json"); hist = M.prep_history(hist_raw); W = M.World(hist)
    extra = None
    if len(sys.argv) > 2:
        d = dt.date.fromisoformat(sys.argv[2]); assert d <= az_today() and d == hist[-1]["d"] + dt.timedelta(days=1), "extra day must be the day after the last known answer and not in the future"
        ans = fetch_answer(d); assert ans, "could not fetch"
        extra = {"n": puzzle_no(d), "date": d.isoformat(), "answer": ans, "d": d}
        W = M.World(hist + [extra])
    out = build_replay(W, hist, extra=extra); print("replay days", len(out), "last", out[-1]["date"])


def cmd_daily(today=None):
    today = today or az_today()
    hist_raw = jload(DATA / "history.json", [])
    have = {h["date"] for h in hist_raw}
    d = LAUNCH
    while d <= today - dt.timedelta(days=1):                 # up to YESTERDAY only
        if d.isoformat() not in have:
            ans = fetch_answer(d)
            if ans: hist_raw.append({"n": puzzle_no(d), "date": d.isoformat(), "answer": ans}); print("fetched", d)
            else: print("could not fetch", d)
        d += dt.timedelta(days=1)
    hist_raw.sort(key=lambda h: h["date"]); jsave(DATA / "history.json", hist_raw)
    hist = M.prep_history(hist_raw); W = M.World(hist)
    weights = jload(DATA / "weights.json")
    if weights is None: raise SystemExit("run `backtest` first")
    # monthly refit (1st of the month): uses only past walk-forward data
    # (skipped here when the last refit was already this month)
    results = jload(DATA / "results.json", [])
    done = {r["date"] for r in results}
    ans_by_date = {h["date"]: h["answer"] for h in hist_raw}
    for k in sorted(ans_by_date):
        if k not in done and (PRED / f"{k}.json").exists() and dt.date.fromisoformat(k) < today:
            rec = score_live(W, hist, dt.date.fromisoformat(k), ans_by_date[k], results)
            if rec: results.append(rec); print("scored", k, "rank", rec["ranks"]["combined"])
    results.sort(key=lambda r: r["date"]); jsave(DATA / "results.json", results)
    tomorrow = today + dt.timedelta(days=1)
    cutoff = [h for h in hist if h["d"] <= today - dt.timedelta(days=1)]
    freeze_forecast(W, cutoff, tomorrow, weights)
    build_replay(W, [h for h in hist if h["d"] <= today - dt.timedelta(days=1)])
    build_state(W, hist, today)


def next_occ(today):
    for k in range(1, 70):
        d = today + dt.timedelta(days=k); o = CAL.occasion(d)
        if o: return {"name": o[0], "date": d.isoformat(), "days": k}
    return None


def cmd_state():
    hist = M.prep_history(jload(DATA / "history.json")); build_state(M.World(hist), hist, az_today())


def build_state(W, hist, today):
    weights = jload(DATA / "weights.json"); results = jload(DATA / "results.json", []); bt = jload(DATA / "backtest.json")
    tomorrow = today + dt.timedelta(days=1)
    def get(d):
        f = PRED / f"{d.isoformat()}.json"; return json.loads(f.read_text()) if f.exists() else None
    def brief(m):
        if not m: return None
        return {k: m[k] for k in ("date", "number", "created_at_utc", "history_through", "pool_size", "unused_in_pool", "repeat_rate", "effective_candidates", "top10_mass", "confidence", "why", "model_version")} | {"occasion": m.get("occasion")} | {"top": {mm: m["top"][mm][:10] for mm in m["top"]}, "weights": m["weights"]["joint"]}
    tm = get(tomorrow); lookup = None; mix = None
    if tm:
        full = json.loads(gzip.open(PRED / "full" / f"{tomorrow.isoformat()}.json.gz").read()); wj = tm["weights"]["joint"]
        s = np.array(full["prior"]) + wj["A"] * np.array(full["A"]) + wj["B"] * np.array(full["B"]) + wj["C"] * np.array(full["C"]); lp = s - M.lse(s)
        o = np.argsort(-lp); lookup = {"words": [full["pool"][j] for j in o[:1500]], "p": [round(float(np.exp(lp[j]) * (1 - tm["out_rate"])), 6) for j in o[:1500]],
                                       "pool": len(full["pool"]), "used": {full["pool"][j]: 1 for j in range(len(full["pool"])) if full["used"][j]}}
        lookup["used"] = [w for w in lookup["used"]]
        oi = np.array([bool(W.orig[W.idx[w]]) for w in full["pool"]]); us = np.array(full["used"], bool)
        pp = np.exp(np.array(full["prior"])); pp = pp / pp.sum() * (1 - tm["out_rate"])
        mix = {"p": {"orig": float(pp[(~us) & oi].sum()), "new": float(pp[(~us) & ~oi].sum() + tm["out_rate"]), "used": float(pp[us].sum())},
               "n": {"orig": int(((~us) & oi).sum()), "new": int(((~us) & ~oi).sum()), "used": int(us.sum())}}
    letters = None
    if tm:
        pw = np.exp(lp) * (1 - tm["out_rate"]); pw = pw / pw.sum(); pool = full["pool"]
        let = np.zeros(26); pos = np.zeros((5, 26))
        for wd, pr in zip(pool, pw):
            for k, c in enumerate(wd): pos[k, M.A2I[c]] += pr
            for c in set(wd): let[M.A2I[c]] += pr
        letters = {"any": [round(float(x), 4) for x in let], "pos": [[round(float(x), 4) for x in r] for r in pos]}
    live = summarize(results)
    pm = postmortem(W, results[-1], [dict(h) for h in hist]) if results else None
    recent = results[-60:][::-1]
    state = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "az_date": today.isoformat(), "version": M.VERSION,
             "labels": M.LABEL, "models": M.MODELS, "baselines": M.BASELINES,
             "today": brief(get(today)), "tomorrow": brief(tm), "lookup": lookup, "letters": letters, "mix": mix, "next_occasion": next_occ(today), "calendar": jload(DATA / "calendar.json"), "replay": jload(DATA / "replay.json"),
             "live": {"days": len(results), "metrics": live, "kind": summarize_kind([r for r in results if r.get("kind")]), "recent": recent, "since": results[0]["date"] if results else None},
             "postmortem": pm, "weights": weights, "history_through": hist[-1]["date"], "puzzles_known": len(hist),
             "backtest": {k: bt[k] for k in ("oos_from", "oos_to", "metrics_oos", "kind_oos", "pool_note", "outside_pool_share_oos", "weights", "version")} if bt else None,
             "backtest_days": [{"date": r["date"], "n": r["n"], "answer": r["answer"], "ranks": r["ranks"], "lp": {m: round(r["lp"][m], 3) for m in r["lp"]}, "in_pool": r["in_pool"]} for r in bt["days"]] if bt else []}
    jsave(DATA / "state.json", state); print("state.json written", (DATA / "state.json").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    {"backtest": cmd_backtest, "daily": cmd_daily, "replay": cmd_replay, "state": cmd_state}[sys.argv[1]]()
