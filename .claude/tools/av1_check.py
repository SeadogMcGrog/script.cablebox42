"""AV1 gate: probe.av1_hardware against Amlogic video-driver codec lists.

    python .claude/tools/av1_check.py

fixtures/vcodec_profile-n2.txt is the ODROID N2's real /sys/class/amstream/vcodec_profile
(CoreELEC 21.3, 16 Dec 2026): it lists 'av1_unsupport:;' and an empty 'mav1:;', and the
1.0.0-1.2.3 check ("'av1' in the text") read that as AV1 support - AV1 clips were
scheduled and Kodi's software decoder crashed the N2.  The capable-box lines are made up
(no S905X4 / S928X sample yet): an 'av1' or 'mav1' entry with capabilities."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "resources", "lib"))
import probe  # noqa: E402

n2 = open(os.path.join(HERE, "fixtures", "vcodec_profile-n2.txt"), encoding="utf-8").read().replace("\r\n", "\n")
capable = n2.replace("av1_unsupport:;\n", "").replace("mav1:;", "mav1:4k, 10bit, dwrite, compressed;")
capable2 = n2.replace("av1_unsupport:;\n", "av1:4k, 10bit, dwrite, compressed;\n").replace("mav1:;\n", "")
cases = [
    ("N2 (S922X): av1_unsupport", n2, False),
    ("capable: mav1 with capabilities", capable, True),
    ("capable: av1 with capabilities", capable2, True),
    ("no AV1 entry at all", n2.replace("av1_unsupport:;\n", "").replace("mav1:;\n", ""), False),
    ("mav1 listed but empty, no av1_unsupport", n2.replace("av1_unsupport:;\n", ""), False),
    ("av1_unsupport wins over capabilities", capable + "av1_unsupport:;\n", False),
    ("one line, no newlines", n2.replace("\n", ""), False),
    ("empty file", "", False),
]
fails = 0
for name, text, want in cases:
    got, why = probe.av1_hardware(text)
    ok = got == want
    fails += not ok
    print("%s  %-42s -> %-5s (%s)" % ("ok  " if ok else "FAIL", name, got, why))
old = "av1" in n2.lower()
print("      the old check on the N2's list said AV1 OK: %s (the bug)" % old)
fails += not old
print("FAIL" if fails else "PASS")
sys.exit(1 if fails else 0)
