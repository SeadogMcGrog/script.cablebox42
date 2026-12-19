"""The AV1 gate end to end, offline (Kodi's modules stubbed, real files):

    python .claude/tools/av1_gate_check.py [MEDIA_DIR]

MEDIA_DIR (default G:/CableBox42/rig/av1) holds two real AV1 commercials from the N2
(vboy-av1.webm: AV1 + Opus in WebM, lucky-av1.mp4: AV1 in MP4) and one H.264 clip
(ad-h264.mp4).  Checks, for av1_mode Automatic on the N2's driver list
(fixtures/vcodec_profile-n2.txt), Automatic with no driver list, Always skip and
Always play: library.av1_blocked() and its log line (once), library.filler_pool
(commercials, bumps), promos.extras_promos (a show's Extras promos) and
library.extras_programme (the Behind the scenes channel).  Then a clip replaced under the
same name (Durations.check): an "av1" from a 1.2.3 cache, a changed length, an untouched file
that must not be read again, and another process saving its old cache over the new one."""
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
MEDIA = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "G:/CableBox42/rig/av1")
TMP = tempfile.mkdtemp(prefix="cb42av1_")
SETTINGS = {}
LOG = []
PROPS = {}


class Dummy(object):
    def __call__(self, *a, **k):
        return Dummy()

    def __getattr__(self, name):
        return Dummy()


def stub(name, **kw):
    m = types.ModuleType(name)
    m.__getattr__ = lambda attr: Dummy()
    for k, v in kw.items():
        setattr(m, k, v)
    sys.modules[name] = m


class _Addon(Dummy):
    def __init__(self, *a):
        pass

    def getAddonInfo(self, key):
        return TMP if key in ("profile", "path") else "script.cablebox42"

    def getSetting(self, key):
        return SETTINGS.get(key, "")

    def getLocalizedString(self, i):
        return ""


class _File(object):
    def __init__(self, path, mode="r"):
        self.f = open(path, "rb")

    def size(self):
        here = self.f.tell()
        self.f.seek(0, 2)
        n = self.f.tell()
        self.f.seek(here)
        return n

    def seek(self, pos, whence=0):
        return self.f.seek(pos, whence)

    def readBytes(self, n):
        return self.f.read(n)

    def close(self):
        self.f.close()


def _listdir(path):
    p = path.rstrip("/\\")
    names = sorted(os.listdir(p))
    return ([n for n in names if os.path.isdir(os.path.join(p, n))],
            [n for n in names if os.path.isfile(os.path.join(p, n))])


class _Window(object):
    def __init__(self, *a):
        pass

    def getProperty(self, k):
        return PROPS.get(k, "")

    def setProperty(self, k, v):
        PROPS[k] = v

    def clearProperty(self, k):
        PROPS.pop(k, None)


class _Stat(object):
    def __init__(self, path):
        self.s = os.stat(path)

    def st_mtime(self):
        return int(self.s.st_mtime)

    def st_size(self):
        return self.s.st_size


stub("xbmc", LOGINFO=1, LOGDEBUG=0, LOGERROR=4, LOGWARNING=2, log=lambda msg, *a, **k: LOG.append(msg),
     translatePath=lambda p: TMP, getCondVisibility=lambda c: False)
stub("xbmcvfs", translatePath=lambda p: TMP, exists=lambda p: os.path.exists(p), File=_File, listdir=_listdir, Stat=_Stat)
stub("xbmcaddon", Addon=_Addon)
stub("xbmcgui", Window=_Window)
sys.path.insert(0, os.path.join(REPO, "resources"))
from lib import library, promos  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""))
    if not ok:
        fails.append(name)


# media: commercials folder, a show's Extras folder, a film's Extras folder
ads = os.path.join(TMP, "ads")
show = os.path.join(TMP, "Show")
film = os.path.join(TMP, "Film (2001)")
for d in (ads, os.path.join(show, "Extras"), os.path.join(film, "Extras")):
    os.makedirs(d)
names = {"vboy-av1.webm": "av1", "lucky-av1.mp4": "av1", "ad-h264.mp4": "h264"}
for n in names:
    shutil.copy(os.path.join(MEDIA, n), os.path.join(ads, n))
shutil.copy(os.path.join(MEDIA, "lucky-av1.mp4"), os.path.join(show, "Extras", "Promo AV1.mp4"))
shutil.copy(os.path.join(MEDIA, "ad-h264.mp4"), os.path.join(show, "Extras", "Promo H264.mp4"))
shutil.copy(os.path.join(MEDIA, "lucky-av1.mp4"), os.path.join(film, "Extras", "Behind the Scenes AV1.mp4"))
shutil.copy(os.path.join(MEDIA, "ad-h264.mp4"), os.path.join(film, "Extras", "Behind the Scenes H264.mp4"))
ads_dir = ads.replace("\\", "/") + "/"
fx = film.replace("\\", "/") + "/Extras/"

for n, want in names.items():
    got = library.durations().codec(ads_dir + n)
    check("codec of %s" % n, got == want, got)

# the Behind the scenes channel reads extras.json (written by the service's extras pass)
library._extras_movies = lambda: {film: [{"title": "Film", "year": 2001}]}
json.dump({"folders": {film: {"extras": fx, "files": ["Behind the Scenes AV1.mp4", "Behind the Scenes H264.mp4"]}}},
          open(library.EXTRAS_FILE, "w"))
for n in ("Behind the Scenes AV1.mp4", "Behind the Scenes H264.mp4"):
    library.durations().data[fx + n] = 300.0      # long enough to air (short clips never do)
library.durations().save()
promos.info = lambda path, title="": {"root": show.replace("\\", "/") + "/"}


def run(label, mode, profile, want_blocked):
    SETTINGS["av1_mode"] = str(mode)
    library._AV1_AUTO = None
    library._AV1_CHECKED[0] = 0.0
    library.VCODEC_PROFILE = profile
    library._POOL_CACHE.clear()
    library._AIR_CACHE.clear()
    promos._CACHE.clear()
    blocked = library.av1_blocked()
    check("%s: av1_blocked() = %s" % (label, want_blocked), blocked == want_blocked)
    pool = [os.path.basename(c["path"]) for c in library.filler_pool(ads_dir)]
    want = ["ad-h264.mp4"] if want_blocked else sorted(names)
    check("%s: commercials pool" % label, sorted(pool) == sorted(want), ", ".join(sorted(pool)))
    ex = [os.path.basename(c["path"]) for c in promos.extras_promos("x", "Show")]
    want = ["Promo H264.mp4"] if want_blocked else ["Promo AV1.mp4", "Promo H264.mp4"]
    check("%s: Extras promos" % label, sorted(ex) == want, ", ".join(sorted(ex)))
    if want_blocked:                       # the service's extras pass reads the codecs (codecs.json)
        library.durations().codec(fx + "Behind the Scenes AV1.mp4")
        library.durations().save()
    segs = [os.path.basename(s["path"]) for f in library.extras_programme(True) for s in f["segs"]]
    want = ["Behind the Scenes H264.mp4"] if want_blocked else ["Behind the Scenes AV1.mp4", "Behind the Scenes H264.mp4"]
    check("%s: Behind the scenes channel" % label, sorted(segs) == want, ", ".join(sorted(segs)))


n2 = os.path.join(HERE, "fixtures", "vcodec_profile-n2.txt")
run("Automatic, N2 driver list", 0, n2, True)
LOG_N2 = [m for m in LOG if "AV1 videos:" in m]
for _ in range(5):
    library.av1_blocked()
library._AV1_NOTED[0] = None               # another CableBox process (the TV, a menu) on the same Kodi
library._AV1_CHECKED[0] = 0.0
library.av1_blocked()
check("logged once a Kodi session, also from another process",
      len([m for m in LOG if "AV1 videos:" in m]) == 1, LOG_N2[0] if LOG_N2 else "no line")
run("Automatic, no driver list (PC, rig)", 0, os.path.join(TMP, "no-such-file"), False)
run("Always skip", 1, os.path.join(TMP, "no-such-file"), True)
run("Always play", 2, n2, False)

# ------------------------------------------------ a clip replaced under the same name
intros = os.path.join(TMP, "intros")
os.makedirs(intros)
clip, idir = os.path.join(intros, "Intro.mp4"), intros.replace("\\", "/") + "/"
key = idir + "Intro.mp4"
probes = []
for fn in ("duration", "video_codec"):
    def counted(path, _f=getattr(library.probe, fn), _n=fn):
        probes.append((_n, os.path.basename(path)))
        return _f(path)
    setattr(library.probe, fn, counted)


def put(name, when):
    shutil.copy(os.path.join(MEDIA, name), clip)
    os.utime(clip, (when, when))


def process():
    """A CableBox process that starts now: its caches come from the files."""
    library._POOL_CACHE.clear()
    library.DURATIONS = None
    del probes[:]


def report():
    return tuple(len(x) for x in library.filler_report(idir))        # ok, unreadable, too long, AV1


SETTINGS["av1_mode"] = "1"
library._AV1_CHECKED[0] = 0.0
d_av1 = library.probe.duration(os.path.join(MEDIA, "lucky-av1.mp4"))
d_264 = library.probe.duration(os.path.join(MEDIA, "ad-h264.mp4"))
put("ad-h264.mp4", 1700000000)
json.dump({key: "av1"}, open(library.CODECS_FILE, "w"))              # as 1.2.3 saved it for the AV1 file before
json.dump({key: 21.46}, open(library.DURATIONS_FILE, "w"))
process()
check("1.2.3 cache says av1, the file is H.264 now: usable", report() == (1, 0, 0, 0), str(report()))
process()
check("untouched: not read again", report() == (1, 0, 0, 0) and not probes, str(probes))
old = library.Durations()                                            # another process, with this cache in memory
put("lucky-av1.mp4", 1700000100)
process()
check("replaced by an AV1 file: skipped", report() == (0, 0, 0, 1), str(report()))
check("its length is read again", abs(library.durations().get(key) - d_av1) < 0.1 and abs(d_av1 - d_264) > 0.1,
      "%.2f, was %.2f" % (library.durations().get(key), d_264))
old.dirty = old.codecs_dirty = True
old.save()                                                           # the old values land in the files again
process()
check("another process saved its old cache: noticed", report() == (0, 0, 0, 1), str(report()))
put("ad-h264.mp4", 1700000100)                                       # same date, another size
process()
check("same date, other size: noticed", [os.path.basename(c["path"]) for c in library.filler_pool(idir)] == ["Intro.mp4"])
os.utime(clip, (1700000200, 1700000200))
process()
check("same size, other date: read again", report() == (1, 0, 0, 0) and len(probes) == 2, str(probes))
for m in LOG:
    if "AV1 videos:" in m:
        print("      log: %s" % m)
shutil.rmtree(TMP, ignore_errors=True)
print("FAIL: %s" % "; ".join(fails) if fails else "PASS")
sys.exit(1 if fails else 0)
