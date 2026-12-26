# Transcript parsing for the session-handoff hook.
import json
import os
import re

from session_watch_common import (
    AT_COMMAND_RE,
    COMMAND_RE,
    MAX_USER_TEXTS,
    load_json,
)


# ---------------------------------------------------------------------------
# Transcript parsing (CodeBuddy IDE index.json + CLI JSONL best-effort)
# ---------------------------------------------------------------------------

def _content_to_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if isinstance(block.get("text"), str):
                    parts.append(block["text"])
                elif isinstance(block.get("content"), str):
                    parts.append(block["content"])
        return "\n".join(part for part in parts if part)
    if isinstance(content, dict):
        if isinstance(content.get("text"), str):
            return content["text"]
    return ""


def _extract_message_text(item):
    if not isinstance(item, dict):
        return ""
    raw = item.get("message")
    obj = item
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                obj = parsed
        except Exception:
            obj = item
    elif isinstance(raw, dict):
        obj = raw
    content = obj.get("content")
    if content is None:
        content = item.get("content")
    return _content_to_text(content)


def _read_ide_index(path, result):
    data = load_json(path, None)
    if not isinstance(data, dict):
        return
    requests = data.get("requests")
    if isinstance(requests, list):
        for req in reversed(requests):
            if not isinstance(req, dict):
                continue
            usage = req.get("usage")
            if isinstance(usage, dict):
                last = usage.get("lastTokens")
                if isinstance(last, (int, float)) and last > 0:
                    result["last_tokens"] = int(last)
                    break
    messages = data.get("messages")
    if not isinstance(messages, list):
        return
    msg_dir = os.path.join(os.path.dirname(path), "messages")
    texts = []
    for msg in reversed(messages):
        if len(texts) >= MAX_USER_TEXTS:
            break
        if not isinstance(msg, dict) or msg.get("role") != "user":
            continue
        mid = msg.get("id")
        if not mid:
            continue
        msg_path = os.path.join(msg_dir, str(mid) + ".json")
        if not os.path.isfile(msg_path):
            continue
        item = load_json(msg_path, None)
        text = _extract_message_text(item)
        if text:
            texts.append(text)
    result["user_texts"] = texts


def _extract_last_tokens(obj):
    containers = [obj]
    if isinstance(obj.get("message"), dict):
        containers.append(obj["message"])
    candidates = []
    for container in containers:
        usage = container.get("usage")
        if isinstance(usage, dict):
            candidates.append(usage)
        provider = container.get("providerData")
        if isinstance(provider, dict) and isinstance(provider.get("rawUsage"), dict):
            candidates.append(provider["rawUsage"])
    for usage in candidates:
        for key in ("lastTokens", "last_tokens"):
            value = usage.get(key)
            if isinstance(value, (int, float)) and value > 0:
                return int(value)
        # Claude Code style usage
        parts = [usage.get(k) for k in (
            "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")]
        if any(isinstance(x, (int, float)) and x > 0 for x in parts):
            total = sum(int(x) for x in parts if isinstance(x, (int, float)))
            if total > 0:
                return total
        # OpenAI / CodeBuddy rawUsage style
        prompt = usage.get("prompt_tokens")
        if isinstance(prompt, (int, float)) and prompt > 0:
            return int(prompt)
    return None


def _read_jsonl_transcript(path, result):
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    read_size = min(size, 512 * 1024)
    with open(path, "rb") as handle:
        if size > read_size:
            handle.seek(size - read_size)
        raw = handle.read().decode("utf-8", errors="ignore")
    lines = raw.splitlines()
    if size > read_size:
        if len(lines) > 1:
            lines = lines[1:]
        else:
            # Single oversized line: read the whole file instead of a broken tail.
            with open(path, "rb") as handle:
                raw = handle.read().decode("utf-8", errors="ignore")
            lines = raw.splitlines()
    entries = []
    for line in lines[-400:]:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if isinstance(obj, dict):
            entries.append(obj)
    for obj in reversed(entries):
        last = _extract_last_tokens(obj)
        if last:
            result["last_tokens"] = last
            break
    texts = []
    for obj in reversed(entries):
        if len(texts) >= MAX_USER_TEXTS:
            break
        if obj.get("type") == "user" or obj.get("role") == "user":
            msg = obj.get("message") if isinstance(obj.get("message"), dict) else obj
            text = _content_to_text(msg.get("content")) if isinstance(msg, dict) else ""
            if not text and isinstance(obj.get("content"), str):
                text = obj["content"]
            if text:
                texts.append(text)
    result["user_texts"] = texts


USER_QUERY_RE = re.compile(r"<user_query>\s*(.*?)\s*</user_query>", re.S)


def _extract_user_query(text):
    if not text:
        return ""
    matches = USER_QUERY_RE.findall(text)
    if matches:
        return matches[-1]
    return text


def find_task_command(user_texts):
    for text in user_texts:
        query = _extract_user_query(text).strip()
        if not query:
            continue
        match = COMMAND_RE.match(query) or AT_COMMAND_RE.match(query)
        if match:
            return match.group(1), (match.group(2) or "").strip()
    return None, ""


def read_transcript(transcript_path):
    result = {"last_tokens": None, "user_texts": [], "command": None, "command_arg": ""}
    if not transcript_path or not os.path.isfile(transcript_path):
        return result
    try:
        if transcript_path.endswith(".jsonl"):
            _read_jsonl_transcript(transcript_path, result)
        else:
            _read_ide_index(transcript_path, result)
    except Exception:
        pass
    command, arg = find_task_command(result.get("user_texts") or [])
    result["command"] = command
    result["command_arg"] = arg
    return result
