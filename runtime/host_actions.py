"""Explicit, session-local Windows host actions for the trusted Tk frontend."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

_TARGET = r"(?:windows(?:\s+(?:host|pc|computer|machine))?|(?:this|the)\s+(?:pc|computer|machine))"
_SHUTDOWN = rf"(?:shut\s*down|power\s+off|turn\s+off)\s+{_TARGET}"
_AFTER = rf"(?:after\s+(?:you\s+)?(?:finish|complete)\s+(?:this|the|your)\s+task|when\s+(?:this|the)\s+task\s+(?:finishes|is\s+done)),?\s+{_SHUTDOWN}"
_FLAGS = re.IGNORECASE | re.ASCII
_CONTROL_COMMAND = re.compile(
    r"(?<![\w.-])(?:shutdown(?:\.exe)?\b[\"']?\s+(?:[/-][asrfpht]\b|now\b|\+\d+)"
    r"|(?:stop|restart)-computer\b|(?:systemctl|loginctl)\s+(?:poweroff|reboot|halt|suspend|hibernate)\b"
    r"|(?:poweroff|reboot|halt)(?:\.exe)?(?=\s*(?:$|[;&|]))|wsl(?:\.exe)?[\"']?\s+--shutdown\b)", _FLAGS,
)


@dataclass(frozen=True)
class Request:
    kind: str
    seconds: int = 0
    task: str = ""


def parse_request(prompt: str) -> Request | None:
    command = prompt.strip().removesuffix(".").removesuffix("!").strip()
    if re.fullmatch(r"(?:please\s+)?(?:cancel|abort)\s+(?:the\s+)?(?:pending\s+|scheduled\s+)?"
                    r"(?:windows\s+shutdown|shut(?:ting)?\s*down\s+windows|shutdown)", command, _FLAGS):
        return Request("cancel")
    if re.fullmatch(rf"(?:(?:never\s*mind|cancel\s+that),?\s+)?(?:do\s+not|don['\u2019]t)\s+{_SHUTDOWN}",
                    command, _FLAGS):
        return Request("cancel")
    if re.fullmatch(_AFTER, command, _FLAGS):
        return Request("after")
    # A separate, explicit final clause keeps the host action out of the model task.
    clause = re.search(rf"(?:[;\n]|\.\s+)\s*(?:then\s+{_SHUTDOWN}|{_AFTER})\Z", command, _FLAGS)
    if clause and (task := command[:clause.start()].strip()) and all(task.count(c) % 2 == 0 for c in ('"', '`')):
        return Request("after", task=task)
    direct = re.fullmatch(rf"(?:please\s+)?{_SHUTDOWN}(?:\s+(?:now|immediately|(?:after|in)\s+(\d{{1,8}})"
                          r"\s+(seconds?|minutes?|hours?)))?", command, _FLAGS)
    if direct:
        if direct[1] is None:
            return Request("now")
        seconds = int(direct[1]) * {"s": 1, "m": 60, "h": 3600}[direct[2][0].lower()]
        return Request("delay", seconds) if 0 < seconds <= 86400 else Request("invalid_delay")
    if re.fullmatch(rf"(?:please\s+)?(?:restart|reboot|hibernate|suspend|sleep|log\s*off)\s+{_TARGET}|"
                    r"(?:shut\s*down|restart|reboot)\s+wsl(?:2)?", command, _FLAGS):
        return Request("unsupported")
    if re.fullmatch(rf"(?:please\s+)?{_SHUTDOWN}\s+(?:after|in)\s+[^?\n]+", command, _FLAGS):
        return Request("invalid_delay")
    return None


def contains_host_command(command: str) -> bool:
    return bool(_CONTROL_COMMAND.search(command))


def _windows_shutdown() -> Path:
    if sys.platform == "win32":
        import ctypes

        buffer = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
        if 0 < length < len(buffer):
            executable = Path(buffer.value) / "shutdown.exe"
            if executable.is_file():
                return executable
    elif sys.platform == "linux" and "microsoft" in os.uname().release.lower():
        for value in (shutil.which("shutdown.exe"), "/mnt/c/Windows/System32/shutdown.exe"):
            if value and re.fullmatch(r"/mnt/[a-z]/windows/system32/shutdown\.exe", value, _FLAGS):
                executable = Path(value)
                if executable.is_file() and executable.resolve() == executable:
                    return executable
    raise RuntimeError("The Windows system shutdown executable is unavailable; no action was taken.")


def _receipt(root: Path, token: str, phase: str, **fields) -> None:
    directory = root / ".qubitz" / "host_actions"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / f"{token}.{phase}.json").open("x", encoding="utf-8") as stream:
        json.dump({"action": "windows_shutdown", "id": token, "at": time.time(), **fields}, stream)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _dispatch(executable: Path, root: Path, token: str) -> str:
    try:
        _receipt(root, token, "intent", status="dispatch_requested", delay_seconds=0, force=False)
    except OSError:
        return "Shutdown was not requested: the action receipt could not be saved."
    try:
        result = subprocess.run([str(executable), "/s", "/t", "0"], shell=False, timeout=10,
                                capture_output=True, check=False)
    except subprocess.TimeoutExpired:
        status, message = "unknown", "Windows shutdown outcome is unknown. The command was not retried."
    except OSError as error:
        status, message = "not_started", f"Windows shutdown could not start: {error}."
    else:
        status = "accepted" if result.returncode == 0 else "rejected"
        message = ("Windows accepted the normal shutdown request." if result.returncode == 0 else
                   f"Windows rejected the shutdown request (exit {result.returncode}).")
    try:
        _receipt(root, token, "result", status=status)
    except OSError:
        message += " The result receipt could not be saved."
    return message


@dataclass
class _Pending:
    token: str
    executable: Path
    agent: object
    run_id: int | None = None
    prompt_sha256: str = ""
    previous_invocation: str | None = None
    timer: str | None = None


def note_turn(gui, prompt: str) -> None:
    gui._qubitz_host_turn = (gui._active_gui_run_id, hashlib.sha256(prompt.encode("utf-8")).hexdigest())


class TkHostActions:
    def __init__(self, gui):
        self.gui = gui
        self.pending: _Pending | None = None
        self._confirmation_epoch = 0

    def _say(self, text: str) -> None:
        self.gui._append_transcript("assistant", text)

    def _eligible(self) -> bool:
        gui = self.gui
        return (getattr(gui.config, "access_mode", "") == "full"
                and not getattr(gui, "_qubitz_close_started", False)
                and getattr(gui, "_qubitz_workspace_transition", None) is None)

    def cancel(self, *, announce: bool = True) -> bool:
        self._confirmation_epoch += 1
        action, self.pending = self.pending, None
        if action and action.timer is not None:
            self.gui.root.after_cancel(action.timer)
        if announce:
            self._say("Cancelled Qubitz's pending Windows shutdown." if action else
                      "Qubitz has no pending Windows shutdown. No Windows command was run.")
        return action is not None

    def on_task_start(self) -> None:
        if self.pending and self.pending.timer is not None:
            self.cancel(announce=False)
            self._say("Pending Windows shutdown cancelled because another task started.")

    def submit(self, request: Request) -> None:
        gui = self.gui
        if request.kind == "cancel":
            self.cancel()
            return
        if request.kind == "unsupported":
            self._say("That host action is not supported. No command was run.")
            return
        if request.kind == "invalid_delay":
            self._say("Specify a shutdown delay between one second and 24 hours, using seconds, minutes, or hours.")
            return
        if not self._eligible():
            self._say("Windows shutdown requires Full Access and a stable workspace. No action was armed.")
            return
        if self.pending:
            self._say("A Windows shutdown is already pending. Cancel it before requesting another one.")
            return
        after = request.kind == "after"
        attach = after and not request.task
        if (attach and not gui.busy) or (not attach and gui.busy) or gui.pending_prompts:
            self._say("No shutdown was armed. Finish queued work first; an after-task request needs one specific task.")
            return
        active_run = getattr(gui, "_qubitz_host_turn", None) if attach else None
        if attach and (not active_run or active_run[0] != gui._active_gui_run_id):
            self._say("The current task could not be identified. No shutdown was armed.")
            return
        agent = gui.agent
        previous = (getattr(agent, "_last_workflow_record", None) or {}).get("invocation_id")
        try:
            executable = _windows_shutdown()
        except RuntimeError as error:
            self._say(str(error))
            return
        when = ("after this exact task finishes with verified evidence" if after else
                f"in {request.seconds} seconds while this Qubitz window stays open" if request.seconds else "now")
        confirmation_epoch = self._confirmation_epoch
        if not gui.messagebox.askyesno("Confirm Windows shutdown", f"Shut down this Windows PC {when}?\n"
                                      "Applications will not be forced closed.", parent=gui.root):
            self._say("Windows shutdown declined. No action was armed.")
            return
        if (not self._eligible() or self.pending or gui.agent is not agent or gui.pending_prompts
                or confirmation_epoch != self._confirmation_epoch
                or bool(gui.busy) != attach or (attach and active_run != getattr(gui, "_qubitz_host_turn", None))):
            self._say("The session changed during confirmation. No shutdown was armed.")
            return
        pending = _Pending(uuid4().hex, executable, agent, previous_invocation=previous)
        if request.task:
            gui._start_prompt(request.task)
            active_run = getattr(gui, "_qubitz_host_turn", None)
            if not gui.busy or not active_run:
                self._say("The task did not start. No shutdown was armed.")
                return
        if after and active_run:
            pending.run_id, pending.prompt_sha256 = active_run
            self.pending = pending
            self._say("Windows shutdown armed for this task's verified completion only. Say 'cancel shutdown' to disarm.")
        elif not after:
            self.pending = pending
            self._say(f"Normal Windows shutdown confirmed {when}. Say 'cancel shutdown' to disarm before dispatch.")
            pending.timer = gui.root.after(request.seconds * 1000, lambda: self._fire(pending))

    def on_done(self, run_id: int, answer: str) -> None:
        pending = self.pending
        if not pending or pending.run_id != run_id:
            return
        record = getattr(pending.agent, "_last_workflow_record", None) or {}
        workflow = record.get("workflow") or {}
        verified = (record.get("invocation_id") and record["invocation_id"] != pending.previous_invocation
                    and record.get("prompt_sha256") == pending.prompt_sha256
                    and record.get("status") == "returned" and record.get("evidence_status") == "captured"
                    and workflow.get("required") and workflow.get("missing") == []
                    and not workflow.get("recovery_exhausted")
                    and re.search(r"(?im)^\[Completion status: (?:verified|full)\]", answer))
        if not verified or self.gui.pending_prompts:
            self.pending = None
            self._say("Pending shutdown disarmed: this task did not finish verified with an empty queue.")
        else:
            pending.timer = self.gui.root.after(0, lambda: self._fire(pending))

    def _fire(self, pending: _Pending) -> None:
        if self.pending is not pending:
            return
        self.pending = None  # Consume before executing, even if the outcome is uncertain.
        gui = self.gui
        if not self._eligible() or gui.busy or gui.pending_prompts or gui.agent is not pending.agent:
            self._say("Pending shutdown disarmed because the session is no longer idle and eligible.")
            return
        self._say("Requesting a normal Windows shutdown now.")
        self._say(_dispatch(pending.executable, Path(gui.agent.runtime_workspace), pending.token))
