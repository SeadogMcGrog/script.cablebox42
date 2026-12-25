"""Logins, stream keys and IPTV logins in log lines and labels, offline (any Python):
    python .claude/tools/mask_check.py
A table of paths through kodiutil.no_login() / shown_name(), log() itself, the labels in the menus that
show a folder, and the count in the channel editor's What's on this channel."""
import os
import random
import re
import sys
import types
from urllib.parse import quote

for name in ("xbmc", "xbmcgui", "xbmcvfs", "xbmcaddon"):
    sys.modules[name] = types.ModuleType(name)


class _Any(object):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: ""


LOG = []
sys.modules["xbmc"].Player = sys.modules["xbmc"].Monitor = _Any
sys.modules["xbmc"].LOGDEBUG, sys.modules["xbmc"].LOGINFO, sys.modules["xbmc"].LOGERROR = 0, 1, 3
sys.modules["xbmc"].LOGWARNING = 2
sys.modules["xbmc"].log = lambda msg, level=0: LOG.append(msg)
sys.modules["xbmcgui"].WindowXML = sys.modules["xbmcgui"].WindowXMLDialog = _Any
sys.modules["xbmcgui"].Dialog = sys.modules["xbmcgui"].DialogProgress = sys.modules["xbmcgui"].ListItem = _Any
sys.modules["xbmcaddon"].Addon = _Any
sys.modules["xbmcvfs"].translatePath = lambda p: p
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from resources.lib import kodiutil as K  # noqa: E402

FAILED = []


def check(what, got, want):
    if got != want:
        FAILED.append(what)
        print("FAIL %s\n     got  %s\n     want %s" % (what, got, want))


E = lambda s: quote(s, safe="")                  # as Kodi wraps a path in image://, zip:// ...
SMB = "smb://bob:hunter2@nas/tv/a.mkv"
SAME = None                                       # stays as it is

TABLE = [
    # -- logins in network paths
    (SMB, "smb://***@nas/tv/a.mkv"),
    ("smb://WORKGROUP;bob:hunter2@nas/tv/a.mkv", "smb://***@nas/tv/a.mkv"),
    ("smb://bob@nas/tv/a.mkv", "smb://***@nas/tv/a.mkv"),
    ("smb://bob:hun%40ter2@nas/tv/a.mkv", "smb://***@nas/tv/a.mkv"),
    ("smb://bob:hun%2Fter2@nas/tv/a.mkv", "smb://***@nas/tv/a.mkv"),
    ("smb://bob:hun@ter2@nas/tv/a.mkv", "smb://***@nas/tv/a.mkv"),
    ("nfs://bob:hunter2@nas/export/a.mkv", "nfs://***@nas/export/a.mkv"),
    ("ftp://bob:hunter2@nas:2121/ads/", "ftp://***@nas:2121/ads/"),
    ("ftp://bob:hunter2@nas", "ftp://***@nas"),
    ("sftp://bob:hunter2@[fe80::1]/a.mkv", "sftp://***@[fe80::1]/a.mkv"),
    ("davs://bob:hunter2@cloud.example/tv/a.mkv", "davs://***@cloud.example/tv/a.mkv"),
    ("davs://bob:hunter2@cloud.example/a.mkv?token=hunter2", "davs://***@cloud.example/a.mkv?***"),
    ("davs://bob:hunter2@cloud.example/a.mkv?sig=x@hunter2", "davs://***@cloud.example/a.mkv?***"),
    ("dav://cloud.example/a.mkv|Authorization=hunter2", "dav://cloud.example/a.mkv|***"),
    ("davs://bob:hun?ter2@cloud.example/a.mkv", "davs://***"),
    # -- an unencoded "/" in the password
    ("smb://bob:hun/ter2@nas/x", "smb://***@nas/x"),
    ("smb://bob:12/34hunter2@nas/x", "smb://***@nas/x"),
    ("smb://bob:hun/ter2@nas", "smb://***@nas"),
    ("smb://bob:hun/t/er2@nas/", "smb://***@nas/"),
    ("smb://bob:hun@t/er2@nas/x", "smb://***@nas/x"),
    ("smb://bob:hun/ter2@nas/tv/a@b.mkv", "smb://***@b.mkv"),
    ("smb://bob:hun://ter2@nas/x", "smb://***@nas/x"),
    ("http://bob:hun/ter2@h/a.mkv", "http://***"),
    ("davs://bob:hun/ter2@h/a.mkv", "davs://***@h/a.mkv"),
    # -- an "@" that isn't a login's
    ("smb://nas/tv/a@b.mkv", SAME),
    ("smb://nas/tv@home/a.mkv", SAME),
    ("smb://nas:445/tv/a@b.mkv", SAME),
    ("nfs://192.168.1.2/export/M@SH/S01E01.mkv", SAME),
    ("smb://[fe80::1]/tv/a@b.mkv", SAME),
    ("smb://bob:hunter2@nas/tv/a@b.mkv", "smb://***@nas/tv/a@b.mkv"),
    ("smb://bob:hunter2@nas/TV @ Night/a.mkv", "smb://***@nas/TV @ Night/a.mkv"),
    ("udp://@239.0.0.1:1234", SAME),
    # -- streams: nothing after the host
    ("http://h/live/bob/hunter2/123.ts", "http://h/***"),
    ("http://h:8080/live/bob/hunter2/123.ts", "http://h:8080/***"),
    ("http://h:8080/live/bob@mail.example/hunter2/1.ts", "http://***"),
    ("http://h/live/bob@mail.example/hunter2/1.ts", "http://h/***"),
    ("http://h/get.php?username=bob&password=hunter2", "http://h/***"),
    ("https://h/My Movies/a b.mkv?api_key=hunter2", "https://h/***"),
    ("https://bob:hunter2@h/video.mkv", "https://***@h/***"),
    ("https://h?api_key=hunter2", "https://h?***"),
    ("https://h?user=bob&pass=x@hunter2", "https://h?***"),
    ("http://h/a.m3u8|User-Agent=x&Authorization=Basic hunter2", "http://h/***"),
    ("http://h|Authorization=Basic hunter2", "http://h|***"),
    ("rtmp://h/app/hunter2", "rtmp://h/***"),
    ("rtmps://bob:hunter2@h/app/x", "rtmps://***@h/***"),
    ("rtsp://bob:hunter2@cam:554/stream1", "rtsp://***@cam:554/***"),
    ("HTTPS://H/live/bob/hunter2", "HTTPS://H/***"),
    ("http://h/", SAME),
    ("http://h", SAME),
    ("plugin://plugin.video.x/play/?id=1&token=hunter2", "plugin://plugin.video.x/play/?***"),
    ("plugin://plugin.video.x/play/42", SAME),
    ("plugin://plugin.video.x/?url=%s&token=hunter2" % E(SMB), "plugin://plugin.video.x/?***"),
    ("plugin://plugin.video.x/play/%s/" % E(SMB), "plugin://plugin.video.x/play/smb%3A%2F%2F***%40nas%2Ftv%2Fa.mkv/"),
    ("plugin://plugin.video.x/%s?t=hunter2" % E(SMB),
     "plugin://plugin.video.x/smb%3A%2F%2F***%40nas%2Ftv%2Fa.mkv?***"),
    # -- one path wrapped in another
    ("image://%s/" % E("smb://bob:hunter2@nas/tv/a.jpg"), "image://smb%3A%2F%2F***%40nas%2Ftv%2Fa.jpg/"),
    ("image://%s/" % E("smb://nas/tv/a@b.jpg"), SAME),
    ("image://video@%s/" % E(SMB), "image://video@smb%3A%2F%2F***%40nas%2Ftv%2Fa.mkv/"),
    ("image://%s/" % E("http://h/p.jpg?api_key=hunter2"), "image://http%3A%2F%2Fh%2F***"),
    ("image://%s/" % quote("smb://bob:hunter2@nas/a.jpg", safe="/"), "image://smb%3A//***%40nas/a.jpg/"),
    ("bluray://%s/BDMV" % E("udf://%s/" % E("smb://bob:hunter2@nas/a.iso")),
     "bluray://udf%3A%2F%2Fsmb%253A%252F%252F***%2540nas%252Fa.iso%2F/BDMV"),
    ("zip://%s/a.mkv" % E("ftp://bob:hun/ter2@nas/a.zip"), "zip://ftp%3A%2F%2F***%40nas%2Fa.zip/a.mkv"),
    ("multipath://%s/%s/" % (E("smb://bob:hunter2@nas/a/"), E("nfs://nas/b/")),
     "multipath://smb%3A%2F%2F***%40nas%2Fa%2F/nfs%3A%2F%2Fnas%2Fb%2F/"),
    ("stack://smb://bob:hunter2@nas/a1.avi , smb://bob:hunter2@nas/a2.avi",
     "stack://smb://***@nas/a1.avi , smb://***@nas/a2.avi"),
    # -- two in one line, and text around them
    ("Kodi plays %s as %s" % (SMB, SMB), "Kodi plays smb://***@nas/tv/a.mkv as smb://***@nas/tv/a.mkv"),
    ("Kodi plays smb://bob:hunter2@nas/a.strm as https://h/v?api_key=hunter2",
     "Kodi plays smb://***@nas/a.strm as https://h/***"),
    ("Kodi plays smb://nas/tv/a.mkv as smb://bob:hunter2@nas/b.mkv",
     "Kodi plays smb://nas/tv/a.mkv as smb://***@nas/b.mkv"),
    ("Kodi plays http://h/live/bob/hunter2/1.ts as smb://bob:hunter2@nas/b.mkv",
     "Kodi plays http://h/*** smb://***@nas/b.mkv"),
    ("http://h/x?u=smb://nas/a&key=hunter2", "http://h/***"),
    ("Source {'type': 'folder', 'path': 'smb://bob:hunter2@nas/'} failed: x",
     "Source {'type': 'folder', 'path': 'smb://***@nas/'} failed: x"),
    ("first %s\nsecond http://h/live/bob/hunter2\nthird" % SMB,
     "first smb://***@nas/tv/a.mkv\nsecond http://h/***\nthird"),
    # -- plain paths and titles
    ("/var/media/Elements/TV/Who's Line? @ Night/S01E01.mkv", SAME),
    ("C:\\TV\\bob@home\\What's Up, Doc?.mkv", SAME),
    ("\\\\nas\\tv\\a@b.mkv", SAME),
    ("smb://nas/tv/Where in the World?/What? @ Home.mkv", SAME),
    ("/storage/a%20b%40c.mkv", SAME),
    ("special://profile/playlists/video/x.xsp", SAME),
    ("videodb://movies/titles/12", SAME),
    ("Tuned to channel 5: Who? What? @ 20:00 | 50% // ok", SAME),
    ("", SAME),
    (None, SAME),
]

for path, want in TABLE:
    want = path if want is SAME else want
    got = K.no_login(path)
    check(repr(path), got, want)
    check("twice: %r" % path, K.no_login(got), got)
    if got and "hunter2" in got or got and re.search(r"ter2|bob:", got):
        check("no secret: %r" % path, got, "(without it)")
    if got != path and "\n" not in path:         # a path masked by the caller keeps the rest of its line
        check("kept: %r" % path, K.no_login("%s | did: off" % got), "%s | did: off" % got)

# random logins, encoded or not, in every kind of address: no piece of them may be left
rnd = random.Random(42)
CHARS = "abcXYZ019/@:?#|&=%+;,!$ ~"
for n in range(20000):
    user = "USR" + "".join(rnd.choice("abc019._-") for _i in range(rnd.randint(0, 4)))
    pw = "PW" + "".join(rnd.choice(CHARS) for _i in range(rnd.randint(0, 8))) + "WP"
    scheme = rnd.choice(["smb", "ftp", "sftp", "nfs", "dav", "davs", "http", "https", "rtsp"])
    p = "%s://%s:%s@nas.lan%s/tv/%s" % (scheme, user, E(pw) if rnd.random() < .4 else pw,
                                        rnd.choice(["", ":445"]), rnd.choice(["a.mkv", "a@b.mkv", "x/", "a b.mp4"]))
    if scheme in ("smb", "ftp") and rnd.random() < .4:
        p = rnd.choice(["image://%s/", "zip://%s/x.mkv"]) % E(p)
    line = rnd.choice(["%s", "Missing file, skipped: %s", "Kodi plays %s as /tmp/x.mkv", "Queued %s dropped: why"]) % p
    got = K.no_login(line)
    if "USR" in got or "PW" in got or "WP" in got:
        FAILED.append(line)
        print("FAIL random %r -> %r" % (line, got))
        if len(FAILED) > 12:
            break

# names on the screen
for path, want in [
        ("ftp://bob:hunter2@nas/", "nas"), ("ftp://bob:hun/ter2@nas/", "nas"), ("smb://bob:hunter2@nas/Ads/", "Ads"),
        ("smb://nas/stations/ABC @ Nite/", "ABC @ Nite"), ("smb://nas/a@b.mkv", "a@b.mkv"),
        ("http://h/live/bob/hunter2", "http://h/***"), ("http://h/", "h"), ("https://h/a.mkv?api_key=hunter2", "https://h/***"),
        ("/storage/videos/Ads/", "Ads"), ("C:\\Ads\\Old\\", "Old"), ("/", "/"), ("", ""), (None, ""),
        ("special://profile/", "profile"), ("davs://h/a.mkv?t=hunter2", "a.mkv?***")]:
    check("name of %r" % path, K.shown_name(path), want)

# log() and the one direct xbmc.log call
K.log("Kodi plays %s as https://h/v?api_key=hunter2" % SMB, 1)
K.log_err("Missing file, skipped: http://h/live/bob/hunter2/1.ts")
addon_path, K.ADDON_PATH = K.ADDON_PATH, "smb://bob:hunter2@nas/addons"
K._load_ids()
K.ADDON_PATH = addon_path
check("log() lines", len(LOG), 3)
check("log() secrets", [x for x in LOG if "hunter2" in x or "bob" in x], [])
src = open(os.path.join(os.path.dirname(K.__file__), "kodiutil.py"), encoding="utf-8").read()
check("direct xbmc.log calls that mask", len(re.findall(r"xbmc\.log\(no_login\(", src)), len(re.findall(r"xbmc\.log\(", src)))
for f in sorted(os.listdir(os.path.dirname(K.__file__))):
    if f.endswith(".py") and f != "kodiutil.py":
        text = open(os.path.join(os.path.dirname(K.__file__), f), encoding="utf-8").read()
        check("xbmc.log outside kodiutil: %s" % f, re.findall(r"\bxbmc\.log\(|\bprint\(", text), [])

# ---------------------------------------------------------------- the screens
# Every menu that shows a folder or a file, opened with a login (or a key) in every path: all text
# handed to Kodi's dialogs is kept, and no piece of a secret may be in it.  No path may change.
SHOWN = []


def _keep(x):
    if isinstance(x, str):
        SHOWN.append(x)
    elif isinstance(x, (list, tuple)):
        for y in x:
            _keep(y)
    elif isinstance(x, dict):
        _keep(list(x.values()))
    elif isinstance(x, Item):
        _keep([x.label, x.label2])


class Item(object):
    def __init__(self, label="", label2="", **k):
        self.label, self.label2 = label, label2

    def __getattr__(self, name):
        return lambda *a, **k: ""


class Dialog(object):
    """Records what it is asked to show; every answer is Back, unless one is queued in ANSWERS."""
    ANSWERS = []

    def __getattr__(self, name):
        def call(*a, **k):
            if name != "browse":             # Kodi's own file browser gets the real path
                _keep(a)
                _keep(k)
            if self.ANSWERS and self.ANSWERS[0][0] == name:
                return self.ANSWERS.pop(0)[1]
            return {"select": -1, "yesno": False, "yesnocustom": -1, "contextmenu": -1}.get(name, "")
        return call


class Window(object):
    """The planner's window: its properties are what the grid shows."""
    def __init__(self, *a, **k):
        pass

    def setProperty(self, key, value):
        _keep(value)

    def __getattr__(self, name):
        return lambda *a, **k: ""


import json  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

xg, vfs = sys.modules["xbmcgui"], sys.modules["xbmcvfs"]
xg.Dialog, xg.ListItem, xg.Window = Dialog, Item, Window
xg.WindowXML = xg.WindowXMLDialog = Window
vfs.exists = lambda p: True
vfs.mkdirs = vfs.delete = lambda p: True
RENAMED = []
vfs.rename = lambda a, b: RENAMED.append((a, b)) or True
vfs.listdir = lambda p: (["Keystone", "Old One"], []) if p.rstrip("/").endswith("st") else (
    ["bumps", "ids", "commercials", "intros"], ["logo.png", "clip1.mkv", "clip2.mkv"]) if "Keystone" in p else (
    [], ["clip1.mkv", "clip2.mkv"])
PROFILE = tempfile.mkdtemp(prefix="cbmask")
from resources.lib import (channels as C, finder, library, manager as M, music, planner, scheduler,  # noqa: E402
                           specials_editor, stations)

K.PROFILE = PROFILE
K.CHANNELS_FILE = C.CHANNELS_FILE = os.path.join(PROFILE, "channels.json")
scheduler.SKIPPED_FILE = os.path.join(PROFILE, "skipped.json")
for url in ("smb://bob:hunter2@nas/%s", "smb://bob:hun/ter2@nas/%s", "ftp://bob:hunter2@nas/%s",
            "http://h/live/bob/hunter2/%s", "https://h/v/%s?api_key=hunter2", "davs://bob:hunter2@h/%s"):
    top = url % "" if "?" not in url else url % "x"
    SETTINGS = {"stations_folder": url.split("?")[0] % "st", "commercials_path": top, "bumps_path": top}
    K.setting = lambda key, default="": SETTINGS.get(key, default)
    src = [{"type": "folder", "path": top, "mode": "sequential"}, {"type": "playlist", "path": url % "p.xsp"},
           {"type": "musicvideos", "paths": [top, url % "mv/"]}, {"type": "mfolder", "path": top},
           {"type": "mplaylist", "path": url % "m.xsp"}, {"type": "unknown", "path": top}]
    ch = dict(C.new_channel(5, "Keystone", "network"), id="keys0005", number=5,
              name="Keystone", type="network", callsign="KEY", sources=src, dayparts=[], offair=[
                  {"start": "02:00", "end": "06:00", "days": "all"}], commercials=True, bumps=True, commercials_path=top,
              bumps_path=top, ids_path=top, intro_path=top, signoff_path=top, signoff_mode="folder", signon_path=top,
              logo=url % "logo.png", slot=30, brand_blocks=[{"name": "Keystone", "start": "06:00", "end": "09:00",
                                                            "logo_path": url % "b.png"}],
              slots=[{"id": "a1", "label": "Folder (shows): %s" % top, "start": "20:00", "minutes": 30, "days": "all",
                      "sources": src[:1]}])
    before = json.dumps(ch, sort_keys=True)
    chans = [ch]
    C.load = lambda: chans
    C.save = lambda *a, **k: None
    library.filler_report = lambda p: ([30.0], [url % "bad.xyz"], [700.0], [url % "av1.mkv"])
    library.bad_files = lambda: [(url % "gone.mkv", time.time(), "x")]
    library.av1_blocked = lambda: False
    library.musicvideos_report = lambda s: {"airs": [], "skipped": [], "unreadable": [], "waiting": 0, "total": 3, "lib": 1,
                                            "folders": [top, url % "mv/"]}
    with open(scheduler.SKIPPED_FILE, "w", encoding="utf-8") as f:
        json.dump({"episodes": [[url % "s.mkv", "Show", "", 90]]}, f)
    stations.clear_cache()
    SHOWN[:] = []
    seen = {}

    def screen(name, fn, *a):
        n = len(SHOWN)
        Dialog.ANSWERS[:] = []
        out = fn(*a)
        _keep(out)
        seen[name] = len(SHOWN) - n

    for s in src:
        screen("source " + s["type"], M.describe_source, s)
        screen("reason " + s["type"], finder.reason, s, "x", {}, {})
        screen("planner source " + s["type"], planner.source_label, s)
    screen("editor", M._editor_rows, ch, chans)
    screen("editor groups", M._group_rows, ch, chans)
    screen("programming", M.edit_sources, src, "Keystone")
    screen("off-air", M.edit_offair, ch)
    screen("station folder", M.station_folder, ch, chans)
    screen("station folder: none yet", M.station_folder, dict(ch, name="Nowhere", callsign="NOW"), chans)
    screen("lineup summary", M.setup_summary, chans)
    screen("station folders report", M.make_station_folders)
    screen("logo", M._logo_label, ch)
    screen("video check", M.check_fillers)
    screen("skipped episodes", M.check_skipped)
    screen("music videos", M.check_musicvideos, dict(ch, type="musicvideos"))
    screen("music video line", M._mv_line, {"number": 9, "name": "Boombox", "_survey": {
        "lib": 1, "extra": 2, "total": 3, "folders": [top, url % "mv/"]}})
    screen("episode without a name", M.episode_text, {"path": url % "e.mkv"})
    for answer in ([30.0], []):
        library.filler_report = lambda p, a=answer: (a, [], [], [])
        Dialog.ANSWERS[:] = []
        n = len(SHOWN)
        Dialog.ANSWERS[:] = [("select", 1), ("browse", top)]
        check("picked intro folder: the path itself", M.pick_intro_folder("Intros", top, "None"), top)
        seen["intro picker %d" % len(answer)] = len(SHOWN) - n
    screen("special's block", specials_editor.edit_block, {"specials": []}, {"id": "s", "name": "S", "blocks": []},
           {"ch": "keys0005", "start": "18:00", "end": "20:00", "sources": src[:1], "order": "first", "intro_path": top}, chans)
    screen("planner pin", planner.pin_name, ch["slots"][0])
    win = planner.Planner()
    win.ch, win.top, win.row, win.col, win.week = ch, 20 * 2, 20 * 2, 0, 0
    screen("songs", music.describe_source, src[3])
    lib_title = library._resolve_folder
    pool = {"series": [], "singles": []}
    library._file_item = lambda p, show="": {"path": p, "title": "x", "sub": "", "label": "", "dur": 60.0}
    library._walk_checked = lambda p: [p + "a.mkv"]
    lib_title(src[0], pool)
    if "/live/" not in url:              # a web folder's own name is its programme's title (a server that
        #                                  lists its files, not an IPTV link): kept, http://nas/shows/Old Show/
        screen("folder played in order: its title", lambda: pool["series"][0]["title"])
    empty = sorted(k for k, n in seen.items() if not n)
    check("%s: every screen was looked at" % url, empty, [])
    leaks = sorted(set(x for x in SHOWN if re.search(r"hunter2|ter2|bob|/hun", x)))
    check("%s: no secret on any screen (%d texts)" % (url, len(SHOWN)), leaks, [])
    check("%s: no path changed" % url, json.dumps(ch, sort_keys=True), before)

# names taken from a path: a web address's key is no part of them, a "?" in a file name is
from resources.lib import titles as T  # noqa: E402
for path, want in (
        ("http://h/tv/The.Show.S01E02.mkv?api_key=hunter2", "The.Show.S01E02.mkv"),
        ("http://h/a.mkv|Authorization=Basic aHVu/dGVyMg==", "a.mkv"),
        ("https://h/a.mkv?u=me@x/hunter2", "a.mkv"),
        ("davs://bob:hun?ter2@h/v/a.mkv?t=1", "a.mkv"),
        ("plugin://plugin.video.x/play?key=hunter2", "play"),
        ("http://nas/shows/Old Show/", "Old Show"),
        ("smb://nas/tv/What's Up?.mkv", "What's Up?.mkv"),
        ("nfs://nas/a|b.mkv", "a|b.mkv"),
        ("C:\\tv\\a@b.mkv", "a@b.mkv"),
        ("", "")):
    check("name of %s" % path, T.basename(path), want)
check("title of a web file", T.file_title("http://h/tv/The.Fugitive.1993.1080p.mkv?api_key=a.b.c"), "The Fugitive (1993)")
check("song of a web file", music.from_filename("http://h/m/03 - Abba - Waterloo.mp3?api_key=a.b"), ("Abba", "Waterloo"))

# a renamed channel's station folder: the real name is renamed, whatever is shown
SETTINGS = {"stations_folder": "smb://bob:hunter2@nas/st"}
real = stations.channel_folder
stations.channel_folder = lambda c: ""
Dialog.ANSWERS[:] = [("yesno", True)]
SHOWN[:] = []
vfs.exists = lambda p: False
M._folder_follows({"name": "New", "id": "x"}, "smb://bob:hunter2@nas/st/Old @ Nite/")
stations.channel_folder = real
check("rename uses the real folder", RENAMED, [("smb://bob:hunter2@nas/st/Old @ Nite/", "smb://bob:hunter2@nas/st/New/")])
check("rename question", [x for x in SHOWN if "hunter2" in x], [])

# ---------------------------------------------------------------- What's on this channel: "%d more shows..."
def elsewhere(sources, home, excluded=(), never=()):
    """What whats_on() says about shows airing on their own home channels (None: nothing said)."""
    pool = {"series": [{"title": t, "episodes": []} for t in sources], "singles": []}
    library.resolve = lambda srcs: pool
    library.share = lambda srcs, *a: pool if srcs else {"series": [], "singles": []}
    library.never_titles = lambda: list(never)
    M.assign.compute = lambda chs, **k: {"mode": 1}
    M.assign.allowed_fn = lambda a, cid: (lambda t, single: t in set(x.lower() for x in home))
    M._ = lambda text: text
    told = []
    M.D.__class__.notification = lambda self, head, text, **k: told.append(text)
    M.whats_on({"id": "keys0005", "name": "Keystone", "sources": [{"type": "alltv"}], "exclude": list(excluded)})
    del M.D.__class__.notification
    return int(told[0].split()[0]) if told else None


SHOWS = ["Show %d" % i for i in range(12)]
OTHERS = ["Unrelated %d" % i for i in range(10)]
check("elsewhere: 5 of 12 air here", elsewhere(SHOWS, SHOWS[:5]), 7)
check("elsewhere: ten unrelated shows on the never-air list", elsewhere(SHOWS, SHOWS[:5], never=OTHERS), 7)
check("elsewhere: one of this channel's never airs", elsewhere(SHOWS, SHOWS[:5], never=OTHERS + ["show 11"]), 6)
check("elsewhere: one is hidden here and on the list too",
      elsewhere(SHOWS, SHOWS[:5], excluded=["Show 10", "Gone Since"], never=OTHERS + ["Show 10"]), 6)
check("elsewhere: a hidden home show isn't elsewhere", elsewhere(SHOWS, SHOWS[:5], excluded=["Show 0"]), 7)
check("elsewhere: all air here", elsewhere(SHOWS, SHOWS, never=OTHERS), None)
shutil.rmtree(PROFILE, ignore_errors=True)

print("%s: %d paths, 20000 random logins, %d failures" % ("FAIL" if FAILED else "PASS", len(TABLE), len(FAILED)))
sys.exit(1 if FAILED else 0)
