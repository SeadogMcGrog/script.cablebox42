"""Wait for me, offline (any Python): a made-up library and lineup, a made-up clock.  Plans days of
airings with the real scheduler and "watches" them with the TV's own wait_tick, and checks that a show
on the list moves on only when enough of it was on screen.   python .claude/tools/wait_check.py"""
import copy
import json
import os
import shutil
import sys
import tempfile

import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE = tempfile.mkdtemp(prefix="cb42-wait-")
for name in ("xbmc", "xbmcgui", "xbmcvfs", "xbmcaddon"):
    sys.modules[name] = types.ModuleType(name)
LOG, SET = [], {}


class _Any(object):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: ""


class _Addon(_Any):
    def getAddonInfo(self, key):
        return {"profile": PROFILE, "name": "CableBox 42", "version": "0"}.get(key, os.path.join(HERE, "..", ".."))

    def getSetting(self, key):
        return str(SET.get(key, ""))

    def setSetting(self, key, value):
        SET[key] = value

    def getLocalizedString(self, i):
        return ""


x = sys.modules["xbmc"]
x.Player = x.Monitor = _Any
x.LOGDEBUG, x.LOGINFO, x.LOGWARNING, x.LOGERROR = 0, 1, 2, 3
x.log = lambda msg, level=0: LOG.append((level, msg))
x.executeJSONRPC = lambda q: "{}"
x.getRegion = x.getInfoLabel = lambda *a: ""
x.getCondVisibility = lambda *a: False
sys.modules["xbmcgui"].WindowXML = sys.modules["xbmcgui"].WindowXMLDialog = sys.modules["xbmcgui"].Window = _Any
sys.modules["xbmcaddon"].Addon = _Addon
sys.modules["xbmcvfs"].translatePath = lambda p: p
sys.modules["xbmcvfs"].listdir = lambda p: ([], [])
sys.modules["xbmcvfs"].exists = lambda p: False
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from resources.lib import assign, bookmarks, channels, library, scheduler, tv, waiting  # noqa: E402

DAY, MIN = 86400, 60
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print("%s %s" % ("PASS" if ok else "FAIL", what))


def show(title, n=12, dur=22 * MIN, odd=None):
    return {"key": "tv:" + title, "title": title, "episodes": [
        {"path": "/tv/%s/S01E%02d.mkv" % (title, i), "title": title, "sub": "Part %d" % i, "label": "S01E%02d" % i,
         "dur": float((odd or {}).get(i, dur + i))} for i in range(1, n + 1)]}


SHOWS = [show("Serial", odd={4: 50 * MIN}), show("Sitcom"), show("Western"), show("Quiz"), show("Hospital")]


def resolve(sources):
    want = None
    for s in sources or []:
        if s["type"] == "alltv":
            want = [x["title"] for x in SHOWS]
        else:
            want = (want or []) + [s["value"]]
    return {"series": [s for s in SHOWS if s["title"] in (want or [])], "singles": []}


library.resolve = resolve
library.stale = library.is_bad = lambda p: False
library.filler_pool = lambda p: []
library.mv_measured = lambda: False
library.all_tvshows = lambda *a: [{"title": s["title"], "genre": []} for s in SHOWS]


def tvs(*names):
    return [{"type": "tvshow", "value": n} for n in names]


def pin(i, t, name):
    return {"id": i, "start": t, "end": "%02d:%s" % (int(t[:2]) + (t[3:] == "30"), "00" if t[3:] == "30" else "30"),
            "days": "all", "sources": tvs(name), "order": "inorder"}


def channel(cid, num, names, slots=()):
    return {"id": cid, "number": num, "name": cid, "type": "network", "sources": tvs(*names), "dayparts": [],
            "offair": [], "slots": list(slots), "commercials": False, "slot": 30, "bumps": False}


CHANS = [channel("aaaa", 4, ["Serial", "Sitcom"], [pin("r1", "20:00", "Serial"), pin("r2", "22:00", "Serial")]),
         channel("bbbb", 5, ["Western", "Quiz"], [pin("r3", "21:00", "Serial")]),
         channel("cccc", 6, ["Hospital", "Quiz"])]
HOME = {"serial": "aaaa", "sitcom": "aaaa", "western": "bbbb", "quiz": "bbbb", "hospital": "cccc"}
T0 = time.mktime((2027, 1, 12, 12, 0, 0, 0, 0, -1))      # a Tuesday noon in January: no holiday, no summer


class Rig(object):
    """One Kodi's worth of CableBox: a lineup and a TV, on a clock of its own."""

    def __init__(self, mode, names=(), share=0, fresh=True):
        if fresh:
            shutil.rmtree(PROFILE, ignore_errors=True)
            os.makedirs(PROFILE)
            bookmarks._data, bookmarks._mtime = None, 0
            bookmarks._dirty.clear()
            bookmarks.save_all({})
            waiting.save(names)
        self.now = T0
        self.cfg = {"wait": mode, "horizon": 12 * 3600, "low_water": 3 * 3600, "house": 2, "promos": False}
        channels.load = lambda: copy.deepcopy(CHANS)
        assign.load = lambda: {}
        self.lineup = scheduler.Lineup(self.cfg)
        self.lineup.assignment = {"home": HOME, "digest": {}, "mode": 0}
        assign.refresh = lambda chans: (self.lineup.assignment, False)
        self.share = share
        self.tv = self.make_tv()
        self.plan()

    def make_tv(self, kept=None):
        rig = self

        class TV(object):
            PLAYING = None
            sub = failed_key = None
            wait_next = 0
            play_token = av_started_token = 1
            guide_next = 1
            threads = []
            wait_kept = kept is not None
            closing = False
            for _n in ("wait_tick", "wait_watched", "wait_note", "wait_tv_off"):
                locals()[_n] = getattr(tv.TVWindow, _n)

            def programme_on(self):
                return self.PLAYING is not None

            def wait_follow(self):
                bookmarks.flush()
                rig.moved = rig.lineup.follow_waiting(rig.now)
        t = TV()
        t.lineup = self.lineup
        t.cur_key = "x"
        t.wait = waiting.Airings(waiting.share(self.share), kept, self.now)
        t.player = types.SimpleNamespace(getTime=lambda: t.PLAYING)
        return t

    def plan(self):
        for c in self.lineup.channels:
            self.lineup.schedule(c, True, self.now)
        self.lineup.follow_waiting(self.now)

    def relist(self, mode=None, names=None):
        if names is not None:
            waiting.save(names)
        if mode is not None:
            self.cfg["wait"] = mode
        self.plan()

    def sched(self, cid):
        return self.lineup.sched[cid]

    def airings(self, title, cid=None, after=None):
        """[(start, channel, episode)] planned from now on."""
        out = []
        for c in self.lineup.channels:
            if cid in (None, c["id"]):
                s = self.sched(c["id"])
                for b in s.data["blocks"]:
                    if b["t"] == title and b["s"] >= (self.now if after is None else after):
                        out.append((b["s"], c["id"], os.path.basename(s._block_path(b) or "")[:6]))
        return sorted(out)

    def go(self, to):
        """The TV off until then (topped up every 30 minutes, like the service)."""
        while self.now < to:
            self.now = min(to, self.now + 1800)
            self.plan()

    def at(self, hhmm, days=0):
        lt = time.localtime(T0 + days * DAY)
        return time.mktime((lt[0], lt[1], lt[2], int(hhmm[:2]), int(hhmm[3:]), 0, 0, 0, -1))

    def watch(self, cid, share, start=0.0, until_end=False):
        """The programme on air on cid, on screen from `start` of it for `share` of its length; then
        the viewer flips away (until_end: the TV stays on elsewhere until the slot is over)."""
        s, b = self.sched(cid), None
        b = s.block_at(self.now)
        self.tv.ch = {"id": cid, "name": cid}
        total = sum(e["e"] - e["s"] for e in s.data["entries"] if e["k"] == "show" and b["s"] <= e["s"] < b["e"])
        seen, base = 0.0, 0.0
        clock = b["s"]
        while clock < b["e"] and seen < share * total:
            e = s.entry_at(clock)
            self.tv.cur_entry = e
            on = e is not None and e["k"] == "show" and (clock - e["s"]) + e.get("o", 0) >= start * total
            self.tv.PLAYING = (clock - e["s"] + e.get("o", 0)) if on else None
            self.now = clock
            self.tv.wait_tick(s, e, clock)
            for t in self.tv.threads:
                t.join()
            if on:
                seen += 1.05
            clock += 1.05
        self.tv.PLAYING = None
        self.tv.wait.off()
        if until_end:
            self.now = b["e"] + 2
            self.tv.cur_entry = None
            self.tv.wait_tick(s, None, self.now)
        return seen / total - base


def plans(rig):
    return dict((c["id"], json.loads(json.dumps(rig.sched(c["id"]).data["entries"]))) for c in rig.lineup.channels)


def ep(rig, cid, when):
    s = rig.sched(cid)
    b = s.block_at(when + 1)
    return os.path.basename(s._block_path(b))[:6] if b else None


# ---- nothing waits: the same plans
a = Rig(waiting.NONE, ["Serial"])
p0 = plans(a)
b = Rig(waiting.LISTED, [])
check(plans(b) == p0, "None (with a list) and Shows on my list with an empty list plan the same")
check(not any(x.get("w") for c in CHANS for x in b.sched(c["id"]).data["blocks"]), "...and mark nothing")
hist = [e[2] for e in a.airings("Serial", "aaaa", 0)]
check(len(set(hist)) > 1, "None: the show goes on as it airs (%s)" % " ".join(hist))

# ---- listed: nobody watches
r = Rig(waiting.LISTED, ["Serial"])
seen = set(e[2] for e in r.airings("Serial"))
check(seen == {"S01E01"}, "listed: every planned airing is the first episode (%s)" % sorted(seen))
others = [e for e in r.airings("Sitcom")]
check(len(set(e[2] for e in others)) == len(others) > 1, "an unlisted show on the same channel goes on as it airs")
r.go(r.at("19:30", 3))
got = [ep(r, "aaaa", r.at("20:00", 3)), ep(r, "aaaa", r.at("22:00", 3)), ep(r, "bbbb", r.at("21:00", 3))]
check(got == ["S01E01"] * 3, "three days unwatched: still the first episode, both channels (%s)" % got)

# ---- 30%, 60%
r.go(r.at("20:00", 3))
r.watch("aaaa", 0.30, until_end=True)
check(ep(r, "bbbb", r.at("21:00", 3)) == "S01E01", "30% watched: the next airing (other channel) repeats it")
check(any("29% on screen" in m or "30% on screen" in m for _l, m in LOG), "...and the log says so: %s" % [m for _l, m in LOG if "Wait for me" in m][-1:])
r.go(r.at("21:00", 3))
before = plans(r)
LOG[:] = []
r.watch("bbbb", 0.60)
check(bookmarks.get("tv:Serial")[1].endswith("S01E01.mkv"), "60% watched on the second channel: the show's place moves")
check(ep(r, "aaaa", r.at("22:00", 3)) == "S01E02", "...and the first channel's next airing is S01E02 at once")
after = plans(r)
t22 = r.at("22:00", 3)
wait_blocks = [(b["s"], b["e"]) for c in CHANS for b in r.sched(c["id"]).data["blocks"] if b.get("w") and b["s"] > r.now]


def elsewhere(p):
    return dict((c, [e for e in v if not any(s <= e["s"] < t for s, t in wait_blocks)]) for c, v in p.items())


check(elsewhere(before) == elsewhere(after), "...and nothing else in the plan moved")
r.go(r.at("12:30", 4))
check(ep(r, "aaaa", r.at("20:00", 4)) == "S01E02", "unwatched since: S01E02 again the next day")

# ---- tuning in and out, late, breaks
r.go(r.at("20:00", 4))
r.watch("aaaa", 0.35)
r.watch("aaaa", 0.30, start=0.65)
check(ep(r, "aaaa", r.at("22:00", 4)) == "S01E03", "two stretches of 35% and 30% add up")
r.go(r.at("22:00", 4))
r.watch("aaaa", 0.9, start=0.75, until_end=True)
check(ep(r, "bbbb", r.at("21:00", 5)) in (None, "S01E03"), "tuned in for the last quarter: it waits")

# ---- an episode of another length: the plan goes on from there
r.go(r.at("20:00", 5))
check(ep(r, "aaaa", r.at("20:00", 5)) == "S01E03", "S01E03 is on at 8")
r.watch("aaaa", 0.6)
s = r.sched("aaaa")
b = s.block_at(r.at("22:00", 5) + 1)
check(s._block_path(b).endswith("S01E04.mkv") and b["e"] - b["s"] == 3600, "a 50-minute S01E04 gets the hour it needs")
check(all(abs(x["s"] - y["e"]) < 0.01 for x, y in zip(s.data["entries"][1:], s.data["entries"])), "...with no hole in the plan")

# ---- Most
m = Rig(waiting.LISTED, ["Serial"], share=1)
m.go(m.at("20:00"))
m.watch("aaaa", 0.80, until_end=True)
check(ep(m, "bbbb", m.at("21:00")) == "S01E01", "Most: 80% repeats")
m.go(m.at("21:00"))
m.watch("bbbb", 0.95)
check(ep(m, "aaaa", m.at("22:00")) == "S01E02", "Most: 95% moves on")

# ---- TV off and on again within the airing
k = Rig(waiting.LISTED, ["Serial"])
k.go(k.at("20:00"))
k.watch("aaaa", 0.30)
kept = [dict(v) for v in k.tv.wait.items.values() if v.get("w")]
k.tv = k.make_tv(json.loads(json.dumps(kept)))
k.watch("aaaa", 0.30, start=0.4)
check(ep(k, "bbbb", k.at("21:00")) == "S01E02", "30% before and 30% after the TV was off: it moves on")

# ---- listed and taken off while it's on
n = Rig(waiting.NONE, [])
n.go(n.at("20:00"))
now_ep = ep(n, "aaaa", n.now)
n.watch("aaaa", 0.40)
n.relist(waiting.LISTED, ["Serial"])
s = n.sched("aaaa")
if not s.block_at(n.now).get("w"):
    s.wait_from_here(n.now)
    n.plan()
check(s.block_at(n.now).get("w") == "tv:Serial", "listed while it's on: the airing on now waits too")
check(ep(n, "bbbb", n.at("21:00")) == now_ep, "...and repeats if it isn't watched (%s)" % now_ep)
n.watch("aaaa", 0.20, start=0.4)
nxt = "S01E%02d" % (int(now_ep[-2:]) + 1)
check(ep(n, "bbbb", n.at("21:00")) == nxt, "...and what was seen before counts (%s)" % nxt)
n.go(n.at("19:30", 1))
n.relist(names=[])
got = [e[2] for e in n.airings("Serial")]
check(not any(b.get("w") for c in CHANS for b in n.sched(c["id"]).data["blocks"] if b["e"] > n.now), "taken off: nothing is marked")
slots = [ep(n, "aaaa", n.at("20:00", 1)), ep(n, "bbbb", n.at("21:00", 1)), ep(n, "aaaa", n.at("22:00", 1))]
check(all(nxt <= e <= "S01E03" for e in slots),          # (S01E03: after the S01E02 on air as it was taken off)
      "...and its pinned slots go on from where the show is, %s (%s)" % (nxt, " ".join(slots)))
n.go(n.at("19:30", 2))
check(ep(n, "bbbb", n.at("21:00", 2)) == "S01E%02d" % (int(slots[1][-2:]) + 1), "...and then on as they air")

# ---- All shows, None and back keep the list; a try without watching changes no place
z = Rig(waiting.NONE, ["Serial"])
z0, marks0 = plans(z), dict(bookmarks._load()["shows"])
z.relist(waiting.ALL)
check(all(b.get("w") for c in CHANS for b in z.sched(c["id"]).data["blocks"] if b["s"] > z.now), "All shows: every show waits")
z.relist(waiting.LISTED)
w = set(b["w"] for c in CHANS for b in z.sched(c["id"]).data["blocks"] if b.get("w") and b["s"] > z.now)
check(w == {"tv:Serial"}, "Shows on my list again: only the list")
z.relist(waiting.NONE)
check(waiting.titles() == ["Serial"], "the list is kept")
later = dict((c, [e for e in v if e["s"] > z.now + 3600]) for c, v in plans(z).items())
check(later == dict((c, [e for e in v if e["s"] > z.now + 3600]) for c, v in z0.items()), "back to None: the plan as it was")
errs = [m for lv, m in LOG if lv == 3 or "failed" in m or "promos " in m]
check(not errs, "no errors in the log %s" % errs[:3])
shutil.rmtree(PROFILE, ignore_errors=True)
print("FAILED: %d" % bad if bad else "ALL PASS")
sys.exit(1 if bad else 0)
