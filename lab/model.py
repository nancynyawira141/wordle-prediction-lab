"""Wordle Prediction Lab: the forecasting models.

Every model answers one question: "given ONLY the answers up to a cutoff date, how likely is each
candidate word to be the answer on a later date?"  Nothing here ever looks at the answer it is judging.

Design (plain language):
  * Prior (the "Repeat/Unused" model): words that were never an answer are far more likely than words
    that already were, but the observed repeat rate is used, not an assumption.
  * Evidence models add "log-likelihood ratio" terms learned from past answers with a recency decay:
        A Historical profile : letter-by-position, vowel count, double letters
        B Language           : how common the word is in English (frequency band)
        C Pattern            : overlap with the last 3 answers, same first/last letter as yesterday,
                               weekday x frequency (does the editor ease/harden the week?)
  * E Combined = prior + weighted sum of A, B, C.  The weights are FIT on past data only and written
    to data/weights.json together with the date range they were fit on.
  * Baselines: Random (every candidate equal) and Unused (equal among never-used words).
"""
import csv, datetime as dt, json, math, pathlib
import numpy as np
import calendar_words as CAL

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = "1.2"
TOPK_FREQ = 8000          # candidate pool = original list + this many most common words + past answers
HALF_LIFE = 300.0         # days: how fast old answers fade in the learned patterns
TRAIN_DAYS = 700          # only the most recent answers are used for the learned patterns
EPS_USED = 1e-3           # floor for "unused" baseline mass on reused words
MODELS = ["historical", "language", "pattern", "repeat", "combined"]
BASELINES = ["random", "unused"]
LABEL = {"historical": "Historical", "language": "Language", "pattern": "Pattern", "repeat": "Repeat", "combined": "Combined",
         "random": "Random guess", "unused": "Unused words"}
A2I = {c: i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz")}


def lse(x, axis=None):
    m = np.max(x, axis=axis, keepdims=True)
    return (m + np.log(np.sum(np.exp(x - m), axis=axis, keepdims=True))).squeeze() if axis is None else (m + np.log(np.sum(np.exp(x - m), axis=axis, keepdims=True))).squeeze(axis)


class World:
    """Static word facts (letters, frequency bands) for every word we might ever score."""

    def __init__(self, history):
        orig = [w for w in (ROOT / "inputs/original_answers.txt").read_text().split() if len(w) == 5]
        freq = {}
        with open(ROOT / "inputs/word_frequency.csv") as f:
            for r in csv.DictReader(f):
                freq[r["word"]] = float(r["occurrence"])
        words = sorted(set(freq) | set(orig) | {h["answer"] for h in history})
        self.words = words; self.idx = {w: i for i, w in enumerate(words)}; V = len(words)
        self.orig = np.zeros(V, bool); self.orig[[self.idx[w] for w in orig]] = True
        lo = min(v for v in freq.values() if v > 0) / 10
        self.logf = np.array([math.log10(max(freq.get(w, lo), lo)) for w in words])
        self.has_freq = np.array([w in freq for w in words])
        edges = np.quantile(self.logf[self.has_freq], np.linspace(0, 1, 11)[1:-1])
        self.fbin = np.searchsorted(edges, self.logf).astype(int)                 # 0..9
        self.L = np.array([[A2I[c] for c in w] for w in words], dtype=int)         # (V,5)
        self.vow = np.array([sum(c in "aeiou" for c in w) for w in words]).clip(0, 4)
        self.rep = np.array([len(set(w)) < 5 for w in words]).astype(int)
        self.pres = np.zeros((V, 26));
        for p in range(5): self.pres[np.arange(V), self.L[:, p]] = 1
        order = np.argsort(-self.logf); self.freqrank = np.empty(V, int); self.freqrank[order] = np.arange(V)
        self.topk = self.freqrank < TOPK_FREQ
        self.V = V


def prep_history(history):
    h = sorted(history, key=lambda r: r["date"])
    return [dict(r, d=dt.date.fromisoformat(r["date"])) for r in h]


def ratio_term(train_bin, train_w, pool_bin, nbins, strength=25.0):
    """log( P(bin | answers) / P(bin | candidates) ) with a prior centred on the candidate distribution."""
    pc = np.bincount(pool_bin, minlength=nbins) / len(pool_bin)
    ac = np.bincount(train_bin, weights=train_w, minlength=nbins)
    pa = (ac + strength * pc) / (ac.sum() + strength)
    return np.log(np.maximum(pa, 1e-12) / np.maximum(pc, 1e-12)).clip(-3, 3)


FIRST_EDGES = [100, 200, 300, 600, 1000]      # puzzle number on which a word was FIRST an answer (repeats come from the earliest puzzles)
RATE_HALF_LIFE = 30.0                         # days: how fast "where answers come from" fades


def forecast(W, hist, target_date):
    """Per-candidate prior + evidence terms for `target_date`, learned ONLY from `hist` (answers before the cutoff)."""
    past = hist
    past_idx = np.array([W.idx[r["answer"]] for r in past])
    pool_mask = W.orig | W.topk; pool_mask[past_idx] = True
    pool = np.where(pool_mask)[0]; n = len(pool)
    cutoff = past[-1]["d"]
    # ---- bookkeeping: first use, last use, class of every past answer (used / original list / newer word)
    first_seen, last_seen, first_num, uses = {}, {}, {}, {}
    cls_all, gap_all = [], []
    for r in past:
        w = r["answer"]
        if w in first_seen: cls_all.append("used"); gap_all.append(first_num[w])
        else:
            first_seen[w] = r["d"]; first_num[w] = r["n"]; cls_all.append("orig" if W.orig[W.idx[w]] else "new"); gap_all.append(None)
        last_seen[w] = r["d"]; uses[w] = uses.get(w, 0) + 1
    # ---- Repeat / unused prior: where do answers come from lately? (exponentially fading counts)
    rec = past[-365:]; rc = cls_all[-365:]
    wt = np.array([0.5 ** ((cutoff - r["d"]).days / RATE_HALF_LIFE) for r in rec]); tot = wt.sum() + 1.5
    c_used = sum(w for w, c in zip(wt, rc) if c == "used"); c_orig = sum(w for w, c in zip(wt, rc) if c == "orig")
    c_out = sum(w for w, c, r in zip(wt, rc, rec) if c == "new" and not W.topk[W.idx[r["answer"]]])
    c_new = sum(w for w, c in zip(wt, rc) if c == "new")
    r_used, r_orig = (c_used + .5) / tot, (c_orig + .5) / tot
    r_new_in = (c_new - c_out + .5) / tot; out_rate = (c_out + .5) / tot
    rate = r_used
    used = np.zeros(W.V, bool); used[past_idx] = True
    used_p = used[pool]; orig_p = W.orig[pool]
    m_used, m_orig, m_new = used_p, (~used_p) & orig_p, (~used_p) & (~orig_p)
    nu = int((~used_p).sum()); nuse = int(used_p.sum())
    logD = np.empty(n)
    # repeats: learn WHICH old words come back (so far: almost only words from the earliest puzzles, each at most once)
    fn_p = np.array([first_num[W.words[i]] if used[i] else 0 for i in pool]); uses_p = np.array([uses[W.words[i]] if used[i] else 0 for i in pool])
    bk = lambda a: np.searchsorted(FIRST_EDGES, a)
    rep_first = np.array([g for g in gap_all if g is not None])
    if m_used.any():
        pb = np.bincount(bk(fn_p[m_used]), minlength=6) / m_used.sum()
        ab = np.bincount(bk(rep_first), minlength=6) + 0.3 if len(rep_first) else np.full(6, 1.0)
        ab = ab / ab.sum(); ratio = np.log(ab / np.maximum(pb, 1e-6)).clip(-6, 3)
        w_ = np.exp(ratio[bk(fn_p)]) * np.where(uses_p >= 2, 0.02, 1.0)           # a word already used twice almost never returns
        w_ = w_[m_used]; w_ = w_ / w_.sum()
        logD[m_used] = math.log(max(r_used, 1e-9)) + np.log(np.maximum(w_, 1e-12))
    for mask, r in ((m_orig, r_orig), (m_new, r_new_in)):
        logD[mask] = math.log(max(r, 1e-9) / max(int(mask.sum()), 1))
    logD -= lse(logD)
    # ---- Evidence, learned PER CLASS: first-time answers of that class vs the still-unused words of that class
    tr = past[-TRAIN_DAYS:]; base = len(past) - len(tr); tr_idx = past_idx[base:]; ctr = np.array(cls_all[base:])
    age = np.array([(cutoff - r["d"]).days for r in tr], float); tw = 0.5 ** (age / HALF_LIFE)
    ov_tr = np.zeros(len(tr), int)
    for j in range(len(tr)):
        i = base + j
        if i >= 3:
            u = np.zeros(26)
            for r in past[i - 3:i]: u = np.maximum(u, W.pres[W.idx[r["answer"]]])
            ov_tr[j] = int(W.pres[tr_idx[j]] @ u)
    ov_tr = ov_tr.clip(0, 6)
    same = {pos: np.array([int(W.L[tr_idx[j], pos] == W.L[W.idx[past[base + j - 1]["answer"]], pos]) if base + j >= 1 else 0 for j in range(len(tr))]) for pos in (0, 4)}
    u3 = np.zeros(26)
    for r in past[-3:]: u3 = np.maximum(u3, W.pres[W.idx[r["answer"]]])
    ov_pool = (W.pres[pool] @ u3).astype(int).clip(0, 6)
    y = W.idx[past[-1]["answer"]]
    pool_same = {pos: (W.L[pool, pos] == W.L[y, pos]).astype(int) for pos in (0, 4)}
    tr_wd = np.array([r["d"].weekday() for r in tr]); wd = target_date.weekday()
    sA, sB, sC = np.zeros(n), np.zeros(n), np.zeros(n)
    for cname, cmask in (("orig", m_orig), ("new", m_new)):
        tm = ctr == cname
        if tm.sum() < 15 or cmask.sum() < 15: continue
        ti, tww = tr_idx[tm], tw[tm]; cp = pool[cmask]; cidx = np.where(cmask)[0]; st = 30 if cname == "orig" else 60
        a = np.zeros(len(cp))
        for p in range(5):
            pc = np.bincount(W.L[cp, p], minlength=26) / len(cp); ac = np.bincount(W.L[ti, p], weights=tww, minlength=26)
            pa = (ac + st * pc) / (ac.sum() + st)
            a += np.log(np.maximum(pa, 1e-12) / np.maximum(pc, 1e-9))[W.L[cp, p]]
        a = a / 2.5 + ratio_term(W.vow[ti], tww, W.vow[cp], 5, st)[W.vow[cp]] + ratio_term(W.rep[ti], tww, W.rep[cp], 2, st)[W.rep[cp]]
        b = ratio_term(W.fbin[ti], tww, W.fbin[cp], 10, st)[W.fbin[cp]]
        c = ratio_term(ov_tr[tm], tww, ov_pool[cmask], 7, st)[ov_pool[cmask]]
        for pos in (0, 4): c = c + ratio_term(same[pos][tm], tww, pool_same[pos][cmask], 2, 2 * st)[pool_same[pos][cmask]]
        sel = tm & (tr_wd == wd)
        if sel.sum() >= 12:
            c = c + ratio_term(W.fbin[tr_idx][sel], tw[sel], W.fbin[cp], 10, 1.5 * st)[W.fbin[cp]] - ratio_term(W.fbin[ti], tww, W.fbin[cp], 10, st)[W.fbin[cp]]
        sA[cidx], sB[cidx], sC[cidx] = a, b, c
    # ---- E Calendar: on festive days, a small hand-made list of themed words
    sE = np.zeros(n); occ = CAL.occasion(target_date)
    if occ:
        sE = np.array([1.0 if W.words[i] in occ[1] else 0.0 for i in pool])
    clsv = np.where(m_orig, 0, np.where(m_new, 1, -1))
    return dict(pool=pool, n=n, logD=logD, cls=clsv, A=sA, B=sB, C=sC, E=sE, occasion=occ[0] if occ else None, rate=rate, out_rate=out_rate, used=used_p, nu=nu, n_used_pool=nuse, r_orig=r_orig, r_new=r_new_in)


def logprob(prior, terms, weights, cls=None):
    """weights may be numbers, or (orig-word weight, new-word weight) pairs."""
    s = prior.copy()
    for w, t in zip(weights, terms):
        if isinstance(w, tuple): s = s + np.where(cls == 1, w[1], w[0]) * t
        else: s = s + w * t
    return s - lse(s)


def pair(j, k):
    return (j.get(k + "_o", j[k]), j.get(k + "_n", j[k]))


def model_logprobs(F, weights):
    """Per-model normalised log-probabilities over the pool (before the out-of-pool share)."""
    A, B, C, D = F["A"], F["B"], F["C"], F["logD"]
    E = F.get("E", np.zeros(F["n"])); n = F["n"]; single, joint = weights["single"], weights["joint"]
    out = {
        "historical": logprob(D, [A], [single["A"]]),
        "language": logprob(D, [B], [single["B"]]),
        "pattern": logprob(D, [C], [single["C"]]),
        "repeat": logprob(D, [], []),
        "combined": logprob(D, [A, B, C, E], [pair(joint, "A"), pair(joint, "B"), pair(joint, "C"), joint.get("E", 0)], F.get("cls")),
        "random": np.full(n, -math.log(n)),
    }
    pu = np.where(F["used"], math.log(EPS_USED / max(F["n_used_pool"], 1)), 0.0)
    pu = np.where(F["used"], pu, math.log((1 - EPS_USED) / max(F["nu"], 1)))
    out["unused"] = pu
    return out


def fit_weights(days):
    """days: list of dicts(prior, A, B, C, a) where a is the index of the actual word in the pool (or -1).
    Returns best weights by total log-likelihood (out-of-pool days contribute the same constant for all)."""
    ds = [d for d in days if d["a"] >= 0]
    def score(wa, wb, wc):
        tot = 0.0
        for d in ds:
            s = d["prior"] + wa * d["A"] + wb * d["B"] + wc * d["C"]
            tot += s[d["a"]] - lse(s)
        return tot / len(ds)
    grid = [0, .25, .5, .75, 1.0, 1.25]
    single = {}
    for key, ix in (("A", 0), ("B", 1), ("C", 2)):
        best = max(((score(*[g if j == ix else 0 for j in range(3)]), g) for g in grid))
        single[key] = best[1]
    best = None
    for wa in grid:
        for wb in grid:
            for wc in grid:
                s = score(wa, wb, wc)
                if best is None or s > best[0]: best = (s, wa, wb, wc)
    base = score(0, 0, 0)
    # class-specific refinement: separate weights for original-list words (_o) and newer words (_n), by coordinate ascent
    par = {"A_o": best[1], "B_o": best[2], "C_o": best[3], "A_n": best[1], "B_n": best[2], "C_n": best[3]}
    def score2(p):
        tot = 0.0
        for d in ds:
            c = d.get("cls")
            if c is None: return -1e9
            s = d["prior"] + np.where(c == 1, p["A_n"], p["A_o"]) * d["A"] + np.where(c == 1, p["B_n"], p["B_o"]) * d["B"] + np.where(c == 1, p["C_n"], p["C_o"]) * d["C"]
            tot += s[d["a"]] - lse(s)
        return tot / len(ds)
    cur = score2(par)
    for _ in range(2):
        for k in list(par):
            for g in [0, .25, .5, .75, 1.0, 1.5, 2.0]:
                t = dict(par); t[k] = g; sc = score2(t)
                if sc > cur + 1e-5: par, cur = t, sc
    # Calendar: only festive days are affected, so fit it on those alone; adopt it only if it clearly helps (> 1 nat total)
    cal = [d for d in ds if d.get("E") is not None and d["E"].any()]
    wE, gain = 0.0, 0.0
    for g in [0.5, 1.0, 1.5, 2.0, 3.0]:
        tot = 0.0
        for d in cal:
            s0 = d["prior"] + best[1] * d["A"] + best[2] * d["B"] + best[3] * d["C"]; s1 = s0 + g * d["E"]
            tot += (s1[d["a"]] - lse(s1)) - (s0[d["a"]] - lse(s0))
        if tot > gain and tot > 1.0: wE, gain = g, tot
    return {"single": single, "joint": {"A": best[1], "B": best[2], "C": best[3], "E": wE, **par}, "class_split_loglik_per_day": cur, "calendar_days": len(cal), "calendar_gain_nats": round(float(gain), 3),
            "fit_loglik_per_day": best[0], "fit_baseline_loglik_per_day": base, "fit_days": len(ds)}
