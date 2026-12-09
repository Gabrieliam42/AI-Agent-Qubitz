"""Tk controls for explicit local server startup and reversible prompt compaction."""

from __future__ import annotations

import asyncio
import os
import socket
import threading
from urllib.parse import urlsplit

from .startup_progress import report, startup_progress

_RECEIPT_MARKERS = ("[Completion status:", "Verified current-turn evidence:", "Verified before the wrapper stop:")
_COMPACT_REPLY = "[An older assistant reply was omitted from this prompt. It remains in the transcript.]"


def focused_repair_payload(agent):
    """Use a smaller payload only after the wrapper admitted exact current snapshots."""
    broker = getattr(agent, "_tool_permission_broker", None)
    repairs = getattr(broker, "_focused_edit_revisions", {})
    return bool(getattr(broker, "_compact_startup_repair", False) and repairs)


def prompt_history(agent, history, *, focused_repair=False):
    """Project the payload without editing retained history, memory or tool evidence."""
    if focused_repair:
        return [item for item in history if item.get("role") == "user"]
    relation = getattr(getattr(agent, "_turn_relation", None), "kind", None)
    if (not getattr(agent, "_qubitz_compact_context", False)
            or relation != "new_request"
            or getattr(agent, "_active_follow_up_paths", None)):
        return history
    user_turns = [index for index, item in enumerate(history) if item.get("role") == "user"]
    if len(user_turns) < 3:
        return history
    keep_from = user_turns[-2]
    return [
        {**item, "content": _COMPACT_REPLY}
        if (index < keep_from and item.get("role") == "assistant"
            and isinstance(content := item.get("content"), str)
            and len(content) > 400 and not any(marker in content for marker in _RECEIPT_MARKERS)
            and not item.get("tool_calls"))
        else item
        for index, item in enumerate(history)
    ]


def _owner(client):
    server = getattr(client, "server_process", None)
    process = getattr(server, "process", None)
    return server if process is not None and process.poll() is None else None


def start_local_server(base, agent, emit):
    """Start through the selected variant's client, with no request for inference."""
    config = agent.config
    url = base.normalize_base_url(config.server_url or os.environ.get(base.LLAMACPP_SERVER_URL_ENV_NAME))
    target = urlsplit(url)
    if (target.scheme != "http" or target.hostname not in {"127.0.0.1", "localhost"}
            or target.username or target.password or target.query or target.fragment or target.path not in {"", "/"}):
        raise RuntimeError("LServer only starts a local HTTP backend; the configured endpoint was not contacted.")
    client = getattr(agent, "_llm", None)
    existing = client is not None
    if client is not None and (_owner(client) is None or base.normalize_base_url(client.base_url) != url):
        raise RuntimeError("The session client is external or stale. LServer did not replace it; relaunch Qubitz first.")
    if client is None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.4)
            if probe.connect_ex(("127.0.0.1", target.port or 80)) == 0:
                raise RuntimeError(f"A server is already listening at {url}. LServer did not take it over.")
        if base.resolve_gguf_model_path(agent.runtime_workspace, config.model_path,
                                       config.selected_model_filename) is None:
            raise RuntimeError("The selected model shards are not cached yet. Wait for model preparation first.")
    try:
        with startup_progress(emit):
            report("Checking the selected local backend")
            agent._raise_if_cancelled()
            client = agent._get_llm()
            if _owner(client) is None:
                if not existing and getattr(agent, "_llm", None) is client:
                    agent._llm = None
                raise RuntimeError("An external server answered during startup. LServer did not replace it.")
            model = client.ensure_model(config.model_name)
            health = client._probe_with_fallback("/health")
            if health.get("status_code") != 200 or (health.get("json") or {}).get("status") != "ok":
                raise RuntimeError("The backend did not confirm readiness on /health.")
            agent._raise_if_cancelled()
            agent._validated_model_keys.add((client.label, model))
            return f"Local llama.cpp backend ready: {url} ({model})."
    except BaseException:
        if not existing and _owner(getattr(agent, "_llm", None)) is not None:
            agent.reset_runtime()
        raise


def install_session_controls(namespace):
    base = namespace["_APP"].base
    original = base.QubitzGUI
    if not hasattr(original, "_compact_prompt_composer"):
        return
    broker_context = namespace.get("_TOOL_CALL_CONTEXT")

    class SessionControlsGUI(original):
        def _compact_prompt_composer(self):
            super()._compact_prompt_composer()
            frame = getattr(self, "_prompt_actions_frame", None)
            if frame is None or hasattr(self, "local_server_button"):
                return
            # Keep any existing action rows and the draft phase label below the new pair.
            for widget in frame.grid_slaves():
                info = widget.grid_info()
                if int(info["row"]) >= 3:
                    widget.grid_configure(row=int(info["row"]) + 1)
            self.compact_context_button = self.ttk.Button(
                frame, text="CompactCtx", style="QubitzComposer.TButton", command=self._toggle_compact_context,
            )
            self.local_server_button = self.ttk.Button(
                frame, text="LServer", style="QubitzComposer.TButton", command=self._start_local_backend,
            )
            for column, button in enumerate((self.compact_context_button, self.local_server_button)):
                button.grid(row=3, column=column, sticky="nsew", padx=(0, 4), pady=2)
            self._update_session_controls()

        def _update_send_button(self):
            super()._update_send_button()
            self._update_session_controls()

        def _update_session_controls(self):
            if not hasattr(self, "local_server_button"):
                return
            state = "disabled" if self.busy or getattr(self, "_qubitz_close_started", False) else "normal"
            self.local_server_button.configure(state=state)
            self.compact_context_button.configure(state=state)
            self.compact_context_button.state(
                ["selected"] if getattr(self.agent, "_qubitz_compact_context", False) else ["!selected"],
            )

        def _toggle_compact_context(self):
            if self.busy:
                return
            enabled = not getattr(self.agent, "_qubitz_compact_context", False)
            self.agent._qubitz_compact_context = enabled
            self._update_session_controls()
            self._append_transcript("status", "CompactCtx enabled: shorten older assistant replies on new tasks; "
                                    "recent turns, user messages, receipts and the transcript are unchanged."
                                    if enabled else "CompactCtx disabled: restore the normal prompt history view.")

        def _start_local_backend(self):
            if self.busy or getattr(self, "_qubitz_manual_server_worker", None) is not None:
                return
            if getattr(self, "_qubitz_close_started", False):
                return
            prep = getattr(self, "_qubitz_model_acquisition_state", {}).get("state")
            if prep not in {None, "cached", "downloaded"}:
                self._append_transcript("status", "LServer is unavailable until selected-model preparation succeeds.")
                return
            agent = self.agent
            if (getattr(agent, "_background_model_prewarm_in_progress", False)
                    or (getattr(self, "_background_model_prewarm_started", False) and
                        not any(getattr(agent, name, False) for name in
                                ("_background_model_prewarm_completed", "_background_model_prewarm_failed")))):
                self._append_transcript("status", "The selected backend is already starting.")
                return
            try:
                self._sync_runtime_settings()
            except ValueError as error:
                self._append_transcript("status", str(error))
                return
            if getattr(self.config, "access_mode", "full") != "full":
                self._append_transcript("status", "LServer requires Full Access to start a local process.")
                return
            actions = getattr(self, "_qubitz_host_actions", None)
            if actions is not None:
                actions.on_task_start()
            self._qubitz_host_turn = None
            self._set_busy(True)
            self._gui_run_serial = getattr(self, "_gui_run_serial", 0) + 1
            self._active_gui_run_id = run_id = self._gui_run_serial
            agent._cancel_event.clear()

            def emit(kind, message):
                self.event_queue.put((run_id, kind, message))

            def worker():
                token = broker_context.set(getattr(agent, "_tool_permission_broker", None)) if broker_context else None
                try:
                    emit("status", start_local_server(base, agent, emit))
                except asyncio.CancelledError:
                    emit("status", "LServer startup cancelled.")
                except Exception as error:  # noqa: BLE001 - Report worker failures in the transcript.
                    message = "LServer startup cancelled." if agent._cancel_event.is_set() else f"LServer failed: {error}"
                    emit("status", message)
                finally:
                    if token is not None:
                        broker_context.reset(token)

            self._append_transcript("status", "LServer: starting the selected backend without running inference.")
            thread = threading.Thread(target=worker, name="qubitz-explicit-llama-startup", daemon=True)
            self._qubitz_manual_server_worker = thread
            try:
                thread.start()
            except RuntimeError as error:
                self._qubitz_manual_server_worker = None
                self._set_busy(False)
                self._append_transcript("status", f"LServer could not start a worker: {error}")
                return

            def finish():
                if thread.is_alive():
                    self.root.after(100, finish)
                    return
                self._qubitz_manual_server_worker = None
                if getattr(self, "_qubitz_manual_server_close", False):
                    self._handle_close()
                else:
                    emit("done", "")

            self.root.after(100, finish)

        def _handle_close(self):
            if getattr(self, "_qubitz_manual_server_worker", None) is not None:
                self._qubitz_manual_server_close = True
                self.agent.config._qubitz_closing = True
                self._request_cancel()
                return
            super()._handle_close()

    base.QubitzGUI = SessionControlsGUI
