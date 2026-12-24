"""Between shows (briefs/between-shows.md), offline (any Python): a made-up library, the real scheduler.
Named cases first, then random lineups (pins, off-air hours, specials, shorts, clip lengths) Off and in both modes,
every plan checked against the rules.      python .claude/tools/between_check.py [FROM-TO] [-v]
FROM-TO: only the random lineups of those seeds, so several can run side by side (100 take about half a minute).

The rules: pins on the second, no hole, one station ID after every programme and never two in a gap, shorts
back to back with one break after the run, no programme cut off that Off doesn't cut, and a plan cut
anywhere and made again has the same programmes (same_again).
Off and clocked channels against another build: between_ab.py."""
import copy
import json
import os
import random
import shutil
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("CB42_REPO") or os.path.join(HERE, "..", "..")     # (between_ab.py: another build)
PROFILE = tempfile.mkdtemp(prefix="cb42-between-")
for name in ("xbmc", "xbmcgui", "xbmcvfs", "xbmcaddon"):
    sys.modules[name] = types.ModuleType(name)
LOG = []


class _Any(object):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: ""


class _Addon(_Any):
    def getAddonInfo(self, key):
        return {"profile": PROFILE, "name": "CableBox 42", "version": "0"}.get(key, REPO)


x = sys.modules["xbmc"]
x.Player = x.Monitor = _Any
x.LOGDEBUG, x.LOGINFO, x.LOGWARNING, x.LOGERROR = 0, 1, 2, 3
x.log = lambda msg, level=0: LOG.append((level, msg))
x.executeJSONRPC = lambda q: "{}"
x.getRegion = x.getInfoLabel = lambda *a: ""
x.getCondVisibility = lambda *a: False
sys.modules["xbmcaddon"].Addon = _Addon
v = sys.modules["xbmcvfs"]
v.translatePath, v.listdir, v.exists = (lambda p: p), (lambda p: ([], [])), (lambda p: False)
sys.path.insert(0, REPO)
from resources.lib import ads, assign, bookmarks, channels, library, scheduler, stations, waiting  # noqa: E402

MIN = 60
T0 = time.mktime((2027, 1, 12, 16, 5, 0, 0, 0, -1))      # a Tuesday in January: no holiday, no summer
VERBOSE = "-v" in sys.argv
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print("%s %s" % ("PASS" if ok else "FAIL", what))


# ---- a library, clips and one channel
SHOWS, MOVIES, CLIPS, SPECIALS = [], [], {}, []


def show(title, dur, n=40, step=1.0):
    return {"key": "tv:" + title, "title": title, "episodes": [
        {"path": "/tv/%s/E%02d.mkv" % (title, i), "title": title, "sub": "Part %d" % i, "label": "S01E%02d" % i,
         "dur": float(dur + i * step)} for i in range(1, n + 1)]}


def resolve(sources):
    want = []
    for s in sources or []:
        want += [x["title"] for x in SHOWS] if s["type"] == "alltv" else [s.get("value")]
    return {"series": [s for s in SHOWS if s["title"] in want],
            "singles": [m for m in MOVIES if any(s["type"] == "allmovies" for s in sources or [])]}


library.resolve = resolve
library.stale = library.is_bad = lambda p: False
library.filler_pool = lambda p: CLIPS.get(p, [])
library.mv_measured = lambda: False
library.chapter_info = lambda p: None
library.all_tvshows = lambda *a: [{"title": s["title"], "genre": []} for s in SHOWS]
stations.clip_folder = lambda ch, t, kind: kind if kind in CLIPS else ""
ads.library_movies = lambda *a: []
assign.load = lambda: {}
scheduler.all_specials = lambda: SPECIALS


def movie(n, dur):
    return {"path": "/movies/M%02d.mkv" % n, "title": "Movie %d" % n, "sub": "", "label": "", "dur": float(dur), "mv": True}


def clips(kind, *durs):
    CLIPS.pop(kind, None)
    if durs:
        CLIPS[kind] = [{"path": "/%s/%d.mp4" % (kind, i), "dur": float(d), "title": kind} for i, d in enumerate(durs)]


def tvs(*names):
    return [{"type": "tvshow", "value": n} for n in names]


def pin(start, minutes, *names):
    return {"id": "p" + start.replace(":", ""), "label": names[0], "start": start, "minutes": minutes, "days": "all",
            "order": "inorder", "sources": tvs(*names)}


def plan(between=None, slot=0, names=None, pins=(), hours=12, wait=0, **kw):
    """One channel planned from T0, from scratch."""
    shutil.rmtree(PROFILE, ignore_errors=True)
    os.makedirs(PROFILE)
    bookmarks._data, bookmarks._mtime = None, 0
    bookmarks._dirty.clear()
    bookmarks.save_all({})
    ch = {"id": "aaaa", "number": 4, "name": "Test", "type": "network", "lineup": "strip", "dayparts": [], "offair": [],
          "sources": tvs(*(names or [s["title"] for s in SHOWS])), "slots": list(pins), "commercials": False,
          "bumps": False, "slot": slot}
    ch.update(kw)
    if between:
        ch["between"] = between
    cfg = {"horizon": hours * 3600, "low_water": 3 * 3600, "house_breaks": 0, "retro_ads": "modern", "promos": True,
           "skip_short": 0, "wait": wait}
    channels.load = lambda: [copy.deepcopy(ch)]
    lu = scheduler.Lineup(cfg)
    s = scheduler.ChannelSchedule(lu.channels[0], cfg)
    s.lineup = lu
    lu.sched["aaaa"] = s
    lu.assignment = {"home": dict((x["title"].lower(), "aaaa") for x in SHOWS), "digest": {}, "mode": 0}
    s.ensure(T0)
    return s


def at(hhmm, day=0):
    lt = time.localtime(T0 + day * 86400)
    return time.mktime((lt[0], lt[1], lt[2], int(hhmm[:2]), int(hhmm[3:]), 0, 0, 0, -1))


def hms(t):
    return time.strftime("%a %H:%M:%S", time.localtime(t + 0.0005))


def is_id(e):
    return e["k"] == "bump" and e.get("p", "").startswith("/ids/")


def full(e):
    if e["p"].startswith("/movies/"):
        return next(m["dur"] for m in MOVIES if m["path"] == e["p"])
    title, name = e["p"].split("/")[2:]
    return next(p["dur"] for s in SHOWS if s["title"] == title for p in s["episodes"] if p["path"].endswith("/" + name))


def dump(s, t0=0, t1=9e12):
    for e in s.data["entries"]:
        if t0 <= e["s"] < t1:
            print("   %s %8.2f %-6s %s" % (hms(e["s"]), e["e"] - e["s"], e["k"], e.get("p") or e.get("sub") or e.get("h") or ""))


def gaps(s):
    """[(programme before, [its breaks], programme after)]: what airs between two programmes, () when nothing."""
    out, prev, cur, lead = [], None, [], None
    for e in s.data["entries"]:
        if e.get("in"):                     # a movie's intro: part of the movie
            lead = e
            continue
        if e["k"] == "show" and lead is not None:
            e, lead = dict(e, s=lead["s"]), None
        if e["k"] == "show":
            if prev is not None:
                out.append((prev, cur, e))
            prev, cur = e, []
        else:
            cur.append(e)
    return out


def fixed(s, t):
    """Is t a fixed start: a pin, a special's start or end?"""
    return any(f is not None and abs(f - t) < 0.5 for f in (s._next_fixed(t - 1), s._special_edge(t - 1)))


def problems(s, off=None):
    """Everything in a plan that breaks a rule."""
    out, ents, blocks, mode = [], s.data["entries"], s.data["blocks"], s.ch.get("between")
    short = s.short_limit()
    ids = CLIPS.get("ids") or []
    least = min([c["dur"] for c in ids] or [scheduler.BETWEEN_CARD])
    for a, b in zip(ents, ents[1:]):
        if abs(b["s"] - a["e"]) > 0.0015:
            out.append("hole of %.3f s at %s" % (b["s"] - a["e"], hms(a["e"])))
    for a, b in zip(blocks, blocks[1:]):
        if abs(b["s"] - a["e"]) > 0.0015:
            out.append("blocks don't meet at %s" % hms(a["e"]))
    for b in blocks:
        first = s.entry_at(b["s"] + 0.01)
        if b["k"] == "show" and (first is None or not (first["k"] == "show" or first.get("in")) or abs(first["s"] - b["s"]) > 0.0015):
            out.append("block %s doesn't open with its programme" % hms(b["s"]))
    for r in s._rules():
        for st, _en in scheduler.rule_occurrences(r, ents[0]["s"], s.data["until"]):
            if ents[0]["s"] < st < s.data["until"] and s._special_at(st)[0] is None and \
                    not any(abs(b["s"] - st) < 0.0015 and b["k"] == "show" for b in blocks):
                out.append("pin %s isn't on the second" % hms(st))
    if [m for m in s.data["marks"] if not any(abs(m - b["s"]) < 0.0015 for b in blocks)]:
        out.append("a mark that is no block's start")
    if [u for u in s.data["undo"] if not any(abs(u[0] - m) < 1e-6 for m in s.data["marks"])]:
        out.append("an undo that belongs to no block")
    run = 0.0
    for a, mid, b in gaps(s):
        length = b["s"] - a["e"]
        n = sum(is_id(e) for e in mid)
        la = a["e"] - a["s"]
        run = run + la if la <= short else 0.0
        if any(e["k"] == "offair" for e in mid):
            run = 0.0
            continue
        if n > 1 and mode:
            out.append("%d IDs in the gap at %s" % (n, hms(a["e"])))
        if mode and length < 0.01 and not fixed(s, b["s"]) and not (la <= short and full(b) <= short) and \
                not tight(s, b["s"]):
            if not (s._next_fixed(b["s"]) and b["s"] + full(b) + (max(c["dur"] for c in ids) if ids else 8) + 62 >
                    min(f for f in (s._next_fixed(b["s"]), s._special_edge(b["s"])) if f)) or la > short:
                out.append("no break at %s" % hms(a["e"]))
        if mode and la <= short and full(b) <= short and length > 0.5 and run < scheduler.BETWEEN_RUN - 0.5 and \
                not fixed(s, b["s"]) and not any(x["k"] != "show" and abs(x["e"] - b["s"]) < 0.01 for x in blocks):
            out.append("a break inside a run of shorts at %s" % hms(a["e"]))
        if mode and length > least + 0.01 and ids and not n:
            out.append("no ID in the %.1f s gap at %s" % (length, hms(a["e"])))
        if mode == "id" and not ids and length > 0.5 and (mid[0]["k"], mid[0].get("sub")) != ("card", "id"):
            out.append("no ID card first in the gap at %s" % hms(a["e"]))
        left = length - sum(e["e"] - e["s"] for e in mid if is_id(e)) - scheduler.UPNEXT_MIN
        if mode == "break" and abs(length - 60) < 0.01 and left >= scheduler.HOUSE_FINAL_MIN and \
                not any(e["k"] in ("retro", "promo", "house", "ad") for e in mid):
            out.append("no house ads in the gap at %s" % hms(a["e"]))
        if length > 0.01:
            run = 0.0
    for e in ents[:-1]:
        if e["k"] == "show" and e["e"] - e["s"] < full(e) - 0.01 and mode:
            hard = s._next_fixed(e["s"])
            edge = s._special_edge(e["s"])
            hard = min(x for x in (hard, edge) if x is not None)
            rule, rs, _re = s._rule_at(e["s"])
            while rule and (s._special_edge(rs) or 9e12) <= e["s"] + 0.5:
                rs = s._special_edge(rs)         # a special ran into the pinned slot
            spent = sum(y["e"] - y["s"] for y in ents if rule and rs - 0.5 < y["s"] < e["s"] and y["k"] != "show")
            if not rule or abs(e["e"] - hard) > 0.01 or e["s"] - spent + full(e) <= hard:
                out.append("%s cut off at %s for a break" % (e["p"], hms(e["e"])))
    return out


def tight(s, t):
    """t is in a pin's stretch that is planned without breaks: one break after each programme more and the
    pin's own programmes would not all end by the next fixed start."""
    for r in s._rules():
        for st, en in scheduler.rule_occurrences(r, t - 1, t + 1):
            hard = min(f for f in (s._next_fixed(st), s._special_edge(st), 9e12) if f is not None)
            inside = [e for e in s.data["entries"] if st - 0.5 < e["s"] < hard and e["k"] == "show"]
            pinned = [e for e in inside if e["s"] < en - 60]
            longest = 60.0 if s.ch["between"] == "break" else max([c["dur"] for c in CLIPS.get("ids") or []] or [8.0])
            if st < t and pinned and sum(full(e) for e in pinned) + len(pinned) * longest > hard - st:
                return True
    return False


def same_again(s, rng):
    """Cut anywhere ahead and planned again: what's kept is untouched, the rules hold, a second cut finds the
    bookmarks where the first left them, and the same programmes and IDs come at the same times.  (Not the
    last one where the pick is another by nature: a special in random order, and right after a run of shorts,
    whose break moved the pick's time.  Ads and promos are picked afresh, as on every channel.)"""
    def programmes():
        return [(b["s"], b["e"], b["t"], b.get("lb")) for b in s.data["blocks"]] + \
               [(e["s"], e["e"], e.get("p")) for e in s.data["entries"] if e["k"] == "show" or is_id(e)]

    def marks():                             # (put back to None: from its first episode, the same as no bookmark)
        shared = dict((k, d["last"]) for k, d in bookmarks._load()["shows"].items() if d["last"])
        return json.dumps([s.data["state"]["last"], shared], sort_keys=True)
    until, was = s.data["until"], programmes()
    m = rng.choice([m for m in s.data["marks"] if m > T0 + 60])
    before = next((b for b in s.data["blocks"] if abs(b["e"] - m) < 0.0015), None)
    first = before and s.first_entry(before)
    run = first and first["k"] == "show" and first["e"] - first["s"] <= s.short_limit() and before["e"] - first["e"] > 0.01
    pick = run or any(b["order"] == "random" for sp in SPECIALS for b in sp["blocks"])
    s.cut(T0, at=m)
    kept, back = programmes(), marks()
    if any(x not in was for x in kept) or any(x[0] > m - 0.0015 for x in kept):
        return False
    s.ensure(T0, horizon=until - T0 - 1, low_water=until - T0 - 1)
    # (that run's break stays where it was planned, even when the new pick is one more short)
    here = "a break inside a run of shorts at %s" % hms(first["e"]) if run else None
    if [p for p in problems(s) if p != here] or not (pick or programmes() == was):
        return False
    s.cut(T0, at=m)
    return programmes() == kept and marks() == back


def named_cases():
    # ---- the brief's case: 22-minute shows, three pins
    SHOWS[:] = [show("Sitcom", 22 * MIN), show("Western", 24 * MIN), show("Quiz", 21 * MIN), show("Drama", 44 * MIN)]
    PINS = [pin("20:00", 30, "Sitcom"), pin("21:00", 30, "Western"), pin("22:00", 30, "Quiz")]
    clips("ids", 11)
    off = plan(pins=PINS)
    check(not [g for g in gaps(off) if g[1] and not fixed(off, g[2]["s"])], "Off: back to back, a gap only before a pin")
    for mode in ("id", "break"):
        s = plan(mode, pins=PINS)
        p = problems(s)
        starts = [b["s"] for b in s.data["blocks"]]
        check(not p, "%s: %d programmes, %d IDs, no rule broken%s" % (
            mode, len(gaps(s)) + 1, sum(is_id(e) for e in s.data["entries"]), "".join("; " + x for x in p[:4])))
        check(all(at(t) in starts for t in ("20:00", "21:00", "22:00")), "%s: the pins start on the second" % mode)
        check(all(sum(is_id(e) for e in g[1]) == 1 for g in gaps(s)), "%s: one ID after every programme" % mode)
        if VERBOSE:
            dump(s, at("18:00"), at("22:30"))
        plain = [g for g in gaps(s) if not fixed(s, g[2]["s"])]
        if mode == "id":
            check(all(len(g[1]) == 1 and abs(g[2]["s"] - g[0]["e"] - 11) < 0.002 for g in plain), "id: the clip alone, 11 s")
        else:
            check(all(abs(g[2]["s"] - g[0]["e"] - 60) < 0.002 for g in plain), "break: 60 s")
            check(all(g[1][-1].get("sub") == "next" and is_id(g[1][-2]) for g in plain), "break: the ID, then Up next, then the show")
            check(all(any(e["k"] in ("retro", "promo", "house") for e in g[1]) for g in plain), "break: house ads in every one")
        check(same_again(s, random.Random(1)), "%s: cut and planned again: the same plan" % mode)

    # ---- the ID once in a gap that a Station Break goes on with
    clips("ids", 11)
    SHOWS[:] = [show("Drama", 44 * MIN)]
    for mode in ("id", "break"):
        s = plan(mode, pins=[pin("20:00", 60, "Drama"), pin("21:20", 60, "Drama")], hours=8)
        long_ = [g for g in gaps(s) if g[2]["s"] - g[0]["e"] > 120]
        check(long_ and all(sum(is_id(e) for e in g[1]) == 1 for g in long_) and not problems(s),
              "%s: a long gap before a pin has the ID once (%d gaps)%s" % (mode, len(long_), problems(s)[:3] or ""))

    # ---- no ID clips: the built-in card
    SHOWS[:] = [show("Sitcom", 22 * MIN), show("Western", 24 * MIN)]
    clips("ids")
    s = plan("id", pins=PINS[:2])
    plain = [g for g in gaps(s) if not fixed(s, g[2]["s"])]
    check(all([(e["k"], e.get("sub"), round(e["e"] - e["s"], 2)) for e in g[1]] == [("card", "id", 8.0)] for g in plain)
          and not problems(s), "id, no clips: the ID card for 8 s, on its own%s" % (problems(s)[:3] or ""))
    before = [g for g in gaps(s) if fixed(s, g[2]["s"]) and g[2]["s"] - g[0]["e"] > 12]
    check(before and all(g[1][0].get("sub") == "id" and g[1][-1].get("sub") == "next" for g in before),
          "id, no clips: before a pin the ID card, then Up next")

    # ---- several clips: not always the same one, the same one again on a re-plan
    clips("ids", 5, 11, 8)
    s = plan("id", pins=PINS[:2])
    check(len(set(e["p"] for e in s.data["entries"] if is_id(e))) == 3 and not problems(s) and same_again(s, random.Random(2)),
          "id, three clips of 5, 8 and 11 s: all of them air%s" % (problems(s)[:3] or ""))

    # ---- shorts
    clips("ids", 11)
    SHOWS[:] = [show("Toons", 7 * MIN), show("Minis", 3 * MIN), show("Sitcom", 22 * MIN), show("Drama", 44 * MIN)]
    for mode in ("id", "break"):
        s = plan(mode, pins=[pin("20:00", 30, "Toons")], hours=24, lineup="shuffle")
        gs = gaps(s)
        runs = [g for g in gs if full(g[0]) <= 720 and full(g[2]) <= 720 and g[1] == []]
        after = [g for g in gs if full(g[0]) <= 720 and full(g[2]) > 720]
        check(runs and after and not problems(s), "%s: %d times short to short with nothing between, %d breaks after a run%s" % (
            mode, len(runs), sum(bool(g[1]) for g in after), "".join("; " + x for x in problems(s)[:4])))
        check(same_again(s, random.Random(3)), "%s, shorts: cut and planned again: the same plan" % mode)
    SHOWS[:] = [show("Toons", 7 * MIN), show("Minis", 3 * MIN)]
    s = plan("id", hours=8)
    big = [g for g in gaps(s) if g[1]]
    apart = [b[2]["s"] - a[2]["s"] for a, b in zip(big, big[1:])]
    check(big and 1800 <= min(apart) and max(apart) < 1800 + 720 + 11 and not problems(s),
          "only shorts: an ID about every half hour (%d-%d min)%s" % (min(apart) / 60, max(apart) / 60, problems(s)[:3] or ""))
    s = plan("id", names=["Toons"], hours=12, offair=[{"start": "00:00", "end": "05:00", "days": "all"}])
    i = next(i for i, e in enumerate(s.data["entries"]) if e["k"] in ("signoff", "offair"))
    check(is_id(s.data["entries"][i - 1]) and not problems(s), "a run of shorts before the sign-off: its break too%s" % (problems(s)[:3] or ""))

    # ---- a pinned slot whose programmes fill it: no programme cut off for a break
    for n, dur, minutes in ((2, 44 * MIN + 50, 90), (3, 29 * MIN + 50, 90), (4, 14 * MIN + 55, 60)):
        SHOWS[:] = [show("Pinned", dur, step=0.0), show("Sitcom", 22 * MIN)]
        end = "%02d:%02d" % (20 + minutes // 60, minutes % 60)
        pins = [pin("20:00", minutes, "Pinned"), pin(end, 30, "Sitcom")]
        for mode in ("id", "break"):
            s = plan(mode, names=["Sitcom"], pins=pins, hours=10)
            got = [e for e in s.data["entries"] if e["k"] == "show" and at("20:00") <= e["s"] < at(end)]
            check(len(got) == n and all(abs(e["e"] - e["s"] - dur) < 0.01 for e in got) and not problems(s),
                  "%s: %d programmes of %d:%02d in a pinned %d minutes, all whole%s" % (
                      mode, n, dur // 60, dur % 60, minutes, "".join("; " + x for x in problems(s)[:3])))
            check(same_again(s, random.Random(4)), "%s: ...and the same again" % mode)

    # ---- a movie channel with intros: the ID after each film, then the next one's intro, then the film
    clips("intros", 20, 35)
    clips("ids", 11)
    SHOWS[:] = [show("Sitcom", 22 * MIN)]
    MOVIES[:] = [movie(i, (81 + 7 * (i % 5)) * MIN + i * 1.7) for i in range(1, 25)]
    for mode in ("id", "break"):
        s = plan(mode, type="movies", sources=[{"type": "allmovies"}], pins=[pin("20:00", 30, "Sitcom"), pin("23:30", 30, "Sitcom")], hours=24)
        films = [i for i, e in enumerate(s.data["entries"]) if e["k"] == "show" and "/movies/" in e["p"]]
        intro = [i for i in films if i and s.data["entries"][i - 1].get("in")]
        ided = [i for i in intro[1:] if s.data["entries"][i - 2]["k"] in ("bump", "card")]
        check(len(films) > 5 and intro == films and ided == intro[1:] and not problems(s) and same_again(s, random.Random(5)),
              "%s: %d movies, each with its intro after the break%s" % (mode, len(films), "".join("; " + x for x in problems(s)[:3])))
    clips("intros")
    MOVIES[:] = []

    # ---- with Wait for me: every airing repeats the episode, and moves on once it's watched
    SHOWS[:] = [show("Sitcom", 22 * MIN, step=31.0), show("Toons", 7 * MIN, step=17.0), show("Drama", 44 * MIN)]
    for mode in ("id", "break"):
        s = plan(mode, pins=[pin("20:00", 30, "Sitcom"), pin("22:00", 60, "Toons")], hours=14, wait=waiting.ALL, lineup="shuffle")
        fine = not problems(s)
        for ep in range(1, 5):
            for name in ("Sitcom", "Toons", "Drama"):
                bookmarks.put("tv:" + name, "/tv/%s/E%02d.mkv" % (name, ep))
            s.follow_waiting(T0)
            later = [e for e in s.data["entries"] if e["k"] == "show" and e["s"] > s.block_at(T0)["e"] + 0.01]
            fine = fine and len(later) > 15 and all(e["p"].endswith("E%02d.mkv" % (ep + 1)) for e in later) and not problems(s)
        check(fine, "%s, Wait for me: after each episode watched, every airing is the next one%s" % (
            mode, "".join("; " + x for x in problems(s)[:3])))

    # ---- specials: nothing across their edges
    clips("ids", 11)
    SHOWS[:] = [show("Sitcom", 22 * MIN), show("Western", 24 * MIN), show("Toons", 7 * MIN), show("Drama", 44 * MIN)]
    day = time.localtime(T0)
    SPECIALS[:] = [{"id": "sp1", "name": "Special", "repeat": "yearly", "when": {"type": "date", "month": day[1], "day": day[2]},
                    "blocks": [{"channel": "aaaa", "start": "19:00", "end": "22:00", "sources": tvs("Western", "Toons"), "order": "continue"}]}]
    for mode in ("id", "break"):
        s = plan(mode, pins=[pin("23:00", 30, "Sitcom")], hours=10)
        inside = [b for b in s.data["blocks"] if at("19:00") <= b["s"] < at("22:00")]
        outside = [b for b in s.data["blocks"] if b not in inside]
        check(abs(inside[0]["s"] - at("19:00")) < 0.002 and abs(inside[-1]["e"] - at("22:00")) < 0.002
              and not any(b.get("sp") for b in outside) and not problems(s),
              "%s: a special starts and ends on the second%s" % (mode, "".join("; " + x for x in problems(s)[:3])))
    SPECIALS[:] = []

    # ---- switched on while a show is on: what's on air stays, its ID follows it
    s = plan(None)
    on = s.block_at(T0)
    s.ch["between"] = "id"
    s.ensure(T0)
    b = s.block_at(T0)
    check(b["s"] == on["s"] and abs(b["e"] - on["e"] - 11) < 0.002 and is_id(s.entry_at(on["e"] + 1)) and not problems(s),
          "switched on: the show on air stays, an ID after it already%s" % (problems(s)[:3] or ""))
    del s.ch["between"]
    s.ensure(T0)
    check(all(not g[1] for g in gaps(s)[1:]), "...and off again: back to back after it")

    # ---- Off stores nothing; clocked channels and other types ignore the key
    ch = {"id": "aaaa", "type": "network", "slot": 0, "sources": tvs("Sitcom")}
    check(channels.config_hash(ch) == channels.config_hash(dict(ch, between=None)) != channels.config_hash(dict(ch, between="id")),
          "Off is no change to the channel; switching on is")
    for slot in (15, 30, 60):
        a, b = plan(None, slot=slot, pins=PINS[:1], commercials=True), None
        a = json.dumps(a.data["entries"])
        b = json.dumps(plan("break", slot=slot, pins=PINS[:1], commercials=True).data["entries"])
        check(a == b, "a channel on a clock (%d min) ignores it" % slot)

    # ---- house breaks: the ID clip in every gap it fits
    s = plan(None)
    for dur in (11, 35):
        clips("ids", dur)
        for house in (False, True):
            s.ch["commercials"] = house
            miss, holes = [], []
            for half in range(1, 1201):
                length = half / 2.0
                s.data["entries"] = []
                s._breaks([])(1000000.0, length, [], [], random.Random(1), final=True, ids=CLIPS["ids"])
                got = s.data["entries"]
                n = sum(is_id(e) for e in got)
                if n != (length >= dur):
                    miss.append(length)
                if got and (abs(got[-1]["e"] - 1000000 - length) > 0.002 or got[0]["s"] != 1000000 or
                            any(abs(p["e"] - q["s"]) > 0.0015 for p, q in zip(got, got[1:]))):
                    holes.append(length)
            check(not miss and not holes, "%s, a %d s clip: once in every gap from %d s up, to 600 s%s" % (
                "house breaks" if house else "no house breaks", dur, dur, (miss or holes)[:5] or ""))
    clips("ids", 35)
    SHOWS[:] = [show("Sitcom", 22 * MIN)]
    s = plan("break", hours=6)
    check(all(sum(is_id(e) for e in g[1]) == 1 for g in gaps(s)) and not problems(s), "a 35 s clip airs in a Short break too")

    # ---- commercials on the channel: the short break runs them
    clips("commercials", 15, 30, 15, 20)
    clips("ids", 11)
    s = plan("break", hours=6, commercials=True)
    check(all(any(e["k"] == "ad" for e in g[1]) and abs(g[2]["s"] - g[0]["e"] - 60) < 0.002 for g in gaps(s)) and not problems(s),
          "break, with commercials: 60 s of them, nothing inside a show%s" % (problems(s)[:3] or ""))
    clips("commercials")


def lineup(seed):
    """A random library, clips, pins, off-air hours and specials: (its random generator, plan()'s arguments)."""
    r = random.Random(seed)
    SHOWS[:] = [show("S%d" % i, r.choice((3, 7, 11.7, 12.3, 14.9, 21, 22.4, 29.8, 43, 44.8, 58)) * MIN + r.random() * 9, step=r.random() * 3)
                for i in range(r.randint(1, 5))]
    names = [s["title"] for s in SHOWS]
    clips("ids", *[r.choice((4, 5.04, 8, 11, 14.97, 20, 31, 45)) for _ in range(r.randint(0, 3))])
    pins, t = [], 17 * 60
    while t < 27 * 60 and len(pins) < 7:
        t += r.choice((30, 30, 45, 60, 90, 120, 150, 180))
        m = r.choice((30, 30, 60, 60, 90, 120))
        pins.append(pin("%02d:%02d" % (t // 60 % 24, t % 60), m, *r.sample(names, r.randint(1, min(2, len(names))))))
        t += m if r.random() < 0.6 else m + r.choice((15, 30, 60))
    kw = {"pins": pins[:r.randint(0, 7)], "lineup": r.choice(("strip", "shuffle")), "commercials": r.random() < 0.5, "hours": 14}
    if r.random() < 0.3:
        kw["offair"] = [{"start": "01:00", "end": "05:00", "days": "all"}]
    SPECIALS[:] = []
    if r.random() < 0.3:
        day = time.localtime(T0)
        SPECIALS.append({"id": "sp1", "name": "Special", "repeat": "yearly",
                         "when": {"type": "date", "month": day[1], "day": day[2]},
                         "blocks": [{"channel": "aaaa", "start": "18:%02d" % r.choice((0, 30)), "end": "22:00",
                                     "sources": tvs(*r.sample(names, 1)), "order": r.choice(("continue", "random"))}]})
    return r, kw


def main():
    part = next((a.split("-") for a in sys.argv[1:] if a[0].isdigit()), None)
    if part is None:
        named_cases()
    fails, again, count = [], [], 0
    for seed in range(*(int(n) for n in part or (0, 100))):
        r, kw = lineup(seed)
        for mode in (None, "id", "break"):
            s = plan(mode, **kw)
            count += 1
            fails += ["seed %d %s: %s" % (seed, mode, p) for p in problems(s)[:2]]
            if not same_again(s, r):
                again.append("seed %d %s" % (seed, mode))
    check(not fails, "%d random plans: no rule broken%s" % (count, "".join("\n     " + f for f in fails[:12])))
    check(not again, "%d random plans cut and planned again: the same%s" % (count, "".join("\n     " + f for f in again[:12])))
    errs = sorted(set(m for lv, m in LOG if lv == 3 or "failed" in m or m.startswith("promos ")))
    check(not errs, "no errors in the log %s" % (errs[:3] or ""))
    shutil.rmtree(PROFILE, ignore_errors=True)
    print("FAILED: %d" % bad if bad else "ALL PASS")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
