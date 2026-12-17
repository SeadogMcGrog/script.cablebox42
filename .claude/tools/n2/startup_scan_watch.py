"""After an install on the N2 (Kodi restarted, 'Update library on startup' on): CableBox's refresh
waits for Kodi's start-up scan, then finishes.  Read-only.

    python .claude/tools/n2/startup_scan_watch.py [MAX_MINUTES]

Polls kodi.log every 5 s and prints, with times: Kodi's start, its scan start and end, CableBox's
hold lines ('...: CableBox's refreshes wait for it', '... scan is over'), the AV1 decision, every
'Refresh schedules' and any Traceback.  Also times an `ls` of a library folder every 30 s (a drive
that stops answering).  Ends when a refresh has finished after the scan, or after MAX_MINUTES (20).
PASS when every CableBox refresh of this Kodi session finished after Kodi's scan finished.
Writes n2/logs/startup-scan-<stamp>.txt and the matching kodi.log."""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n2  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

most = float(sys.argv[1]) * 60 if len(sys.argv) > 1 else 20 * 60
KEYS = ("Starting Kodi", "UpdateLibraries", "VideoInfoScanner: Starting", "VideoInfoScanner: Finished",
        "MusicInfoScanner", "CableBox's refreshes", "library scan is over", "Kodi is still scanning",
        "waiting for Kodi's library scan", "library scan finished after", "still scanning after",
        "AV1 videos:", "AV1 file not played", "Refresh schedules", "Schedules:", "Traceback", "refresh after")
out, seen = [], set()


def say(s):
    line = time.strftime("%H:%M:%S ") + s
    print(line, flush=True)
    out.append(line)


def rows(txt):
    return [l for l in txt.splitlines() if any(k in l for k in KEYS) and " debug " not in l]


try:
    folder = n2.library_folder()
except Exception:
    folder = ""
t0, last_ls, done_at = time.time(), 0.0, None
while time.time() - t0 < most:
    try:
        txt = n2.ssh("cat %s" % n2.R_LOG, check=False, timeout=60).decode("utf-8", "replace")
    except Exception as exc:
        say("kodi.log not read: %s" % exc)
        txt = ""
    for l in rows(txt):
        if l not in seen:
            seen.add(l)
            say("  " + l[11:23] + " " + re.sub(r"^.*?(info|warning|error) <general>: ", "", l)[:170])
    if folder and time.time() - last_ls >= 30:
        last_ls = time.time()
        ans, secs = n2.list_timed(folder, secs=90)
        if secs > 5 or ans != "yes":
            say("  drive: ls of the library folder took %.1f s (%s)" % (secs, ans))
    fin = [l[11:23] for l in rows(txt) if "VideoInfoScanner: Finished" in l]
    refs = [l[11:23] for l in rows(txt) if "Refresh schedules:" in l]
    if fin and any(r > fin[-1] for r in refs):
        done_at = done_at or time.time()
        if time.time() - done_at > 40:        # the service's own refresh after the library change too
            break
    time.sleep(5)
fin = [l[11:23] for l in rows(txt) if "VideoInfoScanner: Finished" in l]
refs = [l[11:23] for l in rows(txt) if "Refresh schedules:" in l]
tb = sum(1 for l in txt.splitlines() if "Traceback" in l)
ok = bool(fin) and bool(refs) and all(r > fin[0] for r in refs) and not tb
say("%s  scan finished %s; refreshes %s; Tracebacks %d" % ("PASS" if ok else "FAIL", fin, refs, tb))
d = os.path.join(n2.ROOT, "logs")
stamp = time.strftime("%Y%m%d-%H%M")
open(os.path.join(d, "startup-scan-%s.txt" % stamp), "w", encoding="utf-8").write("\n".join(out) + "\n")
open(os.path.join(d, "startup-scan-%s-kodi.log" % stamp), "w", encoding="utf-8").write(txt)
