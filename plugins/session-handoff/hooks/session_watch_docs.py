# Task document resolution, model limits and compaction ratio helpers.
import os
import time

from session_watch_common import (
    CALIBRATION_PATH,
    LOCAL_STORAGE_DIR,
    MODEL_CACHE_PATH,
    MODEL_CACHE_TTL_SECONDS,
    load_json,
    save_json,
)


# ---------------------------------------------------------------------------
# Task document resolution (Docs/*/task.md)
# ---------------------------------------------------------------------------

def _read_frontmatter(path):
    fm = {}
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as handle:
            if handle.readline().strip() != "---":
                return fm
            for _ in range(50):
                line = handle.readline()
                if not line or line.strip() == "---":
                    break
                if ":" in line:
                    key, value = line.split(":", 1)
                    fm[key.strip()] = value.strip().strip('"').strip("'")
    except Exception:
        pass
    return fm


def iter_task_docs(cwd):
    docs_dir = os.path.join(cwd, "Docs")
    docs = []
    try:
        names = sorted(os.listdir(docs_dir))
    except OSError:
        return docs
    for name in names:
        path = os.path.join(docs_dir, name, "task.md")
        if os.path.isfile(path):
            docs.append(path)
    return docs


def has_task_doc(cwd):
    return bool(iter_task_docs(cwd))


def _relative_doc(path, cwd):
    try:
        rel = os.path.relpath(path, cwd)
    except Exception:
        return ""
    rel = rel.replace(os.sep, "/")
    if rel.startswith("../") or rel == "..":
        return ""
    return rel


def _doc_sort_key(path):
    fm = _read_frontmatter(path)
    key = fm.get("updated") or ""
    if not key:
        try:
            key = str(int(os.path.getmtime(path)))
        except OSError:
            key = ""
    return key


def latest_task_doc(cwd):
    best = None
    for path in iter_task_docs(cwd):
        key = _doc_sort_key(path)
        if best is None or key > best[0]:
            best = (key, path)
    return _relative_doc(best[1], cwd) if best else ""


def _match_task_name(name, cwd):
    needle = (name or "").strip().lower()
    if not needle:
        return ""
    matches = []
    for path in iter_task_docs(cwd):
        folder = os.path.basename(os.path.dirname(path)).lower()
        fm = _read_frontmatter(path)
        task_name = str(fm.get("task") or "").lower()
        if needle in folder or needle in task_name:
            matches.append(path)
    if not matches:
        return ""
    matches.sort(key=_doc_sort_key, reverse=True)
    return _relative_doc(matches[0], cwd)


def resolve_task_doc(arg, cwd):
    arg = (arg or "").strip()
    if not arg:
        return ""
    if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in "\"'":
        arg = arg[1:-1].strip()
    if not arg:
        return ""
    candidate = arg.replace("\\", "/")
    abs_path = candidate if os.path.isabs(candidate) else os.path.join(cwd, candidate)
    if os.path.isdir(abs_path):
        abs_path = os.path.join(abs_path, "task.md")
    if os.path.isfile(abs_path):
        return _relative_doc(abs_path, cwd)
    return _match_task_name(arg, cwd)


# ---------------------------------------------------------------------------
# Model context window + compaction threshold calibration
# ---------------------------------------------------------------------------

def _find_models_list(obj, depth=0):
    if depth > 6:
        return None
    if isinstance(obj, dict):
        models = obj.get("models")
        if (isinstance(models, list) and models
                and any(isinstance(m, dict) and "maxInputTokens" in m for m in models[:5])):
            return models
        for value in obj.values():
            found = _find_models_list(value, depth + 1)
            if found:
                return found
    elif isinstance(obj, list):
        for value in obj[:20]:
            found = _find_models_list(value, depth + 1)
            if found:
                return found
    return None


def _scan_local_storage_models(model):
    result = {}
    try:
        names = [n for n in os.listdir(LOCAL_STORAGE_DIR)
                 if n.startswith("entry_") and n.endswith(".info")]
    except OSError:
        return result
    paths = [os.path.join(LOCAL_STORAGE_DIR, name) for name in names]
    try:
        paths.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    except OSError:
        pass
    for path in paths:
        data = load_json(path, None)
        if data is None:
            continue
        models = _find_models_list(data)
        if not models:
            continue
        for item in models:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                value = item.get("maxInputTokens")
                if isinstance(value, (int, float)) and value > 0:
                    result[item["id"]] = int(value)
        if result and (not model or model in result):
            break
    return result


def _match_key(value, mapping):
    """Exact match first, then the longest case-insensitive substring key."""
    value = str(value or "").strip()
    if not value or not isinstance(mapping, dict):
        return None
    if value in mapping:
        return value
    lowered = value.lower()
    best = None
    for key in mapping:
        if isinstance(key, str) and key.lower() in lowered:
            if best is None or len(key) > len(best):
                best = key
    return best


def get_model_limit(model, config):
    model = str(model or "").strip()
    overrides = config.get("context_window_overrides") or {}
    key = _match_key(model, overrides)
    if key is not None:
        value = overrides[key]
        if isinstance(value, (int, float)) and value > 0:
            return int(value)
    cache = load_json(MODEL_CACHE_PATH, {})
    models = cache.get("models") if isinstance(cache, dict) else None
    updated_at = cache.get("updated_at") if isinstance(cache, dict) else 0
    if not isinstance(updated_at, (int, float)):
        updated_at = 0
    fresh = time.time() - updated_at < MODEL_CACHE_TTL_SECONDS
    if model:
        if (fresh and isinstance(models, dict) and isinstance(models.get(model), (int, float))
                and models[model] > 0):
            return int(models[model])
        if not fresh:
            scanned = _scan_local_storage_models(model)
            if scanned:
                merged = dict(models) if isinstance(models, dict) else {}
                merged.update(scanned)
                save_json(MODEL_CACHE_PATH, {"models": merged, "updated_at": int(time.time())})
                models = merged
        if (isinstance(models, dict) and isinstance(models.get(model), (int, float))
                and models[model] > 0):
            return int(models[model])
    default_window = config.get("default_context_window")
    if isinstance(default_window, (int, float)) and default_window > 0:
        return int(default_window)
    if (isinstance(models, dict) and isinstance(models.get("default"), (int, float))
            and models["default"] > 0):
        return int(models["default"])
    return None


def load_calibration():
    data = load_json(CALIBRATION_PATH, {})
    models = data.get("models") if isinstance(data, dict) else None
    return models if isinstance(models, dict) else {}


def save_calibration_ratio(model, ratio):
    model = str(model or "").strip()
    if not model or not (0 < ratio <= 1):
        return
    models = load_calibration()
    models[model] = round(float(ratio), 4)
    save_json(CALIBRATION_PATH, {"models": models, "updated_at": int(time.time())})


def get_compact_ratio(model, config):
    models = load_calibration()
    model = str(model or "").strip()
    key = _match_key(model, models)
    if key is not None:
        value = models[key]
        if isinstance(value, (int, float)) and 0 < value <= 1:
            return float(value)
    return float(config.get("default_compact_ratio") or 0.5)
