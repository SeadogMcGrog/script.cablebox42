"""A show must never air the same file again and again (1.2.3, brief item 4).  Offline, no Kodi:

    python .claude/tools/stuck_check.py            (Windows, Git Bash, or inside the rig)

Plans ten airings of a series straight from scheduler._next_episode / _bm_set, as the planner
does, for a series with a double-episode file (Kodi lists S01E02 and S01E03 as two episodes that
share one file) and one with plain files, and checks that every airing is the next file, never
the file that aired last.  Before the fix the double file aired forever: the bookmark was found
at the file's first row and the next row was the same file.  Ends PASS / FAIL."""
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
    """rows: (label, file) -> a series like library._series_from_show makes."""
    return {"key": "tv:Test Show", "title": "Test Show",
            "episodes": [{"path": "/tv/Test Show/%s" % f, "label": lb, "title": "Test Show", "sub": "", "dur": 1320}
                         for lb, f in rows]}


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
print("PASS" if not fails else "FAIL")
sys.exit(1 if fails else 0)
