"""Intros before movies in the planned schedules (inside the rig, or --data DIR),
checked against briefs/preshow-intros.md on their own:

  a movie (a film of over 12 min, no episode label) on a channel with an intro folder,
  or in a special whose block has one (used instead of the channel's):
    - the block (what the guide, "What's on now" and the banner show) starts with the
      intro entry ("clip", "in": 1) at the slot time, with the movie's title
    - the clip is from the right folder and its planned length is the file's
    - the movie follows at once (its entry starts where the intro ends, at 0 s)
    - the block ends on the clock: ceil_slot(start + intro + movie + 2), the next block
      starts there; the break after the movie is the slot's leftover, so it is shorter
      by the intro's length unless the movie ran over into another slot (counted)
  a channel without a folder (and no special with one): no intro entry at all;
  never an intro before an episode or a short.

    python3 intro_check.py [HOURS] [-v] [--data DIR]

Blocks from now on (not the one on air: an earlier build may have planned it).  Ends PASS/FAIL.
Rig setup (lineup-intros.json: Drama Movies with /root/library/intros/, Folder Films with a random-mode
folder of two films that only just fit a half hour, so an intro pushes one into the next slot):
  /root/library/intros/Intro A|B|C.mp4   20 / 32.5 / 47 s (ffmpeg color + sine, 1280x720, 23.976)
  /root/library/intros_special/Holiday Intro.mp4   25 s, for a special's block ("intro_path")
  /root/library/films/Long_Way_Round.mp4 1760 s, Night_Train.mp4 1620 s
A special with its own folder: calendar.json with a block {"channel": "film0006", ..., "intro_path":
"/root/library/intros_special/"} for some hours today.
The channel's folder: intro_path (the channel manager's) if set, else its station folder's intros/ (also
"intro", "feature intros"; a branding block's own folder first), as stations.clip_folder finds it: the
stations root from settings.xml (stations_folder), channel folders matched exactly (name, call letters,
number, "Channel N", "CH N"), block and kind folders also by "ends with".  A station intros/ with no video
file gives no intros.
"""
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter

DATA = "/root/.kodi/userdata/addon_data/script.cablebox42"
SHORT = 0.4 * 1800
_DUR = {}


def dur(p):
    if p not in _DUR:
        try:
            _DUR[p] = float(subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip())
        except Exception:
            _DUR[p] = 0.0
    return _DUR[p]


VIDEO_EXT = (".mp4", ".mkv", ".avi", ".mov", ".m4v", ".mpg", ".mpeg", ".ts", ".wmv", ".webm", ".flv", ".divx")


def _key(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def _sub(folder, names, loose):
    if not folder or not os.path.isdir(folder):
        return ""
    dirs = sorted((_key(d), d) for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d)))
    for n in names:
        w = _key(n)
        if not w:
            continue
        for k, d in dirs:
            if k == w:
                return os.path.join(folder, d) + "/"
        if loose and len(w) >= 3:
            for k, d in dirs:
                if k.endswith(w):
                    return os.path.join(folder, d) + "/"
    return ""


def _block_at(ch, ts):
    lt = time.localtime(ts)
    now = lt.tm_hour * 60 + lt.tm_min
    for b in ch.get("brand_blocks") or []:
        try:
            s = int(b["start"][:2]) * 60 + int(b["start"][3:5])
            e = int(b["end"][:2]) * 60 + int(b["end"][3:5])
        except (KeyError, ValueError):
            continue
        if s != e and ((s < e and s <= now < e) or (s > e and (now >= s or now < e))):
            return b
    return None


def station_intros(root, ch, ts):
    """The station folder's intros/ for the channel at ts (the block's first), with videos in it, or ''."""
    num = "" if ch.get("number") is None else str(ch["number"])
    cf = _sub(root, [n for n in (ch.get("name"), ch.get("callsign"), num and "Channel " + num, num and "CH " + num, num) if n],
              False)
    if not cf:
        return ""
    b = _block_at(ch, ts)
    for f in ((_sub(cf, [b.get("name"), b.get("call")], True) if b else ""), cf):
        sub = _sub(f, ["intros", "intro", "feature intros"], True)
        if sub:
            return sub if any(x.lower().endswith(VIDEO_EXT) for x in os.listdir(sub)) else ""
    return ""


def ceil_slot(ts, slot):
    lt = time.localtime(ts)
    tod = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec + (ts - int(ts))
    f = ts - (tod % slot)
    return f if abs(f - ts) < 0.001 else f + slot


def on_clock(ts, slot):
    return abs(ceil_slot(ts, slot) - ts) < 0.01


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    data = DATA
    if "--data" in sys.argv:
        data = sys.argv[sys.argv.index("--data") + 1]
        args = [a for a in args if a != data]
    hours = float(args[0]) if args else 24
    verbose = "-v" in sys.argv
    chans = json.load(open(os.path.join(data, "channels.json")))["channels"]
    cal = {}
    if os.path.exists(os.path.join(data, "calendar.json")):
        cal = json.load(open(os.path.join(data, "calendar.json")))
    root = ""
    try:
        m = re.search(r'<setting id="stations_folder"[^>]*>([^<]*)<', open(os.path.join(data, "settings.xml")).read())
        root = m.group(1) if m else ""
    except OSError:
        pass
    now = time.time()
    fails, used, movies, ran_over, shorter = [], Counter(), 0, 0, 0
    from_station = Counter()
    for ch in chans:
        f = os.path.join(data, "schedules", ch["id"] + ".json")
        if not os.path.exists(f) or ch["type"] in ("guide", "weather", "music"):
            continue
        sched = json.load(open(f))
        ents, blocks = sched["entries"], sched["blocks"]
        slot = int(ch.get("slot", 30)) * 60
        own = ch.get("intro_path") or ""
        name = "%d %s" % (ch["number"], ch["name"])
        for bi, b in enumerate(blocks):
            # (not the block on air: an earlier build or plan may have made it)
            if b["s"] < now or b["s"] > now + hours * 3600 or b.get("k") != "show":
                continue
            inb = [e for e in ents if b["s"] <= e["s"] < b["e"]]
            shows = [e for e in inb if e.get("k") == "show"]
            intros = [e for e in inb if e.get("in")]
            folder = own or station_intros(root, ch, b["s"])
            if b.get("sp"):
                for sp in cal.get("specials", []):
                    if sp.get("name") == b["sp"]:
                        for blk in sp["blocks"]:
                            if blk.get("channel") == ch["id"] and blk.get("intro_path"):
                                folder = blk["intro_path"]
            first = shows[0] if shows else None
            movie = bool(first and not first.get("lb") and dur(first["p"]) > SHORT
                         and len(set(e["p"] for e in shows)) == 1)
            when = time.strftime("%H:%M", time.localtime(b["s"]))
            where = "%s %s %s" % (name, when, b["t"])
            if not (movie and folder):
                if intros:
                    fails.append("%s: an intro where none belongs (%s)" % (where, intros[0]["p"]))
                continue
            movies += 1
            if not intros:
                fails.append("%s: a movie with no intro" % where)
                continue
            i = intros[0]
            mlen = dur(first["p"])
            ilen = dur(i["p"])
            used[os.path.basename(i["p"])] += 1
            if not own and folder.startswith(root or "\0"):
                from_station[name] += 1
            problems = []
            if len(intros) != 1:
                problems.append("%d intros" % len(intros))
            if abs(i["s"] - b["s"]) > 0.01 or inb[0] is not i:
                problems.append("intro not at the slot's start")
            if i.get("k") != "clip" or i.get("t") != b["t"]:
                problems.append("intro entry %s / title %r" % (i.get("k"), i.get("t")))
            if not i["p"].startswith(folder):
                problems.append("intro from %s, not %s" % (i["p"], folder))
            if abs((i["e"] - i["s"]) - ilen) > 0.05:
                problems.append("intro planned %.2f s, file %.2f s" % (i["e"] - i["s"], ilen))
            if abs(first["s"] - i["e"]) > 0.001 or float(first.get("o", 0)) != 0:
                problems.append("movie starts at %.3f (o %s), intro ends %.3f" % (first["s"], first.get("o"), i["e"]))
            aired = sum(e["e"] - e["s"] for e in shows)
            nxt = blocks[bi + 1] if bi + 1 < len(blocks) else None
            want_end = ceil_slot(b["s"] + ilen + mlen + 2, slot)
            cut = nxt is not None and want_end > nxt["s"] + 0.01
            if abs(aired - mlen) > 0.1 and not cut:
                problems.append("movie airs %.1f of %.1f s" % (aired, mlen))
            if not cut and abs(b["e"] - want_end) > 0.01:
                problems.append("block ends %s, expected %s" % (b["e"], want_end))
            if not on_clock(b["e"], slot) or (nxt is not None and abs(nxt["s"] - b["e"]) > 0.01):
                problems.append("next programme not on the clock")
            after = b["e"] - shows[-1]["e"]
            plain = ceil_slot(b["s"] + mlen + 2, slot) - b["s"] - mlen
            if abs(after - (plain - ilen)) < 0.05:
                shorter += 1
            elif ceil_slot(b["s"] + mlen + 2, slot) != want_end:
                ran_over += 1            # the intro pushed the movie into another slot
            else:
                problems.append("break after %.1f s, expected %.1f" % (after, plain - ilen))
            if problems:
                fails.append("%s: %s" % (where, "; ".join(problems)))
            elif verbose:
                print("ok  %s: %s %.1f s, movie at +%.1f s, break after %.1f s (without the intro %.1f s)" % (
                    where, os.path.basename(i["p"]), ilen, first["s"] - b["s"], after, plain))
    print("movies with an intro: %d (break after shorter by the intro: %d, ran over into another slot: %d)" % (
        movies, shorter, ran_over))
    print("intros used: %s" % ", ".join("%s x%d" % kv for kv in sorted(used.items())))
    if from_station:
        print("from station folders: %s" % ", ".join("%s x%d" % kv for kv in sorted(from_station.items())))
    for f in fails:
        print("FAIL " + f)
    print("PASS" if not fails and movies else "FAIL")
    return 0 if not fails and movies else 1


if __name__ == "__main__":
    sys.exit(main())
