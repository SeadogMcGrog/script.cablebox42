"""Protocol-agnostic shared schedule coordination over Kodi VFS (nfs://, smb://, local).

Layout directly under ``<share_root>`` (each profile points to its own folder):
    clients.json                          Registry of clients and priorities for this profile
    channels.json                         Shared channel list for this profile
    schedules/<file>.json                 Shared schedule files for this profile
    meta.json                             Last refresh timestamp / owner / version
    refresh_lock.json                     Expiring lease held by the active refresher
    heartbeats/<client_id>.json           Active client presence & session start time

Everything is opt-in and degrades safely to the client's local cache when the
share is unreachable.
"""
import json
import os
import re
import socket
import time

try:
    import xbmc
except ImportError:
    xbmc = None

try:
    import xbmcvfs
except ImportError:
    xbmcvfs = None

from . import kodiutil as K


DEFAULT_REFRESH_INTERVAL_S = 6 * 3600    # 6 hours between scheduled refreshes
DEFAULT_HEARTBEAT_TTL_S = 180            # ignore heartbeats older than 3 minutes
DEFAULT_LEASE_TTL_S = 300                # 5 minute lock lease before takeover
DEFAULT_GRACE_WINDOW_S = 8               # wait so higher-priority clients can join

SYNC_FILES = (
    "channels.json",
    "assign.json",
    "chapters.json",
    "codecs.json",
    "durations.json",
    "episode_labels.json",
    "extras.json",
    "never_air.json",
    "series.json",
    "skipped.json",
    "library.gen",
    "applied.json",
)

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_name(name, fallback="default"):
    """Return a filesystem/VFS-safe directory name for a profile or client id."""
    cleaned = _SAFE_NAME.sub("_", (name or "").strip()).strip("._-")
    return cleaned or fallback


def vfs_join(base, *parts):
    """Join path segments preserving Kodi VFS URL schemes (nfs://, smb://)."""
    base = (base or "").rstrip("/\\")
    if "://" in base:
        clean = [p.strip("/\\") for p in parts if p]
        return "/".join([base] + clean)
    return os.path.join(base, *parts)


def current_profile_name(override=""):
    """Return the sanitized active Kodi profile name."""
    if override and override.strip():
        return sanitize_name(override)
    if xbmc is not None:
        try:
            label = xbmc.getInfoLabel("System.ProfileName")
            if label:
                return sanitize_name(label)
        except Exception:
            pass
    return "master"


def load_config():
    """Read shared-schedule settings from Kodi add-on settings."""
    try:
        enabled = K.ADDON.getSettingBool("shared_schedule_enabled")
    except Exception:
        enabled = K.ADDON.getSetting("shared_schedule_enabled").lower() == "true"
    root = (K.ADDON.getSetting("shared_schedule_path") or "").strip()
    raw_id = (K.ADDON.getSetting("shared_client_id") or "").strip()
    if not raw_id:
        try:
            raw_id = socket.gethostname()
        except Exception:
            raw_id = ""
    client_id = sanitize_name(raw_id, fallback="client")
    profile_override = (K.ADDON.getSetting("shared_profile_override") or "").strip()
    try:
        priority = int(K.ADDON.getSetting("shared_client_priority") or 0)
    except (TypeError, ValueError):
        priority = 0
    try:
        grace_s = int(K.ADDON.getSetting("shared_election_grace") or DEFAULT_GRACE_WINDOW_S)
    except (TypeError, ValueError):
        grace_s = DEFAULT_GRACE_WINDOW_S
    try:
        lease_s = int(K.ADDON.getSetting("shared_lease_ttl") or DEFAULT_LEASE_TTL_S)
    except (TypeError, ValueError):
        lease_s = DEFAULT_LEASE_TTL_S
    return {
        "enabled": bool(enabled and root),
        "root": root,
        "client_id": client_id,
        "priority": priority,
        "profile": current_profile_name(profile_override),
        "grace_s": max(0, grace_s),
        "lease_s": max(30, lease_s),
        "heartbeat_ttl_s": DEFAULT_HEARTBEAT_TTL_S,
        "refresh_interval_s": DEFAULT_REFRESH_INTERVAL_S,
    }


# ---------------------------------------------------------------- VFS helpers

def _exists(path):
    if xbmcvfs is not None and "://" in path:
        return bool(xbmcvfs.exists(path))
    return os.path.exists(path)


def _mtime(path):
    """Return file modification time as float seconds, or 0.0 if missing/unavailable."""
    try:
        if xbmcvfs is not None and "://" in path:
            return float(xbmcvfs.Stat(path).st_mtime())
        return float(os.path.getmtime(path))
    except Exception:
        return 0.0


def _is_blank_data(text, filename=""):
    """Return True if file content is empty or represents a blank/unpopulated database."""
    stripped = (text or "").strip()
    if not stripped or stripped in ("{}", "[]", "null"):
        return True
    if filename == "channels.json":
        try:
            data = json.loads(stripped)
            if isinstance(data, list):
                return len(data) == 0
            if isinstance(data, dict):
                chans = data.get("channels")
                if chans is None or (isinstance(chans, list) and len(chans) == 0):
                    return len(data) == 0 or "channels" in data
        except Exception:
            return False
    return False


def _sync_direction(lp, rp, l_mt, r_mt, filename=""):
    """Decide whether to 'push', 'pull', or None for a single file pair.

    Non-blank data always beats blank/empty data regardless of mtime, so a
    brand-new client cannot overwrite a populated shared copy.
    """
    has_l = l_mt > 0
    has_r = r_mt > 0
    if not has_l and not has_r:
        return None
    if has_l and not has_r:
        return "push"
    if has_r and not has_l:
        return "pull"
    l_blank = _is_blank_data(_read_text(lp), filename)
    r_blank = _is_blank_data(_read_text(rp), filename)
    if l_blank and not r_blank:
        return "pull"
    if r_blank and not l_blank:
        return "push"
    if l_mt > r_mt + 1.0:
        return "push"
    if r_mt > l_mt + 1.0:
        return "pull"
    return None


def _mkdirs(path):
    if xbmcvfs is not None and "://" in path:
        return bool(xbmcvfs.mkdirs(path))
    os.makedirs(path, exist_ok=True)
    return True


def _listdir(path):
    if xbmcvfs is not None and "://" in path:
        try:
            dirs, files = xbmcvfs.listdir(path)
            return list(dirs), list(files)
        except Exception:
            return [], []
    try:
        entries = os.listdir(path)
    except OSError:
        return [], []
    dirs, files = [], []
    for name in entries:
        full = os.path.join(path, name)
        (dirs if os.path.isdir(full) else files).append(name)
    return dirs, files


def _read_text(path):
    if xbmcvfs is not None and "://" in path:
        f = xbmcvfs.File(path, "r")
        try:
            return f.read()
        finally:
            f.close()
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _write_text(path, text):
    if xbmcvfs is not None and "://" in path:
        f = xbmcvfs.File(path, "w")
        try:
            return bool(f.write(text))
        finally:
            f.close()
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return True


def read_json(path, default=None):
    try:
        if not _exists(path):
            return default
        raw = _read_text(path)
        return json.loads(raw) if raw else default
    except Exception:
        return default


def write_json(path, data):
    return _write_text(path, json.dumps(data, indent=2, sort_keys=True))


# ---------------------------------------------------------------- registry & election

def load_clients_registry(root, profile):
    """Return the per-profile ``clients.json`` mapping keyed by client_id."""
    data = read_json(vfs_join(profile_dir(root, profile), "clients.json"), default={})
    if not isinstance(data, dict):
        return {}
    clients = data.get("clients", data)
    return clients if isinstance(clients, dict) else {}


def register_client_if_missing(root, profile, client_id, priority=0, now=None):
    """Ensure ``client_id`` exists in this profile's ``clients.json`` without overwriting existing entries."""
    now = time.time() if now is None else now
    cid = sanitize_name(client_id)
    pdir = profile_dir(root, profile)
    path = vfs_join(pdir, "clients.json")
    data = read_json(path, default={})
    if not isinstance(data, dict):
        data = {}
    clients = data.get("clients")
    if not isinstance(clients, dict):
        clients = {}
        data["clients"] = clients
    if cid in clients:
        return clients, False
    _mkdirs(pdir)
    clients[cid] = {
        "priority": int(priority),
        "first_seen": float(now),
    }
    write_json(path, data)
    return clients, True


def effective_client_info(registry, client_id, fallback_priority=0, profile=None):
    """Return (allowed, priority) for ``client_id`` on ``profile``."""
    entry = registry.get(client_id) if isinstance(registry, dict) else None
    if not isinstance(entry, dict):
        return True, int(fallback_priority)
    allowed_profiles = entry.get("profiles")
    if profile and isinstance(allowed_profiles, list) and allowed_profiles:
        safe_allowed = {sanitize_name(p) for p in allowed_profiles}
        if sanitize_name(profile) not in safe_allowed:
            return False, int(entry.get("priority", fallback_priority))
    return True, int(entry.get("priority", fallback_priority))


def profile_dir(root, profile=None):
    return (root or "").rstrip("/\\")


def write_heartbeat(root, profile, client_id, priority, started_at, now=None):
    now = time.time() if now is None else now
    hb_dir = vfs_join(profile_dir(root, profile), "heartbeats")
    _mkdirs(hb_dir)
    payload = {
        "client_id": sanitize_name(client_id),
        "priority": int(priority),
        "started_at": float(started_at),
        "updated_at": float(now),
        "profile": sanitize_name(profile),
    }
    return write_json(vfs_join(hb_dir, payload["client_id"] + ".json"), payload)


def active_heartbeats(root, profile, now=None, ttl_s=DEFAULT_HEARTBEAT_TTL_S, registry=None):
    """Return list of non-stale heartbeat dicts eligible for ``profile``."""
    now = time.time() if now is None else now
    hb_dir = vfs_join(profile_dir(root, profile), "heartbeats")
    _dirs, files = _listdir(hb_dir)
    active = []
    for name in files:
        if not name.endswith(".json"):
            continue
        hb = read_json(vfs_join(hb_dir, name))
        if not isinstance(hb, dict):
            continue
        updated_at = float(hb.get("updated_at", 0))
        if now - updated_at > ttl_s:
            continue
        cid = sanitize_name(hb.get("client_id", name[:-5]))
        allowed, prio = effective_client_info(
            registry, cid, fallback_priority=hb.get("priority", 0), profile=profile
        )
        if not allowed:
            continue
        entry = dict(hb)
        entry["client_id"] = cid
        entry["priority"] = prio
        active.append(entry)
    return active


def elect_refresher(heartbeats):
    """Pick the winning client dict from active heartbeats.

    Tie-break order:
      1. Highest priority tier
      2. Longest active session (earliest ``started_at``)
      3. Lexicographically smallest ``client_id``
    """
    if not heartbeats:
        return None
    return min(
        heartbeats,
        key=lambda hb: (
            -int(hb.get("priority", 0)),
            float(hb.get("started_at", 0)),
            str(hb.get("client_id", "")),
        ),
    )


def is_refresh_due(root, profile, now=None, interval_s=DEFAULT_REFRESH_INTERVAL_S):
    now = time.time() if now is None else now
    meta = read_json(vfs_join(profile_dir(root, profile), "meta.json"), default={})
    if not isinstance(meta, dict):
        return True
    last_at = float(meta.get("last_refresh_at", 0) or 0)
    if last_at <= 0:
        return True
    return (now - last_at) >= interval_s


def try_acquire_lock(root, profile, client_id, priority, now=None, lease_s=DEFAULT_LEASE_TTL_S):
    """Acquire or renew the expiring refresh lease. Returns True if held by ``client_id``."""
    now = time.time() if now is None else now
    pdir = profile_dir(root, profile)
    _mkdirs(pdir)
    lock_path = vfs_join(pdir, "refresh_lock.json")
    current = read_json(lock_path)
    if isinstance(current, dict):
        holder = current.get("holder")
        expires_at = float(current.get("expires_at", 0) or 0)
        if holder and holder != client_id and expires_at > now:
            return False
    write_json(lock_path, {
        "holder": client_id,
        "priority": int(priority),
        "acquired_at": float(now),
        "expires_at": float(now + lease_s),
    })
    verify = read_json(lock_path)
    return isinstance(verify, dict) and verify.get("holder") == client_id


def release_lock(root, profile, client_id, refreshed=False, now=None):
    now = time.time() if now is None else now
    pdir = profile_dir(root, profile)
    lock_path = vfs_join(pdir, "refresh_lock.json")
    current = read_json(lock_path)
    if isinstance(current, dict) and current.get("holder") == client_id:
        write_json(lock_path, {
            "holder": None,
            "priority": 0,
            "acquired_at": 0,
            "expires_at": 0,
        })
    if refreshed:
        meta_path = vfs_join(pdir, "meta.json")
        meta = read_json(meta_path, default={})
        if not isinstance(meta, dict):
            meta = {}
        meta["last_refresh_at"] = float(now)
        meta["last_refreshed_by"] = client_id
        meta["version"] = int(meta.get("version", 0)) + 1
        write_json(meta_path, meta)


# ---------------------------------------------------------------- sync helpers

def pull_to_local(root, profile, local_profile_dir=None, local_schedule_dir=None):
    """Copy shared ``channels.json`` and ``schedules/*.json`` into local cache."""
    local_profile_dir = local_profile_dir or K.PROFILE
    local_schedule_dir = local_schedule_dir or K.SCHEDULE_DIR
    pdir = profile_dir(root, profile)
    copied = 0
    try:
        ch_remote = vfs_join(pdir, "channels.json")
        if _exists(ch_remote):
            os.makedirs(local_profile_dir, exist_ok=True)
            _write_text(os.path.join(local_profile_dir, "channels.json"), _read_text(ch_remote))
            copied += 1
        sched_remote = vfs_join(pdir, "schedules")
        _dirs, files = _listdir(sched_remote)
        if files:
            os.makedirs(local_schedule_dir, exist_ok=True)
            for name in files:
                if not name.endswith(".json"):
                    continue
                content = _read_text(vfs_join(sched_remote, name))
                _write_text(os.path.join(local_schedule_dir, name), content)
                copied += 1
    except Exception as exc:
        K.log_err("shared schedule pull failed (using local cache): %s" % exc)
    return copied


def sync_with_remote(root, profile, local_profile_dir=None, local_schedule_dir=None):
    """Bidirectionally sync ``channels.json`` and ``schedules/*.json`` by newest mtime.

    Returns ``(pulled, pushed)`` counts. Safe to call in the background: if the
    share is unreachable, local files are left untouched.
    """
    local_profile_dir = local_profile_dir or K.PROFILE
    local_schedule_dir = local_schedule_dir or K.SCHEDULE_DIR
    pdir = profile_dir(root, profile)
    pulled = 0
    pushed = 0
    try:
        _mkdirs(pdir)
        # 1. top-level shared library / programming files
        for name in SYNC_FILES:
            lp = os.path.join(local_profile_dir, name)
            rp = vfs_join(pdir, name)
            action = _sync_direction(lp, rp, _mtime(lp), _mtime(rp), filename=name)
            if action == "push":
                _write_text(rp, _read_text(lp))
                pushed += 1
            elif action == "pull":
                os.makedirs(local_profile_dir, exist_ok=True)
                _write_text(lp, _read_text(rp))
                pulled += 1

        # 2. schedules/*.json
        sched_remote = vfs_join(pdir, "schedules")
        _dirs, remote_files = _listdir(sched_remote)
        remote_set = {n for n in remote_files if n.endswith(".json")}
        local_set = set()
        if os.path.isdir(local_schedule_dir):
            local_set = {
                n for n in os.listdir(local_schedule_dir)
                if n.endswith(".json") and os.path.isfile(os.path.join(local_schedule_dir, n))
            }
        all_names = sorted(local_set | remote_set)
        if all_names:
            os.makedirs(local_schedule_dir, exist_ok=True)
            _mkdirs(sched_remote)
        for name in all_names:
            lp = os.path.join(local_schedule_dir, name)
            rp = vfs_join(sched_remote, name)
            lm = _mtime(lp) if name in local_set else 0.0
            rm = _mtime(rp) if name in remote_set else 0.0
            action = _sync_direction(lp, rp, lm, rm, filename=name)
            if action == "push":
                _write_text(rp, _read_text(lp))
                pushed += 1
            elif action == "pull":
                _write_text(lp, _read_text(rp))
                pulled += 1
    except Exception as exc:
        K.log_err("shared schedule sync failed (using local cache): %s" % exc)
    if pulled or pushed:
        try:
            K.log("shared schedule sync: pulled %d, pushed %d file(s)" % (pulled, pushed),
                  xbmc.LOGINFO if xbmc is not None else 1)
        except Exception:
            pass
    return pulled, pushed
