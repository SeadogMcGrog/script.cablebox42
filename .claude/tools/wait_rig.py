"""Wait for me on a real Kodi (inside the rig, python3), in real time.  lineup-wait.json, the rig's
`waits` shows, shorts_mode=1, wait_mode=1 and wait_for_me.json with "Wait Show":

  wait_rig.py watch CH SHARE   at the start of the next airing on channel CH: watch SHARE (0.6) of it, then flip
                                 to channel 12; the airings planned after it, on CH and on every other channel,
                                 are the next episode or the same one, as they should be; nothing else moved
  wait_rig.py db FILE            Kodi's play counts, last played and resume points, to FILE (compare two)
  wait_rig.py plan [TITLE]       planned airings of a show on every channel
The TV is turned on (TV=on in the environment: it is on already, flip).  wait_share is read from CableBox's settings.  Ends with PASS / FAIL."""
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

DATA = os.environ.get("CB_DATA", "/root/.kodi/userdata/addon_data/script.cablebox42")
LOG = "/root/.kodi/temp/kodi.log"
SHOW = "Wait Show"
FAILS = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def send(*actions):
    for a in actions:
        subprocess.call(["kodi-send", "--action=%s" % a], stdout=subprocess.DEVNULL)
        time.sleep(0.15)


def chans():
    return json.load(open(DATA + "/channels.json"))["channels"]


def sched(num):
    c = next(c for c in chans() if c["number"] == num)
    for _try in range(5):
        try:
            return json.load(open("%s/schedules/%s.json" % (DATA, c["id"])))
        except ValueError:
            time.sleep(0.2)


def episode(d, b):
    e = next((e for e in d["entries"] if b["s"] <= e["s"] < b["e"] and e.get("k") == "show"), {})
    return e.get("lb")


def airings(title=SHOW, after=None):
    out = []
    for c in chans():
        if c["type"] in ("guide", "weather"):
            continue
        d = sched(c["number"])
        out += [(b["s"], c["number"], episode(d, b)) for b in d["blocks"]
                if b["t"] == title and b["s"] > (after or time.time())]
    return sorted(out)


def rest(title=SHOW):
    """The plan without that show's own slots: entries of every channel."""
    out, now = {}, time.time()
    for c in chans():
        d = sched(c["number"])
        mine = [(b["s"], b["e"]) for b in d["blocks"] if b["t"] == title]
        out[c["number"]] = [e for e in d["entries"] if e["s"] > now and not any(s <= e["s"] < t for s, t in mine)]
    return out


def digits(num):
    send(*["Number%s" % x for x in str(num)])


def lines(since):
    txt = open(LOG, errors="replace").read()[since:]
    return re.findall(r"Wait for me: .*", txt), txt.count("Traceback")


def watch(num, share):
    need = 0.9 if re.search(r'id="wait_share"[^>]*>1<', open(DATA + "/settings.xml").read()) else 0.5
    t0 = time.time()
    d = sched(num)
    b = next(b for b in d["blocks"] if b["t"] == SHOW and b["s"] > t0 + 12)
    ep = episode(d, b)
    print("channel %d at %s: %s, %d%% of it (counts as watched over %d%%)" % (
        num, time.strftime("%H:%M", time.localtime(b["s"])), ep, share * 100, need * 100), flush=True)
    size = os.path.getsize(LOG)
    time.sleep(max(0, b["s"] - 10 - time.time()))
    if os.environ.get("TV") != "on":
        send("RunScript(script.cablebox42,watch,%d)" % num)
    else:
        digits(num)
    time.sleep(max(0, b["s"] + 3 - time.time()))
    d = sched(num)
    b = next(x for x in d["blocks"] if x["s"] == b["s"])
    check(episode(d, b) == ep, "%s is on" % ep)
    parts = [(e["s"], e["e"]) for e in d["entries"] if e.get("k") == "show" and b["s"] <= e["s"] < b["e"]]
    total = sum(y - x for x, y in parts)
    left, off = share * total, b["e"] - 1
    for x, y in parts:
        if left <= y - x:
            off = x + left
            break
        left -= y - x
    before = rest()
    time.sleep(max(0, off - time.time()))
    digits(12)
    time.sleep(6)
    after = rest()
    plan = airings(after=b["s"] + 1)
    nxt = "S01E%02d" % (int(ep[-2:]) % 8 + 1)
    want = nxt if share > need else ep
    # (a channel's airing already on when the share was reached stays as it is)
    got = sorted(set(e for t, n, e in plan if t > time.time()))
    check(got == [want], "every later airing on channels %s: %s (%d airings: %s)" % (
        sorted(set(n for _t, n, _e in plan)), want, len(plan), got))
    same = all(before[n][-len(after[n]):] == after[n] for n in after if after[n] and len(after[n]) <= len(before[n]))
    check(same, "nothing else in the plan moved")
    time.sleep(max(0, b["e"] + 8 - time.time()))
    notes, tb = lines(size)
    said = [n for n in notes if "on screen" in n]
    check(len(said) == 1, "one line in the log: %s" % said)
    m = re.search(r"(\d+)% on screen", said[0] if said else "")
    check(bool(m) and abs(int(m.group(1)) - share * 100) <= 5, "measured close to %d%%" % (share * 100))
    check(tb == 0, "no Traceback")
    for n in notes:
        if "planned airings on" in n:
            print("   " + n[:200])


def db(path):
    con = sqlite3.connect("file:%s?mode=ro" % sorted(glob.glob("/root/.kodi/userdata/Database/MyVideos*.db"))[-1], uri=True)
    rows = {"files": con.execute("select idFile, strFilename, playCount, lastPlayed from files order by 1").fetchall(),
            "bookmark": con.execute("select * from bookmark order by 1").fetchall()}
    json.dump(rows, open(path, "w"), indent=0)
    print("%d files, %d played, %d resume points -> %s" % (
        len(rows["files"]), sum(1 for r in rows["files"] if r[2]), len(rows["bookmark"]), path))


cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
if cmd == "watch":
    watch(int(sys.argv[2]), float(sys.argv[3]))
elif cmd == "db":
    db(sys.argv[2])
else:
    for t, n, e in airings(sys.argv[2] if len(sys.argv) > 2 else SHOW)[:40]:
        print(time.strftime("%a %H:%M", time.localtime(t)), n, e)
sys.exit(1 if FAILS else 0)
