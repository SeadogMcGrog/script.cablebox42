"""The guide must never crash while a channel is being planned (1.2.3 build 3).  Offline, no Kodi:

    python .claude/tools/guide_race_check.py [REPO]      (Windows, Git Bash, or inside the rig)

On the N2 (16 Dec 2026) flipping to the guide while the TV's background builder planned the Music
Videos channel raised IndexError in ChannelSchedule.block_at: ensure() had replaced data["blocks"]
and rebuilt the index (_bstarts) only at the end, so a reader on another thread used the old index
against the new, shorter list.  This puts a schedule in exactly that state - the index of a full
plan, the lists of a plan that was just reset or cut - and calls the readers the TV uses.  Each
must answer (None or a shorter result), not raise.  REPO: another checkout to test (default: this
one); with the 1.2.3 build 2 code it ends FAIL.  Ends PASS / FAIL."""
import os
import sys
import tempfile
import types

TMP = tempfile.mkdtemp()


class Dummy(object):
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return Dummy()

    def __getattr__(self, name):
        return Dummy()

    def __str__(self):
        return TMP

    __fspath__ = __str__


def stub(name, **kw):
    m = types.ModuleType(name)
    m.__getattr__ = lambda attr: Dummy()
    for k, v in kw.items():
        setattr(m, k, v)
    sys.modules[name] = m


class _Addon(Dummy):
    def getAddonInfo(self, key):
        return TMP if key in ("profile", "path") else "script.cablebox42"

    def getSetting(self, key):
        return ""

    def getLocalizedString(self, i):
        return ""


stub("xbmc", LOGINFO=1, LOGDEBUG=0, LOGERROR=4, LOGWARNING=2, log=lambda *a, **k: None,
     translatePath=lambda p: TMP)
stub("xbmcvfs", translatePath=lambda p: TMP, exists=lambda p: False)
stub("xbmcaddon", Addon=_Addon)
stub("xbmcgui")
REPO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "resources"))
from lib import scheduler  # noqa: E402

T0 = 1797400000.0


def full_plan():
    """Twenty half-hour programmes, each a show entry and a promo entry before the next one."""
    entries, blocks = [], []
    for k in range(20):
        s = T0 + k * 1800
        blocks.append({"s": s, "e": s + 1800, "t": "Show %d" % k, "k": "show"})
        entries.append({"s": s, "e": s + 1700, "k": "show", "t": "Show %d" % k, "p": "/tv/s%d.mkv" % k})
        entries.append({"s": s + 1700, "e": s + 1800, "k": "promo", "t": "Promo %d" % k, "pt": "Show %d" % (k + 1)})
    return entries, blocks


def schedule():
    s = scheduler.ChannelSchedule({"id": "race01", "type": "network", "name": "Race", "number": 16}, {})
    entries, blocks = full_plan()
    s.data.update(entries=entries, blocks=blocks, until=T0 + 20 * 1800)
    s._index()                       # the index of the full plan ...
    return s


STATES = [
    ("plan just reset (blocks=[], entries=[])", lambda d: d.update(entries=[], blocks=[])),
    ("plan cut to its first 5 programmes", lambda d: d.update(entries=d["entries"][:10], blocks=d["blocks"][:5])),
    ("plan reset, 2 programmes planned again", lambda d: d.update(entries=full_plan()[0][:4], blocks=full_plan()[1][:2])),
]
TIMES = [T0 + 60, T0 + 3 * 1800 + 60, T0 + 12 * 1800 + 60, T0 + 19 * 1800 + 1750]

fails = 0
for name, change in STATES:
    s = schedule()
    change(s.data)                   # ... and the lists of a plan in progress (no _index() yet)
    errors = []
    for ts in TIMES:
        calls = [("block_at", lambda: s.block_at(ts)), ("entry_at", lambda: s.entry_at(ts)),
                 ("blocks_between", lambda: s.blocks_between(ts - 3600, ts + 3 * 3600)),
                 ("next_block", lambda: s.next_block(ts)),
                 ("_prev_promo_title", lambda: s._prev_promo_title({"s": ts}, {"s": ts - 1800, "e": ts + 1800}))]
        for cname, call in calls:
            try:
                r = call()
                if cname == "block_at" and r is not None and not (r["s"] <= ts < r["e"]):
                    errors.append("%s(+%ds): a block that doesn't cover the time" % (cname, ts - T0))
            except Exception as exc:
                errors.append("%s(+%ds): %s: %s" % (cname, ts - T0, type(exc).__name__, exc))
    fails += bool(errors)
    print("%-46s %s" % (name, "PASS" if not errors else "FAIL"))
    for e in errors[:4]:
        print("   " + e)
print("PASS" if not fails else "FAIL")
sys.exit(1 if fails else 0)
