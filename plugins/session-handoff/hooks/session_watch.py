#!/usr/bin/env python3
"""CodeBuddy hooks for the session-handoff plugin.

Reads one hook payload from stdin and dispatches by ``hook_event_name``:

- ``Stop``: reads the real context token count from the session transcript
  (CodeBuddy uses the same value to decide auto-compaction), warns the agent
  via stop-hook feedback shortly before auto-compaction, and resets state when
  the context is cleared within the same session.
- ``PreCompact``: calibrates the real compaction threshold ratio per model and
  emits custom instructions so the compacted summary keeps task-handoff facts.

Constraints: Python 3 standard library only, never crash the session. Stop
reminders exit with code 2 and a ``stopReason`` JSON payload so CodeBuddy
injects the feedback into the next model turn; all other paths exit 0.
"""

import json
import os
import sys
import time

from session_watch_common import (
    debug_log,
    load_config,
    load_state,
    prune_states,
    save_state,
)
from session_watch_docs import (
    get_compact_ratio,
    get_model_limit,
    has_task_doc,
    latest_task_doc,
    resolve_task_doc,
    save_calibration_ratio,
)
from session_watch_transcript import read_transcript


# ---------------------------------------------------------------------------
# Hook handlers
# ---------------------------------------------------------------------------

def _fmt_tokens(value):
    if value >= 1000000:
        return "%.1fM" % (value / 1000000.0)
    if value >= 1000:
        return "%.0fk" % (value / 1000.0)
    return str(int(value))


def _doc_hint(doc):
    return doc if doc else "Docs/<任务目录>/task.md"


def build_warn_message(last, limit, ratio, buffer_ratio, doc):
    used_pct = int(round(last * 100.0 / limit))
    compact_pct = int(round(ratio * 100))
    buffer_pct = int(round(buffer_ratio * 100))
    return (
        "[session-handoff] 当前会话上下文已使用约 %d%%（%s / %s tokens），"
        "已达到提醒阈值（自动压缩阈值约 %d%% 窗口的 %d%%）。"
        "请在回复中提醒用户：先执行 /end-task 把本会话进度总结写入任务文档 %s，"
        "然后新开窗口或点击聊天面板「新建对话」（CLI 可用 /clear 或 /new），"
        "再执行 /start-task %s 继续任务。不要自行修改任务文档，也不要假装已执行 /clear。"
        % (used_pct, _fmt_tokens(last), _fmt_tokens(limit),
           compact_pct, buffer_pct, _doc_hint(doc), _doc_hint(doc))
    )


def build_compacted_message(doc):
    return (
        "[session-handoff] 本会话已发生上下文压缩，可能已丢失部分细节。"
        "请在回复中提醒用户：尽快执行 /end-task 保存当前进度到任务文档 %s，"
        "然后新开窗口或点击聊天面板「新建对话」（CLI 可用 /clear 或 /new），"
        "再执行 /start-task %s 继续任务。不要自行修改任务文档。"
        % (_doc_hint(doc), _doc_hint(doc))
    )


def build_compact_instructions(doc):
    return (
        "本次上下文压缩用于跨会话任务交接，请在压缩摘要中务必保留："
        "1) 当前任务目标与背景；2) 当前任务文档路径 %s（task.md）；"
        "3) 已确认的关键决策及原因；4) 已完成事项与未完成的下一步；"
        "5) 涉及的关键文件路径与产出物路径；6) 用户偏好与约束。"
        "不要丢失任务文档路径。"
        % _doc_hint(doc)
    )


def emit_stop_reminder(message):
    sys.stdout.write(json.dumps(
        {"continue": False, "stopReason": message}, ensure_ascii=False))
    sys.stdout.flush()
    return 2


def _apply_command_to_state(state, info, cwd):
    command = info.get("command")
    doc = ""
    if command == "start-task":
        doc = resolve_task_doc(info.get("command_arg"), cwd)
        if doc:
            state["task_doc"] = doc
    # Require evidence of an actual task (resolved doc or existing Docs task docs)
    # so mentioning "/start-task" in prose does not activate reminders.
    if command in ("start-task", "end-task") and (doc or has_task_doc(cwd)):
        state["task_session_active"] = True


def handle_stop(payload, config):
    if payload.get("stop_hook_active"):
        return 0
    session_id = str(payload.get("session_id") or "unknown")
    cwd = str(payload.get("cwd") or os.getcwd())
    state = load_state(session_id)
    info = read_transcript(payload.get("transcript_path"))
    _apply_command_to_state(state, info, cwd)
    if not state.get("task_session_active"):
        if has_task_doc(cwd):
            state["task_session_active"] = True
        else:
            state["updated_at"] = int(time.time())
            save_state(session_id, state)
            return 0
    if not state.get("task_doc"):
        doc = latest_task_doc(cwd)
        if doc:
            state["task_doc"] = doc
    doc = state.get("task_doc") or ""
    last = info.get("last_tokens")
    state["updated_at"] = int(time.time())
    if not isinstance(last, int) or last <= 0:
        save_state(session_id, state)
        return 0
    prev_max = state.get("max_seen_tokens") or 0
    # Same-session context reset (e.g. CLI /clear): token count collapses.
    if not state.get("compacted_pending") and prev_max > 0 and last < prev_max * 0.5:
        state["warned"] = False
        state["max_seen_tokens"] = last
        prev_max = last
    if state.get("compacted_pending"):
        message = build_compacted_message(doc)
        state["compacted_pending"] = False
        state["warned"] = True
        state["max_seen_tokens"] = max(prev_max, last)
        save_state(session_id, state)
        return emit_stop_reminder(message)
    if not state.get("warned"):
        model = payload.get("model")
        limit = get_model_limit(model, config)
        if limit:
            ratio = get_compact_ratio(model, config)
            buffer_ratio = float(config.get("warn_buffer_ratio") or 0.85)
            warn_at = limit * ratio * buffer_ratio
            if last >= warn_at:
                message = build_warn_message(last, limit, ratio, buffer_ratio, doc)
                state["warned"] = True
                state["max_seen_tokens"] = max(prev_max, last)
                save_state(session_id, state)
                return emit_stop_reminder(message)
    state["max_seen_tokens"] = max(prev_max, last)
    save_state(session_id, state)
    return 0


def handle_precompact(payload, config):
    session_id = str(payload.get("session_id") or "unknown")
    cwd = str(payload.get("cwd") or os.getcwd())
    model = payload.get("model")
    info = read_transcript(payload.get("transcript_path"))
    last = info.get("last_tokens")
    limit = get_model_limit(model, config)
    if isinstance(last, int) and last > 0 and limit:
        ratio = float(last) / float(limit)
        if 0.2 <= ratio <= 0.95:
            save_calibration_ratio(model, ratio)
    state = load_state(session_id)
    _apply_command_to_state(state, info, cwd)
    active = state.get("task_session_active") or has_task_doc(cwd)
    state["updated_at"] = int(time.time())
    if not active:
        save_state(session_id, state)
        return
    state["task_session_active"] = True
    if not state.get("task_doc"):
        doc = latest_task_doc(cwd)
        if doc:
            state["task_doc"] = doc
    doc = state.get("task_doc") or ""
    state["compacted_pending"] = True
    save_state(session_id, state)
    sys.stdout.write(build_compact_instructions(doc))
    sys.stdout.flush()


def main():
    event = ""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw and raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        event = str(payload.get("hook_event_name") or "")
        if not event:
            if "trigger" in payload and "custom_instructions" in payload:
                event = "PreCompact"
            elif "stop_hook_active" in payload:
                event = "Stop"
        if event not in ("Stop", "PreCompact"):
            return 0
        config = load_config()
        if config.get("disabled"):
            return 0
        prune_states()
        if event == "Stop":
            return handle_stop(payload, config)
        handle_precompact(payload, config)
    except Exception as exc:
        debug_log("hook error (%s): %r" % (event or "unknown", exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
