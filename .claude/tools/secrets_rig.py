"""No login or key in kodi.log's CableBox lines, on a real Kodi (inside the rig, python3; about a minute):

    secrets_rig.py run [--keep]     PASS/FAIL; every line with a secret, CableBox's and Kodi's own apart (Kodi's don't fail)
    secrets_rig.py restore          the lineup, settings and video library as they were (run does it too, unless --keep)

A web server on this machine (HTTP and WebDAV, with logins) and a lineup of four channels, all secrets made up:
  20  episodes that are .strm files: http://127.0.0.1/live/USER/PASS/ep1.mp4?api_key=KEY (plays)
  21  a folder of films on dav://USER:PASS@...; the commercials folder is there too (plays)
  22  a planned programme on smb://USER:PASS@... that isn't there
  23  the same with an unencoded "/" in the password
then the server stops and 20 and 21 are tuned again: files that can't be opened.  mask_check.py has the paths and screens."""
import base64
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, quote

P = "/root/.kodi"
DATA = P + "/userdata/addon_data/script.cablebox42"
DB = P + "/userdata/Database"
LOG = P + "/temp/kodi.log"
KEPT = "/root/test/secrets.before"
SHOW = "/root/library/tv/Strm Show"
CLIP = "/root/library/strm_clip.mp4"
PORT = 8099
SECRETS = ("fakeuser1", "FAKEPASS2", "FAKEKEY3", "fakeuser4", "FAKEPASS5", "fakeuser6", "FAKEPASS7", "FAKE8", "PASS9")
STRM = "http://127.0.0.1:%d/live/fakeuser1/FAKEPASS2/ep%%d.mp4?api_key=FAKEKEY3" % PORT
DAV = "dav://fakeuser6:FAKEPASS7@127.0.0.1:%d/" % PORT
GONE = {"gone0022": "smb://fakeuser4:FAKEPASS5@127.0.0.1/tv/Gone Show/Gone.S01E01.mkv",
        "gone0023": "smb://fakeuser4:FAKE8/PASS9@127.0.0.1/tv/Gone Show/Gone.S01E02.mkv"}
ROOTS = {"/films/": "/root/library/films/", "/ads/": "/root/library/ads/"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def local(self):
        path = unquote(self.path.split("?")[0])
        if path.startswith("/live/"):
            return CLIP if path.startswith("/live/fakeuser1/FAKEPASS2/") and "api_key=FAKEKEY3" in self.path else None
        want = "Basic " + base64.b64encode(b"fakeuser6:FAKEPASS7").decode()
        if self.headers.get("Authorization") != want:
            return 401
        for top, folder in ROOTS.items():
            if (path + "/").startswith(top):
                return os.path.normpath(folder + path[len(top):])
        return None

    def answer(self, code, body=b"", **head):
        self.send_response(code)
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_PROPFIND(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        f = self.local()
        if f == 401:
            return self.answer(401, WWW_Authenticate='Basic realm="x"')
        if not f or not os.path.exists(f):
            return self.answer(404)
        base = unquote(self.path)
        names = [""] + (sorted(os.listdir(f)) if os.path.isdir(f) and self.headers.get("Depth") != "0" else [])
        out = '<?xml version="1.0" encoding="utf-8"?><D:multistatus xmlns:D="DAV:">'
        for n in names:
            x = os.path.join(f, n) if n else f
            href = quote(base.rstrip("/") + "/" + n if n else base)
            kind = "<D:collection/>" if os.path.isdir(x) else ""
            out += ("<D:response><D:href>%s</D:href><D:propstat><D:prop><D:resourcetype>%s</D:resourcetype><D:getcontentlength>%d"
                    "</D:getcontentlength></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>"
                    % (href, kind, os.path.getsize(x)))
        self.answer(207, (out + "</D:multistatus>").encode(), Content_Type="application/xml")

    def do_GET(self):
        f = self.local()
        if f == 401:
            return self.answer(401, WWW_Authenticate='Basic realm="x"')
        if not f or not os.path.isfile(f):
            return self.answer(404)
        size = os.path.getsize(f)
        m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        a, b = (int(m.group(1)), int(m.group(2) or size - 1)) if m else (0, size - 1)
        if a >= size:
            return self.answer(416)
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        if m:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
        self.end_headers()
        if self.command != "HEAD":
            with open(f, "rb") as h:
                h.seek(a)
                left = b - a + 1
                while left > 0:
                    got = h.read(min(1 << 18, left))
                    if not got:
                        break
                    self.wfile.write(got)
                    left -= len(got)

    do_HEAD = do_GET


def serve():
    ThreadingHTTPServer.handle_error = lambda *a: None       # Kodi hung up: nothing to say
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


def rpc(method, **params):
    """Kodi's answer on port 9090 ({} when it isn't up); what it announces in between is left out."""
    try:
        with socket.create_connection(("127.0.0.1", 9090), 2) as k:
            k.settimeout(5)
            k.sendall(json.dumps({"jsonrpc": "2.0", "id": 7, "method": method, "params": params}).encode())
            text = ""
            while True:
                text += k.recv(65536).decode("utf-8", "replace")
                while text:
                    try:
                        d, n = json.JSONDecoder().raw_decode(text)
                    except ValueError:
                        break
                    if d.get("id") == 7:
                        return d.get("result") or {}
                    text = text[n:].lstrip()
    except OSError:
        return {}


def send(action):
    subprocess.call(["kodi-send", "--action=" + action], stdout=subprocess.DEVNULL)


def running():
    return subprocess.call(["pgrep", "-x", "kodi.bin"], stdout=subprocess.DEVNULL) == 0


def until(what, test, secs):
    end = time.time() + secs
    while time.time() < end:
        x = test()
        if x:
            return x
        time.sleep(0.5)
    print("   (no %s after %d s)" % (what, secs), flush=True)
    return None


def stop():
    if running():
        send("Quit")
        if not until("quit", lambda: not running(), 20):
            subprocess.call(["pkill", "-9", "-x", "kodi.bin"])


def start():
    subprocess.call(["/root/start.sh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until("Kodi", lambda: rpc("JSONRPC.Version"), 60)


def restore():
    if not os.path.isdir(KEPT):
        return print("nothing to restore")
    stop()
    shutil.rmtree(DATA)
    shutil.copytree(KEPT + "/data", DATA)
    for f in glob.glob(DB + "/MyVideos*"):
        os.remove(f)
    for f in glob.glob(KEPT + "/MyVideos*"):
        shutil.copy2(f, DB)
    shutil.rmtree(SHOW, ignore_errors=True)
    if os.path.exists(CLIP):
        os.remove(CLIP)
    shutil.rmtree(KEPT)
    start()
    print("restored: lineup, settings, video library")


def setup():
    if os.path.isdir(KEPT):
        sys.exit("an earlier run was not restored: secrets_rig.py restore")
    stop()
    os.makedirs(KEPT)
    shutil.copytree(DATA, KEPT + "/data")
    for f in glob.glob(DB + "/MyVideos*"):
        shutil.copy2(f, KEPT)
    subprocess.check_call("ffmpeg -loglevel error -y -f lavfi -i color=c=navy:s=320x240:r=5:d=1320 -f lavfi -i sine=frequency=500:duration=1320 "
                          "-c:v libx264 -preset ultrafast -crf 40 -g 20 -c:a aac -b:a 32k -movflags +faststart".split() + [CLIP])
    os.makedirs(SHOW, exist_ok=True)
    with open(SHOW + "/tvshow.nfo", "w") as f:
        f.write("<tvshow><title>Strm Show</title><genre>Strm Test</genre><studio>Test</studio><plot>Streams.</plot></tvshow>\n")
    for n in range(1, 5):
        with open("%s/Strm Show S01E0%d.strm" % (SHOW, n), "w") as f:
            f.write(STRM % n + "\n")
        with open("%s/Strm Show S01E0%d.nfo" % (SHOW, n), "w") as f:
            f.write("<episodedetails><title>Stream %d</title><season>1</season><episode>%d</episode><runtime>22</runtime><fileinfo>"
                    "<streamdetails><video><codec>h264</codec><durationinseconds>1320</durationinseconds></video></streamdetails>"
                    "</fileinfo></episodedetails>\n" % (n, n))


def lineup():
    """Written once the show is in Kodi's library: a channel that finds nothing of its own airs other shows."""
    base = {"dayparts": [], "offair": [], "slots": [], "commercials": False, "type": "network", "slot": 0}     # back to back
    chans = [dict(base, id="strm0020", number=20, name="Streams", callsign="STR", sources=[{"type": "tvgenre", "value": "Strm Test"}]),
             dict(base, id="davf0021", number=21, name="Dav Films", callsign="DAV", slot=30, commercials=True,
                  sources=[{"type": "folder", "path": DAV + "films/", "mode": "sequential"}])]
    chans += [dict(base, id=i, number=int(i[-2:]), name="Gone %s" % i[-2:], callsign="GO" + i[-1],
                   sources=[{"type": "tvgenre", "value": "Comedy"}]) for i in sorted(GONE)]
    json.dump({"version": 2, "channels": chans}, open(DATA + "/channels.json", "w"))
    shutil.rmtree(DATA + "/schedules", ignore_errors=True)
    for f in ("series.json", "calendar.json", "unplayable.json"):
        if os.path.exists(DATA + "/" + f):
            os.remove(DATA + "/" + f)
    s = open(DATA + "/settings.xml", encoding="utf-8").read()
    s = re.sub(r'\s*<setting id="(commercials_path|bumps_path|stations_folder)"[^>]*?(/>|>.*?</setting>)', "", s)
    s = s.replace("</settings>", '    <setting id="commercials_path">%sads/</setting>\n</settings>' % DAV)
    open(DATA + "/settings.xml", "w", encoding="utf-8").write(s)


def plan(cid):
    try:
        return json.load(open("%s/schedules/%s.json" % (DATA, cid)))
    except (OSError, ValueError):
        return {}


def logged(what):
    """CableBox wrote this in the log of the Kodi that runs."""
    return any(what in x for x in open(LOG, encoding="utf-8", errors="replace") if "[script.cablebox42]" in x)


def watch(num, line, want=""):
    """The channel on the TV (turned on if it's off, else its number typed), until Kodi plays what's wanted and
    CableBox logged the line ("": none to wait for); False if one of them doesn't come."""
    if ON:
        for d in str(num):
            send("Number" + d)
    else:
        send("RunScript(script.cablebox42,watch,%d)" % num)
        ON.append(num)
    now = lambda: rpc("Player.GetItem", playerid=1, properties=["file"]).get("item", {}).get("file", "")
    got = until("channel %d playing %s" % (num, want), lambda: want in now(), 25) if want else True
    if line:
        got = until("log line: " + line, lambda: logged(line), 25) and got
    time.sleep(1.5)                          # what comes right after it
    print("channel %d: %s" % (num, now() or "nothing plays"), flush=True)
    return bool(got)


ON = []
HEAD = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+ T:\d+ ")


def report():
    """Lines with a secret; a line without a time stamp belongs to the one before (a traceback)."""
    ours, kodi, total, head = [], {}, 0, ""
    for line in open(LOG, encoding="utf-8", errors="replace"):
        if HEAD.match(line):
            head = line
        mine = "[script.cablebox42]" in head
        total += mine
        if any(x.lower() in unquote(unquote(line)).lower() for x in SECRETS):
            if mine:
                ours.append(line.rstrip())
            else:
                what = re.sub(r"^\S+ \S+ T:\d+\s+", "", line.strip() if HEAD.match(line) else "(continued) " + line.strip())
                k = re.sub(r"\d+", "#", re.split(r"(?:[a-z]+://|[a-z]+%3a%2f%2f)", what, flags=re.I)[0])[:90]
                kodi.setdefault(k, []).append(what[:230])
    return ours, kodi, total


def run(keep):
    fails = []
    setup()
    server = subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve"])
    try:
        start()
        send("UpdateLibrary(video,/root/library/tv/)")
        until("Strm Show in the library", lambda: any(t["label"] == "Strm Show" for t in rpc("VideoLibrary.GetTVShows").get("tvshows", []))
              and not rpc("XBMC.GetInfoBooleans", booleans=["Library.IsScanningVideo"]).get("Library.IsScanningVideo"), 40)
        stop()
        lineup()
        start()
        until("plans", lambda: all(plan(i).get("entries") for i in ["strm0020", "davf0021"] + list(GONE)), 60)
        done = [watch(20, "Captions at programme start", "Strm Show"),
                watch(21, "", "127.0.0.1:%d/" % PORT)]
        stop()
        ON.clear()
        t = time.time()
        for cid, path in GONE.items():       # what is on now (and the rest of its slot) has gone missing
            d = plan(cid)
            b = next(b for b in d["blocks"] if b["s"] <= t < b["e"])
            for e in d["entries"]:
                if b["s"] <= e["s"] < b["e"] and e["k"] == "show":
                    e["p"] = path
            json.dump(d, open("%s/schedules/%s.json" % (DATA, cid), "w"))
        first = report()                     # Kodi starts a new log
        start()
        done += [watch(int(cid[-2:]), "Missing file, skipped", "/") and logged(GONE[cid].rsplit("/", 1)[-1])
                 for cid in sorted(GONE)]
        server.terminate()
        time.sleep(1)
        done += [watch(20, "Couldn't play /root/library/tv/Strm Show"), watch(21, "Couldn't play dav")]
        send("RunScript(script.cablebox42,menu)")
        time.sleep(3)
        second = report()
        if not all(done):
            fails.append("a step didn't happen: %s" % done)
        ours, kodi = first[0] + second[0], first[1]
        for k, v in second[1].items():
            kodi.setdefault(k, []).extend(v)
        print("\nCableBox lines: %d in two logs; with a secret: %d" % (first[2] + second[2], len(ours)))
        for x in ours[:20]:
            print("   " + x[:300])
        print("masked in CableBox's lines:")
        seen = {}
        for f in (P + "/temp/kodi.old.log", LOG):
            for line in open(f, encoding="utf-8", errors="replace"):
                if "[script.cablebox42]" in line and "***" in line:
                    x = line.split("[script.cablebox42] ", 1)[-1].strip()
                    seen.setdefault(re.sub(r"[\d.]+", "#", x)[:60], x)
        for x in list(seen.values())[:25]:
            print("   " + x[:200])
        print("\nKodi's own lines with a secret: %d, of %d kinds" % (sum(len(v) for v in kodi.values()), len(kodi)))
        for k, v in sorted(kodi.items(), key=lambda x: -len(x[1]))[:30]:
            print("  %4d  %s" % (len(v), v[0]))
        if ours:
            fails.append("%d CableBox lines with a secret" % len(ours))
    finally:
        server.terminate()
        if not keep:
            restore()
    print("FAIL: " + "; ".join(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "serve":
        serve()
    elif what == "restore":
        restore()
    elif what == "run":
        sys.exit(run("--keep" in sys.argv))
    else:
        print(__doc__)
