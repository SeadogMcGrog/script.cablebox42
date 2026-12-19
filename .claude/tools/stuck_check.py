"""A show must never air the same file again and again (1.2.3, brief item 4).  Offline, no Kodi:

    python .claude/tools/stuck_check.py            (Windows, Git Bash, or inside the rig)

Plans ten airings of a series straight from scheduler._next_episode / _bm_set, as the planner
does, for a series with a double-episode file (Kodi lists S01E02 and S01E03 as two episodes that
share one file) and one with plain files, and checks that every airing is the next file, never
the file that aired last.  Before the fix the double file aired forever: the bookmark was found
at the file's first row and the next row was the same file.

Then the episode pickers (Start series over > One show, the planner's slot menu, "Continue from"):
a double-episode file is one line, 'S01E02-E03 Title', and picking any line airs that file next,
then the file after it.  Ends PASS / FAIL."""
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
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "resources"))
from lib import scheduler  # noqa: E402


def series(rows):
    """rows: (label, file[, title]) -> a series like library._series_from_show makes."""
    return {"key": "tv:Test Show", "title": "Test Show",
            "episodes": [{"path": "/tv/Test Show/%s" % r[1], "label": r[0], "title": "Test Show",
                          "sub": r[2] if len(r) > 2 else "", "dur": 1320} for r in rows]}


CASES = [
    ("plain files", series([("S01E01", "e1.mkv"), ("S01E02", "e2.mkv"), ("S01E03", "e3.mkv"), ("S01E04", "e4.mkv")]),
     ["e1.mkv", "e2.mkv", "e3.mkv", "e4.mkv"] * 3),
    ("double-episode file (S01E02 + S01E03 in one file)",
     series([("S01E01", "e1.mkv"), ("S01E02", "e23.mkv"), ("S01E03", "e23.mkv"), ("S01E04", "e4.mkv")]),
     ["e1.mkv", "e23.mkv", "e4.mkv"] * 4),
    ("double file first and last",
     series([("S01E01", "e12.mkv"), ("S01E02", "e12.mkv"), ("S01E03", "e3.mkv"), ("S01E04", "e45.mkv"), ("S01E05", "e45.mkv")]),
     ["e12.mkv", "e3.mkv", "e45.mkv"] * 4),
]

fails = 0
for name, ser, expect in CASES:
    s = scheduler.ChannelSchedule({"id": "stuck01", "type": "network", "name": "Stuck", "number": 3}, {})
    got = []
    for _i in range(len(expect)):
        ep = s._next_episode(ser, ser["key"])
        s._bm_set(ser["key"], ep["path"], ep.get("label"))
        got.append(os.path.basename(ep["path"]))
    ok = got == expect
    fails += not ok
    print("%-52s %s" % (name, "PASS" if ok else "FAIL"))
    if not ok:
        print("   aired:    %s\n   expected: %s" % (" ".join(got), " ".join(expect)))


def line(r):
    """manager.episode_text of a picker row."""
    return ("%s %s" % (r["label"], r["sub"])).strip()


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print("%-52s %s" % (name, "PASS" if ok else "FAIL"))
    if not ok and detail:
        print("   " + detail)


PICK = series([("S01E01", "e1.mkv", "Pilot"), ("S01E02", "e23.mkv", "The Storm (1)"),
               ("S01E03", "e23.mkv", "The Storm (2)"), ("S01E04", "e4.mkv", "Calm"),
               ("S01E05", "e56.mkv", "Reunion"), ("S01E06", "e56.mkv", "Reunion")])
eps = PICK["episodes"]
rows = scheduler.episode_rows(eps)
lines = [line(r) for r in rows]
want = ["S01E01 Pilot", "S01E02-E03 The Storm (1)", "S01E04 Calm", "S01E05-E06 Reunion"]
check("picker: one line per file", lines == want, "got %r" % lines)
check("picker: across seasons", scheduler.episode_span("S01E13", "S02E01") == "S01E13-S02E01")
# Continue from...: the bookmark is the file before the double one (and the double one itself)
for last, expect in (("e1.mkv", "S01E02-E03 The Storm (1)"), ("e23.mkv", "S01E04 Calm"),
                     ("e4.mkv", "S01E05-E06 Reunion")):
    nxt = scheduler.episode_after(eps, "/tv/Test Show/" + last)
    got = line(rows[scheduler.row_of(rows, nxt)])
    check("continue after %s: %s" % (last, expect), got == expect, "got %r" % got)
# the preselected line for 'Pick an episode' is the one that would air next
check("picker preselects the double file's line", scheduler.row_of(rows, 2) == 1)
# picking each line: that file airs next, then the file after it
order = [r["path"] for r in rows]
for n, r in enumerate(rows):
    s = scheduler.ChannelSchedule({"id": "pick01", "type": "network", "name": "Pick", "number": 4}, {})
    prev = scheduler.episode_before(eps, r["path"])
    if prev:
        s._bm_set(PICK["key"], prev, None)
    got = []
    for _i in range(3):
        ep = s._next_episode(PICK, PICK["key"])
        s._bm_set(PICK["key"], ep["path"], ep.get("label"))
        got.append(ep["path"])
    expect = [order[(n + k) % len(order)] for k in range(3)]
    check("pick %-30s airs it next" % lines[n][:30], got == expect,
          "aired %s" % " ".join(os.path.basename(p) for p in got))
print("PASS" if not fails else "FAIL")
sys.exit(1 if fails else 0)
