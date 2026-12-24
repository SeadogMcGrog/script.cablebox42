"""Channel number entry, offline (any Python): which typed digits still wait for more, and which keys count
as digits whatever the keymap says.   python .claude/tools/digits_check.py"""
import os
import sys
import threading
import types

for name in ("xbmc", "xbmcgui", "xbmcvfs", "xbmcaddon"):
    sys.modules[name] = types.ModuleType(name)


class _Any(object):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: ""


sys.modules["xbmc"].Player = sys.modules["xbmc"].Monitor = _Any
sys.modules["xbmc"].LOGDEBUG, sys.modules["xbmc"].LOGINFO, sys.modules["xbmc"].LOGERROR = 0, 1, 3
sys.modules["xbmc"].LOGWARNING = 2
sys.modules["xbmcgui"].WindowXML = sys.modules["xbmcgui"].WindowXMLDialog = _Any
sys.modules["xbmcaddon"].Addon = _Any
sys.modules["xbmcvfs"].translatePath = lambda p: p
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from resources.lib import tv  # noqa: E402


class FakeTV(object):
    DEV_CODE = "000"
    digit, digits_open, commit_digits, dev_code_on = (tv.TVWindow.digit, tv.TVWindow.digits_open,
                                                      tv.TVWindow.commit_digits, tv.TVWindow.dev_code_on)

    def __init__(self, numbers, dev=False):
        self.lock, self.digits, self.digits_at, self.ch, self.done = threading.RLock(), "", 0, None, []
        chans = [{"number": n} for n in numbers]
        self.lineup = types.SimpleNamespace(channels=chans, by_number=lambda n: next(
            (c for c in chans if c["number"] == n), None))
        tv.K.setting_bool = lambda key, default=False: dev if key == "dev_tools" else default

    def tune(self, ch):
        self.done.append(ch["number"])

    def toast(self, text, secs=0):
        self.done.append("no")

    def show_digits(self, text):
        pass

    def dev_code(self):
        if not self.dev_code_on():
            return False
        self.digits = ""
        self.done.append("dev")
        return True


bad = 0
for numbers, dev, typed, done, left in (
        ([2, 3, 4, 10, 25], False, "4", [4], ""),
        ([2, 3, 4, 10, 25], False, "2", [], "2"),
        ([2, 3, 4, 10, 25], False, "25", [25], ""),
        ([2, 3, 4, 10, 25], False, "1", [], "1"),
        ([2, 3, 4, 10, 25], False, "111", ["no"], "1"),             # 11, then a new number
        ([2, 3, 4, 10, 25], False, "04", [4], ""),
        ([2, 3, 4, 10, 25], False, "0", [], "0"),
        ([2, 3, 4, 10, 25], False, "9", ["no"], ""),
        ([2, 3, 4], False, "3", [3], ""),
        ([0, 2, 3], False, "0", [], "0"),                           # channel 0, or 02
        ([0, 2, 3], False, "00", [0], ""),
        ([2, 11, 110], False, "11", [], "11"),
        ([2, 11, 110], False, "110", [110], ""),
        ([2, 11, 110], False, "011", [11], ""),
        ([2, 11, 110], False, "1105", [110, "no"], ""),
        ([2, 3, 1042], False, "1042", [1042], ""),
        ([10, 20], True, "00", [], "00"),                           # Developer tools: 0 0 0
        ([10, 20], True, "000", ["dev"], ""),
        ([0, 20], True, "00", [0], ""),                             # a real channel 0 wins
        ([], False, "5", ["no"], "")):
    t = FakeTV(numbers, dev)
    for d in typed:
        t.digit(int(d))
    ok = t.done == done and t.digits == left
    bad += not ok
    print("%-22s%s typed %-5s -> %s, waiting %r%s" % (numbers, " dev" if dev else "", typed, t.done, t.digits,
                                                     "" if ok else "   FAIL, wanted %s %r" % (done, left)))

Act = lambda aid, code: types.SimpleNamespace(getId=lambda: aid, getButtonCode=lambda: code)  # noqa: E731
for what, aid, code, want in (
        ("Number5 from a remote action", 63, 0, 5), ("JumpSMS5", 145, 0, 5),
        ("top row 5, mapped to ChannelUp", 184, 0xF035, 5), ("numpad 0 with Num Lock, no mapping", 0, 0x0200F070, 0),
        ("top row 9 held down, a script", 122, 0x0100F039, 9), ("remote button 7, mapped to Info", 11, 65, 7),
        ("top row 5 mapped to Number7", 65, 0xF035, 7), ("Ctrl+5", 0, 0x0001F035, None), ("Up", 3, 0xF080, None),
        ("the letter a", 0, 0xF041, None), ("a click", 100, 0, None)):
    got = tv.digit_of(Act(aid, code))
    bad += got != want
    print("%-36s -> %s%s" % (what, got, "" if got == want else "   FAIL, wanted %s" % want))
print("FAIL" if bad else "PASS")
sys.exit(1 if bad else 0)
