"""Off and clocked channels plan as another build did (offline, any Python): the random lineups of between_check.py
planned by both builds from the same clock, each build in its own process, compared entry by entry.
    python .claude/tools/between_ab.py OLD_ZIP_OR_FOLDER [FROM-TO]        (default 0-20, about a minute)
Every lineup is planned on no clock (Off), 15, 30 and 60 minutes, with commercials as the lineup has them, with
house breaks, and as a movie channel.  1.2.4 changed one thing on purpose for house breaks and for channels with ID
clips (the station ID goes first when a gap fits it): the plans that differ are listed by whether they have ID
clips, and are planned once more with the old build's _house_fill put into this one: 0 must differ then.
Then every plan is refreshed at a time picked at random (Tools > Refresh schedules), and once more after its shows were
changed.  Builds before 1.2.4 could leave the next programme's old entry in the plan of a channel with no clock (cut()):
those entries are counted and taken out of the old plan, then 0 must differ."""
import json
import os
import random
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..", "..")
LAYOUTS = [(0, {}), (15, {}), (30, {}), (60, {}), (0, {"commercials": True}), (30, {"commercials": True}), (30, {"commercials": False}),
           (0, {"type": "movies"}), (30, {"type": "movies"})]


def worker(a, b, old_house):
    sys.argv = ["between_check"]
    sys.path.insert(0, HERE)
    import between_check as bc
    if old_house:                       # its _house_fill alone, in this build
        src = open(os.path.join(old_house, "resources", "lib", "scheduler.py"), encoding="utf-8").read()
        i = src.index("    def _house_fill(")
        ns = {}
        exec("class X(object):\n" + src[i:src.index("\n    def ", i + 10)] + "\n", bc.scheduler.__dict__, ns)
        bc.scheduler.ChannelSchedule._house_fill = ns["X"].__dict__["_house_fill"]
    for seed in range(a, b):
        for n, (slot, more) in enumerate(LAYOUTS):
            _r, kw = bc.lineup(seed)
            for what in ("plan", "refresh", "change"):
                if what != "plan" and not old_house and "CB42_FULL" not in os.environ:
                    continue                # (only against the build with the same _house_fill)
                s = bc.plan(None, slot=slot, **dict(kw, **more))
                if what != "plan":
                    now = random.Random("%d %d %s" % (seed, n, what)).uniform(bc.T0 + 60, s.data["until"] - 3600)
                    if what == "change":
                        s.ch["sources"] = bc.tvs(bc.SHOWS[-1]["title"])     # one show left
                    else:
                        s.cut(now)
                    s.ensure(now)
                print(json.dumps([seed, n, bool(bc.CLIPS.get("ids")), s.data["entries"],
                                  [{k: v for k, v in x.items() if k != "cf"} for x in s.data["blocks"]], s.data["state"]["last"], what]))
    bad = [m for lv, m in bc.LOG if lv == 3]
    if bad:
        print(json.dumps(["errors", bad[:3]]))


def leftovers(items):
    """The items without those that the next one replaces from its very start, and how many those were."""
    keep = [x for x, y in zip(items, items[1:] + [None]) if y is None or abs(x["s"] - y["s"]) > 0.0015]
    return keep, len(items) - len(keep)


def plans(root, a, b, old_house="", full=False):
    env = dict(os.environ, CB42_REPO=os.path.abspath(root), CB42_OLD_HOUSE=old_house, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    if full:
        env["CB42_FULL"] = "1"
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--worker", str(a), str(b)], env=env, stdout=subprocess.PIPE)


def main():
    old = sys.argv[1]
    a, b = (int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0-20").split("-"))
    if old.endswith(".zip"):
        d = tempfile.mkdtemp(prefix="cb42-ab-")
        zipfile.ZipFile(old).extractall(d)
        old = os.path.join(d, "script.cablebox42")
    runs = [plans(old, a, b, full=True), plans(REPO, a, b), plans(REPO, a, b, os.path.abspath(old))]
    out = [[json.loads(x) for x in r.communicate()[0].decode("utf-8").splitlines()] for r in runs]
    bad = any(r.returncode for r in runs) or any(x[0] == "errors" for o in out for x in o) or not out[0]
    olds = {tuple(x[:2] + x[6:]): x for x in out[0]}
    for name, new, strict in (("this build", out[1], False), ("this build with the old _house_fill", [x for x in out[2] if x[6] == "plan"], True)):
        differ = {}
        for y in new:
            x = olds[tuple(y[:2] + y[6:])]
            n = sum(p != q for p, q in zip(x[3], y[3])) + abs(len(x[3]) - len(y[3])) + (x[4] != y[4]) + (x[5] != y[5])
            row = differ.setdefault((x[1], x[2]), [0, 0, 0, 0])
            row[0] += 1
            row[1] += len(x[3])
            row[2] += bool(n)
            row[3] += n
        print("== %s against %s" % (name, sys.argv[1]))
        for (n, ids), row in sorted(differ.items()):
            slot, more = LAYOUTS[n]
            print("  %-12s %-24s %-12s %3d plans, %6d entries: %d plans, %d entries differ" % (
                ("%d min" % slot if slot else "no clock"), more or "", "ID clips" if ids else "no ID clips", *row))
            bad = bad or bool(row[2] and (strict or not ids))
        bad = bad or len(out[0]) != 3 * len(new)
    print("== after a refresh, with the old _house_fill")
    rows, first = {}, []
    for y in out[2]:
        if y[6] == "plan":
            continue
        x = olds[tuple(y[:2] + y[6:])]
        (xe, le), (xb, lb) = leftovers(x[3]), leftovers(x[4])
        mine = leftovers(y[3])[1] + leftovers(y[4])[1]
        d = [(p, q) for p, q in zip(xe, y[3]) if p != q]
        n = len(d) + abs(len(xe) - len(y[3])) + sum(p != q for p, q in zip(xb, y[4])) + abs(len(xb) - len(y[4])) + (x[5] != y[5])
        if n:
            first.append((y[0], LAYOUTS[y[1]], y[6], n, d[:1]))
        row = rows.setdefault((bool(LAYOUTS[y[1]][0]), y[6]), [0] * 8)
        for i, v in enumerate((1, len(x[3]), bool(le or lb), le, lb, mine, bool(n), n)):
            row[i] += v
    for (clock, what), row in sorted(rows.items()):
        print("  %-14s %-8s %4d plans, %6d entries: leftovers in %d old plans (%d entries, %d blocks), in this build %d; "
              "else %d plans, %d entries differ" % (("on a clock" if clock else "no clock, Off", what) + tuple(row)))
        bad = bad or bool(row[5] or row[7] or (clock and row[2]))
    for f in first[:6]:
        print("    differs:", f)
    print("FAIL" if bad else "PASS: Off and clocked channels plan as before, but for the station ID first in house breaks and the leftovers")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(int(sys.argv[2]), int(sys.argv[3]), os.environ.get("CB42_OLD_HOUSE"))
    else:
        sys.exit(main())
