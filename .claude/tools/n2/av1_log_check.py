"""After a session on the N2: did Kodi open any AV1 file?  Read-only.

    python .claude/tools/n2/av1_log_check.py AV1_LIST [KODI_LOG ...]

AV1_LIST: a text file with one AV1 file name per line (n2/logs/av1-probe-*.txt: the names ending in
.webm/.mp4 count).  KODI_LOG: local copies of kodi.log (and kodi.old.log after a restart); none =
fetch both from the N2.  Counts: 'OpenFile' of a listed file, Kodi's AV1 decoders (dav1d / 'Alliance
for Open Media AV1'), CableBox's 'AV1 videos:' decision lines (expected: exactly one per Kodi
session), its 'AV1 file not played' lines, Tracebacks.  PASS when no AV1 file was opened, no AV1
decoder started, each session logged the decision once and no Traceback."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

names = set(l.strip() for l in open(sys.argv[1], encoding="utf-8")
            if l.strip().lower().endswith((".webm", ".mp4", ".mkv")))
logs = sys.argv[2:]
if not logs:
    import n2
    d = os.path.join(n2.ROOT, "logs")
    logs = []
    for r, local in (("/storage/.kodi/temp/kodi.old.log", "av1-check-kodi.old.log"),
                     ("/storage/.kodi/temp/kodi.log", "av1-check-kodi.log")):
        txt = n2.ssh("cat %s 2>/dev/null" % r, check=False, timeout=120)
        if txt:
            open(os.path.join(d, local), "wb").write(txt)
            logs.append(os.path.join(d, local))
ok = True
for path in logs:
    txt = open(path, encoding="utf-8", errors="replace").read()
    lines = txt.splitlines()
    opened = [l for l in lines if "OpenFile:" in l and os.path.basename(l.split("OpenFile:", 1)[1].strip()) in names]
    dec = [l for l in lines if "dav1d" in l or "Alliance for Open Media AV1" in l]
    said = [l for l in lines if "AV1 videos:" in l and "cablebox42" in l]
    refused = [l for l in lines if "AV1 file not played" in l]
    tb = [l for l in lines if "Traceback" in l]
    files = len([l for l in lines if "OpenFile:" in l])
    print("%s: %d files opened, %d of them AV1; AV1 decoder lines %d; 'AV1 videos:' lines %d; "
          "'AV1 file not played' %d; Tracebacks %d"
          % (os.path.basename(path), files, len(opened), len(dec), len(said), len(refused), len(tb)))
    for l in said + refused + opened[:10] + dec[:5] + tb[:5]:
        print("   " + re.sub(r"^\S+ (\S+) .*?<general>: ", r"\1 ", l)[:200])
    first = lines[0] if lines else ""
    whole_session = "Starting Kodi" in txt[:2000] or "Starting Kodi" in first
    # the decision line is only expected in logs written by a build that has it: the last log given
    # (kodi.log); an earlier one (kodi.old.log) may be from before the install
    if opened or dec or tb or (whole_session and len(said) != 1 and path == logs[-1]):
        ok = False
print("PASS" if ok else "FAIL")
