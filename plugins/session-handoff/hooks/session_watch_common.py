# Common helpers for the session-handoff hook (stdlib only).
import json
import os
import re
import time
import uuid

HOME = os.path.expanduser("~")
BASE_DIR = os.path.join(HOME, ".codebuddy", "session-handoff")
STATE_DIR = os.path.join(BASE_DIR, "state")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
CALIBRATION_PATH = os.path.join(BASE_DIR, "calibration.json")
MODEL_CACHE_PATH = os.path.join(BASE_DIR, "model_cache.json")
DEBUG_LOG_PATH = os.path.join(BASE_DIR, "debug.log")
LOCAL_STORAGE_DIR = os.path.join(HOME, ".codebuddy", "local_storage")

DEFAULTS = {
    "disabled": False,
    "warn_buffer_ratio": 0.85,
    "default_compact_ratio": 0.5,
    "context_window_overrides": {},
    "default_context_window": None,
}

STATE_TTL_SECONDS = 7 * 24 * 3600
MODEL_CACHE_TTL_SECONDS = 24 * 3600
MAX_USER_TEXTS = 80
COMMAND_RE = re.compile(r"^\s*/(start-task|end-task)\b(.*)", re.S)
AT_COMMAND_RE = re.compile(r"^\s*@command://(start-task|end-task)\b(.*)", re.S)


# ---------------------------------------------------------------------------
# JSON / state helpers
# ---------------------------------------------------------------------------

def debug_log(message):
    if not os.environ.get("CODEBUDDY_SESSION_HANDOFF_DEBUG"):
        return
    try:
        os.makedirs(BASE_DIR, exist_ok=True)
        with open(DEBUG_LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write("[%d] %s\n" % (int(time.time()), message))
    except OSError:
        pass


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as handle:
            return json.load(handle)
    except Exception:
        return default


def save_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%d.%s.tmp" % (path, os.getpid(), uuid.uuid4().hex[:8])
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        pass


def _positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def load_config():
    cfg = dict(DEFAULTS)
    raw = load_json(CONFIG_PATH, {})
    if not isinstance(raw, dict):
        return cfg
    if isinstance(raw.get("disabled"), bool):
        cfg["disabled"] = raw["disabled"]
    for key in ("warn_buffer_ratio", "default_compact_ratio"):
        value = raw.get(key)
        if _positive_number(value) and float(value) <= 1:
            cfg[key] = float(value)
    default_window = raw.get("default_context_window")
    if _positive_number(default_window):
        cfg["default_context_window"] = int(default_window)
    overrides = raw.get("context_window_overrides")
    if isinstance(overrides, dict):
        cfg["context_window_overrides"] = {
            str(k): int(v) for k, v in overrides.items() if _positive_number(v)
        }
    return cfg


def state_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_id or "unknown"))[:120]
    return os.path.join(STATE_DIR, safe + ".json")


def load_state(session_id):
    data = load_json(state_path(session_id), {})
    if not isinstance(data, dict):
        data = {}
    return {
        "warned": bool(data.get("warned")),
        "compacted_pending": bool(data.get("compacted_pending")),
        "max_seen_tokens": _safe_int(data.get("max_seen_tokens"), 0),
        "task_session_active": bool(data.get("task_session_active")),
        "task_doc": data.get("task_doc") if isinstance(data.get("task_doc"), str) else "",
        "updated_at": _safe_int(data.get("updated_at"), 0),
    }


def save_state(session_id, state):
    save_json(state_path(session_id), state)


def prune_states():
    try:
        now = time.time()
        for name in os.listdir(STATE_DIR):
            if not name.endswith(".json"):
                continue
            path = os.path.join(STATE_DIR, name)
            try:
                if now - os.path.getmtime(path) > STATE_TTL_SECONDS:
                    os.remove(path)
            except OSError:
                pass
    except OSError:
        pass
