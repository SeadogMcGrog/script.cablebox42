"""Intros before a fixed start (briefs/intro-room.md), in the rig: no movie is cut off to make room for its intro.
Reads the planned schedules, so run it after the refresh, after 8 in the morning (the specials are tomorrow's).

    python3 intro_room_check.py setup     the 60 and 90 s intro clips, and calendar.json with tomorrow's specials
                                          (an old one is kept as /root/test/calendar.before)
    python3 intro_room_check.py restore   calendar.json as it was
    python3 intro_room_check.py [-v]      PASS/FAIL

lineup-introroom.json, `setting horizon_hours=24`.  Folder of films: A Long Way Round 1760 s, B Night Train 1620 s;
half-hour slots.  A fits 30 minutes alone but not with a 60 s intro, B does.
  20  60 s intros; an episode pinned at every half past until noon, then at every even hour: gaps of 30 and 90 min
  21  the same without intros: A does air in 30 minutes (and ab.sh against the build before: 0 entries differ)
  22  no intros of its own; a special with 60 s intros in four separate half hours, in random order
  23  a special of 26 minutes with one 1500 s movie picked by name and a 90 s intro: whole, without the intro
  24  a special with 60 s intros, 01:00-03:00, its movies in order
  25  90 s intros; that 1500 s movie pinned by name at 01:00 with a pin at 01:26 (fits only without its intro),
      and at 04:00 with a pin at 04:30 (fits with it)

CB42_DATA and CB42_LOG: another profile's addon_data folder and log (a plan made aside, Kodi not touched)."""
import json
import os
import subprocess
import sys
import time

DATA = os.environ.get("CB42_DATA", "/root/.kodi/userdata/addon_data/script.cablebox42")
LOG = os.environ.get("CB42_LOG", "/root/.kodi/temp/kodi.log")
CAL, KEPT = DATA + "/calendar.json", "/root/test/calendar.before"
FILMS = "/root/library/films/"
A, B = FILMS + "Long_Way_Round.mp4", FILMS + "Night_Train.mp4"
_LEN = {}


def secs(p):
    if p not in _LEN:
        _LEN[p] = float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip())
    return _LEN[p]


def setup():
    for n, colour in ((60, "purple"), (90, "teal")):
        d = "/root/library/intros%d" % n
        if not os.path.exists(d):
            os.makedirs(d)
            subprocess.check_call([
                "ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=%s:s=320x240:r=24:d=%d" % (colour, n),
                "-f", "lavfi", "-i", "sine=frequency=440:duration=%d" % n, "-c:v", "libx264", "-preset", "ultrafast",
                "-c:a", "aac", "%s/Intro %d.mp4" % (d, n)])
    if os.path.exists(CAL) and not os.path.exists(KEPT):
        os.rename(CAL, KEPT)
    day = time.localtime(time.time() + 86400)
    films = [{"type": "folder", "path": FILMS, "mode": "random"}]

    def special(i, order, hours, src, intros=60):
        return {"id": "room%d" % i, "name": "Room %d" % i, "repeat": "yearly",
                "when": {"type": "date", "month": day.tm_mon, "day": day.tm_mday},
                "blocks": [{"channel": "room00%d" % i, "start": a, "end": b, "sources": src, "order": order,
                            "intro_path": "/root/library/intros%d/" % intros} for a, b in hours]}
    json.dump({"specials": [
        special(22, "random", [("%02d:00" % h, "%02d:30" % h) for h in (1, 3, 5, 7)], films),
        special(23, "first", [("01:00", "01:26")], [{"type": "movie", "value": ["The Long Field"]}], 90),
        special(24, "first", [("01:00", "03:00")], films)]}, open(CAL, "w"))
    print("A %.1f s, B %.1f s, intros %.2f and %.2f s; specials on %d/%d" % (
        secs(A), secs(B), secs("/root/library/intros60/Intro 60.mp4"), secs("/root/library/intros90/Intro 90.mp4"),
        day.tm_mon, day.tm_mday))


def main():
    verbose, now, bad = "-v" in sys.argv, time.time(), []

    def check(ok, what):
        print("%s %s" % ("PASS" if ok else "FAIL", what))
        if not ok:
            bad.append(what)

    def at(ts):
        return time.strftime("%a %H:%M", time.localtime(ts))
    plans = {}
    for c in json.load(open(DATA + "/channels.json"))["channels"]:
        try:
            d = json.load(open("%s/schedules/%s.json" % (DATA, c["id"])))
        except OSError:
            continue
        rows = plans[c["number"]] = []
        for b in d["blocks"]:
            if b["s"] < now or b.get("k") != "show":
                continue
            inb = [e for e in d["entries"] if b["s"] - 0.01 <= e["s"] < b["e"] - 0.01]
            shows = [e for e in inb if e.get("k") == "show"]
            intro = [e for e in inb if e.get("in")]
            if not shows:
                continue
            p = shows[0]["p"]
            rows.append({"s": b["s"], "e": b["e"], "p": p, "t": b["t"], "sp": b.get("sp"), "movie": not shows[0].get("lb"),
                         "intro": intro[0]["p"] if intro else None, "aired": sum(e["e"] - e["s"] for e in shows),
                         "over": max(e["e"] for e in shows) > b["e"] + 0.01})
        if verbose:
            for r in rows:
                print("  %d %s-%s %-16s %s%7.1f of %.1f s" % (c["number"], at(r["s"]), at(r["e"])[4:], r["t"][:16],
                      "intro " if r["intro"] else "      ", r["aired"], secs(r["p"])))

    def short(rows):
        return ["%s %s: %.1f of %.1f s" % (at(r["s"]), r["t"], r["aired"], secs(r["p"])) for r in rows
                if r["movie"] and (r["aired"] < secs(r["p"]) - 0.1 or r["over"])]

    def gaps(rows):      # what airs between two pinned episodes
        out, cur = [], []
        for r in rows:
            if r["movie"]:
                cur.append(r)
            elif cur:
                out.append(cur)
                cur = []
        return out
    half = [g for g in gaps(plans[20]) if g[-1]["e"] - g[0]["s"] < 1801]
    wide = [g for g in gaps(plans[20]) if g[-1]["e"] - g[0]["s"] > 3601]
    check(len(half) >= 5 and not [g for g in half if g[0]["p"] == A],
          "(a) 20: A is in none of the %d half hours before a pinned show (%d times B)" % (
              len(half), sum(g[0]["p"] == B for g in half)))
    check(not short(plans[20]), "(a) 20: every movie plays to its end%s" % "".join("; " + x for x in short(plans[20])[:4]))
    check(any(r["p"] == A and r["intro"] for g in wide for r in g) and all(r["intro"] for g in half + wide for r in g),
          "(b) 20: with room A airs too (%d times in %d wide gaps), every movie with its intro" % (
              sum(r["p"] == A for g in wide for r in g), len(wide)))
    check(any(g[-1]["e"] - g[0]["s"] < 1801 and g[0]["p"] == A for g in gaps(plans[21]))
          and not [r for r in plans[21] if r["intro"]] and not short(plans[21]),
          "(c) 21: no intros, and A airs in half hours, whole")
    for n, hours in ((22, "four half hours, random"), (24, "two hours, in order")):
        mine = [r for r in plans[n] if r["sp"]]
        films = [r for r in mine if r["movie"]]
        check(films and not short(films) and all((r["intro"] or "").startswith("/root/library/intros60/") for r in films),
              "(d) %d: special (%s): %d movies with the special's intro, each to its end%s" % (
                  n, hours, len(films), "".join("; " + x for x in short(films))))
        check(not short(plans[n]), "(d) %d: nothing else cut off" % n)
    named = [r for r in plans[23] if r["sp"]]
    check(len(named) == 1 and not named[0]["intro"] and not short(named),
          "(e) 23: a special's movie picked by name, no room for its intro: whole, without it%s" % (
              "".join("; " + x for x in short(named))))
    chosen = dict((at(r["s"])[4:], r) for r in plans[25] if at(r["s"])[4:] in ("01:00", "04:00"))
    tight, wide = chosen.get("01:00"), chosen.get("04:00")
    check(tight and tight["movie"] and not tight["intro"] and not short([tight]),
          "(e) 25: a pinned movie that fits only without its intro: whole, without it%s" % (
              "".join("; " + x for x in short([tight] if tight else []))))
    check(wide and wide["movie"] and (wide["intro"] or "").startswith("/root/library/intros90/") and not short([wide]),
          "(e) 25: the same movie pinned with room: its intro, and whole")
    said = [x for x in open(LOG, encoding="utf-8", errors="replace") if "intro skipped for room" in x]
    check(all(any(n in x and "The Long Field" in x for x in said) for n in ("Named Film", "Chosen Film"))
          and not [x for x in said if "Named Film" not in x and "Chosen Film" not in x],
          "(e) the log names both, and no movie CableBox picked itself (%d lines)" % len(said))
    print("PASS" if not bad else "FAIL")
    return 1 if bad else 0


if __name__ == "__main__":
    if "setup" in sys.argv:
        setup()
    elif "restore" in sys.argv:
        if os.path.exists(KEPT):
            os.replace(KEPT, CAL)
        elif os.path.exists(CAL):
            os.remove(CAL)
        print("calendar.json as it was")
    else:
        sys.exit(main())
