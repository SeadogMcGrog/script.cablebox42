"""Channel numbers typed on a real keyboard (Discussion #32; rig, Kodi running, TV off, lineup-digits.json):

    python3 keyboard_digits.py keymap NAME|none   a userdata/keymaps/gen.xml as the Keymap Editor writes it, with the
                                                  number keys mapped in the global and FullscreenVideo sections
                                                  (number, jumpsms, mixed, noop, builtin, seek, playpause), or take it away;
                                                  Kodi reloads its keymaps
    python3 keyboard_digits.py run [SCENE...]     tv overlay guide weather menu overlaymenu (default: all)
    python3 keyboard_digits.py run mapped SCENE... shorter, for the keymaps
    python3 keyboard_digits.py other              the other keys still do their job
    python3 keyboard_digits.py keys KEY...        just press these (X11 names: 5 KP_5 Return Up plus)

Keys are X11 key events (XTEST), so they take the keyboard's way through Kodi (keymap, window, then whatever
Kodi does with a key no window used) - not remote actions. Every 30 ms the test reads Kodi's time-code entry
(Player.SeekNumeric), whether its seek bar is open and visible, the window and the channel.
A round fails when a time code appears, the seek bar shows, the wrong channel is tuned, a third digit shows, or
the number takes longer (or less) than it should. Prints PASS or FAIL at the end."""
import ctypes
import json
import os
import socket
import subprocess
import sys
import threading
import time

ADDON = "script.cablebox42"
KEYMAP = "/root/.kodi/userdata/keymaps/gen.xml"
LOG = "/root/.kodi/temp/kodi.log"
WAIT = 1.8                          # tv.py: the pause that ends a number which could still go on

# ------------------------------------------------------------------ X11 key events
_x = ctypes.CDLL("libX11.so.6")
_t = ctypes.CDLL("libXtst.so.6")
_x.XOpenDisplay.restype = ctypes.c_void_p
_x.XOpenDisplay.argtypes = [ctypes.c_char_p]
_x.XStringToKeysym.restype = ctypes.c_ulong
_x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
_x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
_t.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
_d = _x.XOpenDisplay(os.environ.get("DISPLAY", ":9").encode())


def _event(name, down):
    code = _x.XKeysymToKeycode(_d, _x.XStringToKeysym(name.encode()))
    _t.XTestFakeKeyEvent(_d, code, down, 0)
    _x.XSync(_d, 0)


def key(name, hold=0.06):
    """One press. KP_0-9 need Num Lock, as on a real numpad."""
    numpad = name.startswith("KP_") and name[3:].isdigit()
    if numpad:
        _event("Num_Lock", 1), _event("Num_Lock", 0)
    _event(name, 1)
    time.sleep(hold)
    _event(name, 0)
    if numpad:
        _event("Num_Lock", 1), _event("Num_Lock", 0)


# ------------------------------------------------------------------ Kodi
_sock = None
_buf = ""
_id = 0
_lock = threading.Lock()


def rpc(method, params=None):
    """One connection kept open (a connection per call crashed Kodi 21's Announce thread)."""
    global _sock, _buf, _id
    with _lock:
        if _sock is None:
            _sock = socket.create_connection(("127.0.0.1", 9090), 10)
        _id += 1
        _sock.sendall(json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params or {}}).encode())
        dec = json.JSONDecoder()
        while True:
            while _buf.lstrip():
                _buf = _buf.lstrip()
                try:
                    obj, n = dec.raw_decode(_buf)
                except ValueError:
                    break
                _buf = _buf[n:]
                if obj.get("id") == _id:
                    return obj.get("result")
            _buf += _sock.recv(65536).decode(errors="replace")


def send(action):
    subprocess.call(["kodi-send", "--action=%s" % action], stdout=subprocess.DEVNULL)


LABELS = {"seek": "Player.SeekNumeric", "ch": "Window(Home).Property(cablebox42.channel)", "time": "Player.Time",
          "win": "System.CurrentWindow", "xml": "Window.Property(xmlfile)", "d3": "Window.Property(d3)",
          "d1": "Window.Property(d1)", "toast": "Window.Property(toast)", "vol": "Player.Volume"}
BOOLS = {"bar": "Window.IsVisible(seekbar)", "fs": "Window.IsActive(fullscreenvideo)", "video": "Player.HasVideo",
         "audio": "Player.HasAudio", "dialog": "System.HasModalDialog", "on": "!String.IsEmpty(Window(Home).Property(cablebox42.running))",
         "ctx": "Window.IsActive(contextmenu)", "select": "Window.IsActive(selectdialog)", "paused": "Player.Paused"}


def state():
    lab = rpc("XBMC.GetInfoLabels", {"labels": list(LABELS.values())}) or {}
    boo = rpc("XBMC.GetInfoBooleans", {"booleans": list(BOOLS.values())}) or {}
    s = {k: lab.get(v, "") for k, v in LABELS.items()}
    s.update({k: bool(boo.get(v)) for k, v in BOOLS.items()})
    return s


def secs(text):
    out = 0
    for p in (text or "0").split(":"):
        out = out * 60 + (int(p) if p.isdigit() else 0)
    return out


def until(test, limit):
    end = time.time() + limit
    while time.time() < end:
        s = state()
        if test(s):
            return s
        time.sleep(0.1)
    return None


def key_log(offset):
    """(window, action) of every key Kodi logged since offset."""
    with open(LOG, "rb") as f:
        f.seek(offset)
        out = []
        for line in f.read().decode(errors="replace").splitlines():
            if "pressed, window" in line:
                a = line.split("HandleKey: ", 1)[-1]
                out.append((a.split(" (")[0], a.split("window ")[1].split(",")[0], a.split("action is ")[-1].strip() or "-"))
        return out


# ------------------------------------------------------------------ scenes
def tv_on(ch):
    if state()["on"]:
        tv_off()
    send("RunScript(%s,watch,%d)" % (ADDON, ch))
    if not until(lambda s: s["on"] and s["ch"] == str(ch), 40):
        raise SystemExit("the TV did not come on at %d: %s" % (ch, state()))
    time.sleep(4)


def tv_off():
    for _i in range(3):
        if not state()["on"]:
            break
        send("Back")
        if until(lambda s: not s["on"], 8):
            break
    time.sleep(4)


_cc = None                          # the CC setting this run's TV was started with


def goto(scene):
    """The TV on the scene's channel, in the scene's window (the overlay: captions on, so programmes
    play in Kodi's full-screen player). Returns what is really there."""
    global _cc
    ch = {"tv": 3, "menu": 3, "overlay": 3, "overlaymenu": 3, "guide": 2, "weather": 25}[scene]
    cc = scene.startswith("overlay")
    s = state()
    if s["on"] and cc == _cc and s["ch"] != str(ch):
        key("Left")                                       # last channel
        until(lambda s: s["ch"] == str(ch), 3)
        s = state()
    if not s["on"] or cc != _cc or s["ch"] != str(ch):
        if s["on"]:
            tv_off()
        p = "/root/.kodi/userdata/addon_data/%s/state.json" % ADDON
        st = json.load(open(p))
        st["cc_on"] = _cc = cc
        json.dump(st, open(p, "w"))
        tv_on(ch)
    until(lambda s: not s["toast"] and not s["seek"], 6)
    if scene.startswith("overlay"):
        until(lambda s: s["fs"], 200) or print("   (the overlay window never opened)")
        time.sleep(0.7)
    elif scene in ("tv", "menu"):
        until(lambda s: s["video"] and secs(s["time"]) > 0, 30)
        time.sleep(1.5)     # closing a file it has only just opened can take the rig's Kodi 2 s (its sound card)
    else:
        until(lambda s: s["audio"], 15)
    if scene.endswith("menu"):
        key("c")                                          # Kodi's context-menu key: CableBox's TV menu
        until(lambda s: s["ctx"], 5) or print("   (the menu never opened)")
        time.sleep(0.5)
        key("Escape")
        until(lambda s: not s["ctx"], 5)
        time.sleep(0.5)
    return state()


# typed, what must be tuned (None: stays, "not available"), seconds until it happens: "now" or "wait"
ROUNDS = [("4", 4, "now"), ("10", 10, "now"), ("2", 2, "wait"), ("25", 25, "now"), ("04", 4, "now"),
          ("1", None, "wait"), ("13", None, "now")]
QUICK = [("4", 4, "now"), ("10", 10, "now")]
MAPPED = [("4", 4, "now"), ("6", 6, "now"), ("7", 7, "now"), ("8", 8, "now"), ("10", 10, "now"), ("25", 25, "now")]


def press_round(scene, digits, want, when, pad):
    before = goto(scene)
    size = os.path.getsize(LOG)
    seen = []
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            s = state()
            s["at"] = time.time()
            seen.append(s)
            time.sleep(0.03)
    t = threading.Thread(target=watch)
    t.start()
    time.sleep(0.2)
    for d in digits:
        key(("KP_" if pad else "") + d)
        last = time.time()
        time.sleep(0.25)
    end = last + WAIT + 1.5
    while time.time() < end:
        time.sleep(0.05)
    stop.set()
    t.join()
    codes = sorted(set(s["seek"] for s in seen if s["seek"]))
    bar = sum(1 for s in seen if s["bar"] and s["fs"])
    third = any(s["d3"] for s in seen)
    start = before["ch"]
    if want is None:
        hit = next((s["at"] for s in seen if s["toast"]), None)
    elif str(want) == start:
        hit = None
    else:
        hit = next((s["at"] for s in seen if s["ch"] == str(want)), None)
    final = seen[-1]["ch"]
    bad = []
    if codes:
        bad.append("time code %s" % "/".join(codes))
    if bar:
        bad.append("seek bar in %d of %d samples" % (bar, len(seen)))
    if third:
        bad.append("a third digit")
    if final != str(want if want is not None else start):
        bad.append("on %s, not %s" % (final, want if want is not None else start))
    took = None if hit is None else hit - last
    if took is not None and when == "now" and took > 1.0:
        bad.append("%.1f s instead of at once" % took)
    if took is not None and when == "wait" and took < WAIT - 0.3:
        bad.append("%.1f s: too early" % took)
    if took is None and str(want) != start:
        bad.append("never happened")
    keys = key_log(size)
    where = "/".join(sorted(set(k[1] for k in keys))) or "-"
    acts = " ".join(k[2] for k in keys if k[0] != "numlock")
    print("%-11s %-6s %-4s -> %-4s %-8s window %s [%s] | %s" % (
        scene, "numpad" if pad else "row", digits, final, "%.1f s" % took if took is not None else "-",
        where, acts, "ok" if not bad else "FAIL: " + "; ".join(bad)))
    sys.stdout.flush()
    return not bad


def third_key(scene):
    """The same key three times, as in the report: 1 1 1 is 'channel 11' and then a new 1. (The third digit is on
    screen for a frame or two only; the message names the number CableBox made of the keys.)"""
    goto(scene)
    seen = []
    for _i in range(3):
        key("1")
        for _j in range(5):
            seen.append(state())
            time.sleep(0.04)
    said = sorted(set(s["toast"] for s in seen if s["toast"]))
    bad = any(s["d3"] for s in seen) or any("111" in x for x in said) or not said
    print("%-11s row    111  third digit seen: %s, says %s | %s" % (
        scene, "yes" if any(s["d3"] for s in seen) else "no", said, "FAIL" if bad else "ok"))
    time.sleep(WAIT + 1)
    return not bad


def ok_after(scene):
    """A digit, then OK: Kodi must not jump the programme to the typed time."""
    goto(scene)
    s0 = until(lambda s: secs(s["time"]) > 10 or not s["video"], 20) or state()
    t0 = time.time()
    key("2")
    time.sleep(0.3)
    key("Return")
    time.sleep(1.0)
    s1 = state()
    moved = secs(s1["time"]) - secs(s0["time"]) - (time.time() - t0)
    bad = s1["ch"] == s0["ch"] and abs(moved) > 4
    print("%-11s row    2+OK programme at %s, then %s | %s" % (scene, s0["time"], s1["time"],
                                                              "FAIL: Kodi jumped %.0f s" % moved if bad else "ok"))
    time.sleep(WAIT)
    return not bad


def run(scenes):
    good = True
    if "mapped" in scenes:                                # every digit but 3 and 9, row and numpad in turn
        for scene in scenes[1:]:
            for i, (digits, want, when) in enumerate(MAPPED):
                good &= press_round(scene, digits, want, when, bool(i % 2))
        tv_off()
        print("PASS" if good else "FAIL")
        return good
    for scene in scenes:
        for digits, want, when in (ROUNDS if scene in ("tv", "overlay") else QUICK):
            for pad in (False, True):
                good &= press_round(scene, digits, want, when, pad)
        if scene in ("tv", "overlay"):
            good &= third_key(scene)
            good &= ok_after(scene)
    tv_off()
    print("PASS" if good else "FAIL")
    return good


def other():
    """Volume, up / down, left / right, Info, menu and Back, in the TV window and over the full-screen player."""
    good = True

    def check(what, ok):
        nonlocal good
        good &= bool(ok)
        print("%-11s %-34s | %s" % (scene, what, "ok" if ok else "FAIL"))
    for scene in ("tv", "overlay"):
        goto(scene)
        v0 = rpc("Application.GetProperties", {"properties": ["volume"]})["volume"]
        key("minus")
        time.sleep(0.5)
        v1 = rpc("Application.GetProperties", {"properties": ["volume"]})["volume"]
        key("equal")
        time.sleep(0.5)
        v2 = rpc("Application.GetProperties", {"properties": ["volume"]})["volume"]
        check("volume %s, down %s, up %s" % (v0, v1, v2), v1 < v0 and v2 > v1)
        banner = lambda: (rpc("XBMC.GetInfoLabels", {"labels": ["Window.Property(banner)"]}) or {}).get("Window.Property(banner)")
        until(lambda s: not banner(), 10)
        key("i")
        time.sleep(0.5)
        b1 = banner()
        key("i")
        time.sleep(0.5)
        check("Info: banner on, off", b1 and not banner())
        key("Return")
        time.sleep(0.5)
        b1 = banner()
        key("Return")
        time.sleep(0.5)
        check("OK: banner on, off", b1 and not banner())
        c0 = state()["ch"]
        key("Up")
        time.sleep(1.5)
        c1 = state()["ch"]
        key("Left")
        time.sleep(1.5)
        c2 = state()["ch"]
        check("Up %s -> %s, Left (last) -> %s" % (c0, c1, c2), c1 != c0 and c2 == c0)
        goto(scene)
        key("Page_Down")
        time.sleep(1.5)
        c1 = state()["ch"]
        key("Page_Up")
        time.sleep(1.5)
        check("Page down %s, page up %s" % (c1, state()["ch"]), c1 != c0 and state()["ch"] == c0)
        goto(scene)
        key("Right")
        check("Right: What's on now", until(lambda s: s["select"], 4))
        key("Escape")
        time.sleep(0.7)
        key("c")
        check("menu", until(lambda s: s["ctx"], 4))
        key("Escape")
        time.sleep(0.7)
        key("BackSpace")
        check("Back: TV off", until(lambda s: not s["on"], 8))
        time.sleep(4)
    print("PASS" if good else "FAIL")
    return good


# ------------------------------------------------------------------ keymaps
MAPS = {
    "number": lambda d: "number%d" % d,
    "jumpsms": lambda d: "jumpsms%d" % d if d > 1 else "number%d" % d,
    "noop": lambda d: "noop",
    "builtin": lambda d: "SetProperty(cb42.digit,%d,home)" % d,
    "seek": lambda d: "stepforward" if d % 2 else "stepback",
    "playpause": lambda d: "playpause",    # known limit: Kodi makes it a plain Pause and drops the key's code
    "mixed": lambda d: ("number0", "info", "channelup", "stop", "pause", "back", "number6", "jumpsms7", "contextmenu",
                        "stepforward")[d],
}


def keymap(name):
    if name == "none":
        if os.path.exists(KEYMAP):
            os.remove(KEYMAP)
    else:
        rows = "".join("<key id=\"%d\">%s</key>" % (base + d, MAPS[name](d)) for base in (61488, 61552) for d in range(10))
        xml = "<keymap>%s</keymap>" % "".join("<%s><keyboard>%s</keyboard></%s>" % (w, rows, w)
                                              for w in ("global", "fullscreenvideo"))
        os.makedirs(os.path.dirname(KEYMAP), exist_ok=True)
        with open(KEYMAP, "w") as f:
            f.write(xml)
    send("ReloadKeymaps")
    time.sleep(1.5)
    print("keymap: %s" % name)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "keymap" and len(sys.argv) > 2 and (sys.argv[2] == "none" or sys.argv[2] in MAPS):
        keymap(sys.argv[2])
    elif cmd == "run":
        sys.exit(0 if run(sys.argv[2:] or ["tv", "overlay", "guide", "weather", "menu", "overlaymenu"]) else 1)
    elif cmd == "other":
        sys.exit(0 if other() else 1)
    elif cmd == "keys":
        for k in sys.argv[2:]:
            key(k)
            time.sleep(0.3)
    else:
        print(__doc__)
        sys.exit(2)
