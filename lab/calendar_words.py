"""Occasion calendar: hand-made theme words for days when an editor might pick something festive.
These lists are my own guesses (about 15 words each), not NYT information. The lab TESTS whether they help;
the Calendar signal keeps weight 0 unless the evidence on past years clearly supports it."""
import datetime as dt

def _nth(y, m, wd, n):
    d = dt.date(y, m, 1); c = 0
    while True:
        if d.weekday() == wd:
            c += 1
            if c == n: return d
        d += dt.timedelta(1)

def easter(y):
    a = y % 19; b, c = divmod(y, 100); d, e = divmod(b, 4); f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30; i, k = divmod(c, 4); l = (32 + 2 * e + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31; da = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(y, mo, da)

OCCASIONS = [
    ("Christmas", lambda d: d.month == 12 and d.day in (24, 25), "merry jolly holly elves snowy angel cocoa carol chime bells gifts frost cheer santa candy peace light"),
    ("New Year", lambda d: (d.month == 12 and d.day == 31) or (d.month == 1 and d.day == 1), "toast cheer party clock fresh begin start goals renew dance drink first reset hopes"),
    ("Valentine's Day", lambda d: d.month == 2 and d.day in (13, 14), "heart loves cupid crush flirt sweet amour charm roses adore honey lover candy bloom dates"),
    ("Halloween", lambda d: d.month == 10 and d.day in (30, 31), "ghost witch ghoul scary spook candy skull bones fangs haunt creep trick treat gourd eerie scare devil demon crypt cloak spell magic"),
    ("Thanksgiving", lambda d: d in {_nth(d.year, 11, 3, 4) + dt.timedelta(k) for k in (-1, 0, 1)}, "feast thank gravy stuff pecan maize grace share cider roast bread yams? "),
    ("Independence Day", lambda d: d.month == 7 and d.day in (3, 4), "flags proud union honor spark blast boom party grill unity eagle brave peace"),
    ("Easter", lambda d: d in {easter(d.year) + dt.timedelta(k) for k in (-1, 0)}, "bunny chick lilac candy lambs bloom tulip daisy faith risen cross jelly"),
    ("St. Patrick's Day", lambda d: d.month == 3 and d.day == 17, "lucky irish green pinch fairy charm gold"),
    ("Mother's Day", lambda d: d == _nth(d.year, 5, 6, 2), "mommy mamma dears honor nurse cares loved"),
    ("Father's Day", lambda d: d == _nth(d.year, 6, 6, 3), "daddy papas honor loved coach"),
]
OCC = [(n, f, {w for w in ws.split() if len(w) == 5 and w.isalpha()}) for n, f, ws in OCCASIONS]

def occasion(d):
    """(name, theme words) for date d, or None."""
    for n, f, ws in OCC:
        if f(d): return n, ws
    return None
