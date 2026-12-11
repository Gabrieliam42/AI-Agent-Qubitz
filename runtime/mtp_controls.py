"""Optional variant-owned MTP selection; never acquire files or mutate the environment."""

import copy as _mtp_copy
import os
import re
import sys as _mtp_sys
import threading as _mtp_threading


def mtp_control_status(base, config):
    provider = getattr(base, "qubitz_mtp_status", None)
    if not callable(provider):
        return {"supported": False, "enabled": None, "available": False,
                "detail": "MTP is managed by this variant; no validated toggle is available."}
    return provider(config)


def configured_mtp(base, config, enabled, head_mode=None):
    if type(enabled) is not bool:
        raise ValueError("MTP selection must be boolean.")
    status = mtp_control_status(base, config)
    if not status["supported"]:
        raise ValueError("This variant does not expose a validated MTP toggle.")
    candidate = _mtp_copy.copy(config)
    choices = status.get("head_modes", {})
    if head_mode is not None and head_mode not in choices.values():
        raise ValueError("Unsupported MTP head selection.")
    if enabled == status["enabled"] and (head_mode is None or head_mode == status.get("selected_head")):
        return candidate
    if head_mode is None:
        base.qubitz_configure_mtp(candidate, enabled)
    else:
        base.qubitz_configure_mtp(candidate, enabled, head_mode)
    return candidate


def install_mtp_defaults(namespace):
    app = namespace["_APP"]
    base = app.base
    build = app._build_config

    def build_with_defaults(args, workspace):
        config = build(args, workspace)
        config.dynamic_context = getattr(args, "dynamic_context", True)
        if not callable(getattr(base, "qubitz_mtp_status", None)):
            return config
        prefix = namespace.get("QWEN38_FLASH_NEXT_TUNING_ENV_PREFIX")
        if (prefix and any(prefix + option in os.environ for option in ("MTP", "RUNTIME_TAG"))
                or getattr(config, "mtp_enabled", None) is not None
                or getattr(config, "llama_server_path", None)
                or getattr(config, "model_path", None)):
            return config
        if (os.environ.get(getattr(base, "LLAMACPP_SERVER_PATH_ENV_NAME", ""))
                or os.environ.get(getattr(base, "LLAMACPP_SERVER_URL_ENV_NAME", ""))
                or os.environ.get(getattr(base, "GGUF_MODEL_PATH_ENV_NAME", ""))
                or base.normalize_base_url(config.server_url) != base.DEFAULT_LLAMACPP_BASE_URL
                or config.model_name != base.DEFAULT_MODEL):
            return config
        try:
            status = mtp_control_status(base, config)
            kind = status.get("speculation_kind", "mtp")
            dspark_default = kind == "dspark" and status.get("default_enabled") is True
            if not status["supported"] or status["enabled"] or (kind != "mtp" and not dspark_default):
                return config
            choices = status.get("head_modes", {})
            heads = sorted(choices, key=lambda label: not bool(re.search(r"\bQ8(?:\b|_)", label, re.IGNORECASE)))
            pending = None
            for mode in ([choices[label] for label in heads] if heads else [None]):
                try:
                    candidate = configured_mtp(base, config, True, mode)
                    selected = mtp_control_status(base, candidate)
                    # An opted-in DSpark draft can be acquired on the next owned launch.
                    available = selected["available"] if dspark_default else selected.get("default_available", selected["available"])
                    if selected["enabled"] and available:
                        return candidate
                    if selected["enabled"] and selected.get("default_pending") and pending is None:
                        pending = candidate
                except (ValueError, RuntimeError, OSError):
                    continue
            if pending is not None:
                return pending
        except (ValueError, RuntimeError, OSError):
            pass
        return config

    app._build_config = build_with_defaults


def reset_mtp_runner(runner, control="MTP"):
    """Do not allow a replacement backend after missing or uncertain owned cleanup."""
    manager = getattr(getattr(runner, "_llm", None), "server_process", None)
    owned = getattr(manager, "_qubitz_owned_launch_epoch", None) is not None
    runner.reset_runtime()
    outcome = getattr(manager, "_qubitz_cleanup_outcome", None)
    if (owned and not outcome) or (outcome and outcome.get("status") not in {"stopped", "recovered_after_proxy_close"}):
        raise RuntimeError(f"{control} change held: the owned backend did not confirm cleanup; no restart was attempted.")
    return dict(outcome or {})


class MTPGuiControl:
    """Keep Tk work on its owning thread and backend shutdown off that thread."""

    def __init__(self, gui, base):
        self.gui, self.base = gui, base
        self.transition = None
        self.closing = False
        self.selection = getattr(gui.config, "mtp_enabled", None)
        self.head_selection = getattr(gui.config, "mtp_head_mode", None)
        self.ngram_selection = getattr(gui.config, "ngram_enabled", True)
        self.dynamic_selection = getattr(gui.config, "dynamic_context", False)
        self.original_busy = gui._set_busy
        self.original_close = gui._handle_close
        controls = gui.temperature_entry.master
        # The responsive header positions this group; its children stay packed.
        self.group = gui.ttk.Frame(controls)
        self.group.pack(side="left", padx=(16, 0))
        gui.ttk.Label(self.group, text="MTP").pack(side="left")
        self.variable = gui.tk.StringVar(master=gui.root)
        self.selector = gui.ttk.Combobox(self.group, textvariable=self.variable, values=("Off", "On"), width=4, state="readonly")
        self.selector.pack(side="left", padx=(6, 0))
        self.selector.bind("<<ComboboxSelected>>", self.change)
        self.head_variable = gui.tk.StringVar(master=gui.root)
        self.head_selector = gui.ttk.Combobox(self.group, textvariable=self.head_variable, width=10, state="readonly")
        self.head_selector.bind("<<ComboboxSelected>>", self.change)
        self.detail = gui.ttk.Label(self.group)
        self.detail.pack(side="left", padx=(6, 0))
        gui.ttk.Label(self.group, text="N-gram").pack(side="left", padx=(12, 0))
        self.ngram_variable = gui.tk.StringVar(master=gui.root)
        self.ngram_selector = gui.ttk.Combobox(
            self.group, textvariable=self.ngram_variable, values=("Off", "On"), width=4, state="readonly",
        )
        self.ngram_selector.pack(side="left", padx=(6, 0))
        self.ngram_selector.bind("<<ComboboxSelected>>", self.change_ngram)
        gui.ttk.Label(self.group, text="DynamicCtx").pack(side="left", padx=(12, 0))
        self.dynamic_variable = gui.tk.StringVar(master=gui.root)
        self.dynamic_selector = gui.ttk.Combobox(
            self.group, textvariable=self.dynamic_variable, values=("Off", "On"), width=4, state="readonly",
        )
        self.dynamic_selector.pack(side="left", padx=(6, 0))
        self.dynamic_selector.bind("<<ComboboxSelected>>", self.change_dynamic)
        gui._set_busy = self.set_busy
        gui._handle_close = self.close
        gui.root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def refresh(self):
        status = mtp_control_status(self.base, self.gui.config)
        self.variable.set(("On" if status["enabled"] else "Off") if status["supported"] else "N/A")
        self.detail.configure(text=status.get("label", "variant-managed"))
        disabled = self.change_blocked()
        mtp_disabled = disabled or not status["supported"]
        self.selector.configure(state="disabled" if mtp_disabled else "readonly")
        self.ngram_variable.set("On" if self.ngram_selection else "Off")
        self.ngram_selector.configure(state="disabled" if disabled else "readonly")
        self.dynamic_variable.set("On" if self.dynamic_selection else "Off")
        self.dynamic_selector.configure(state="disabled" if disabled else "readonly")
        choices = status.get("head_modes", {})
        if choices and status["enabled"]:
            self.detail.configure(text="" if status.get("selected_head") else status.get("label", ""))
            self.head_selector.configure(values=tuple(choices), state="disabled" if mtp_disabled else "readonly")
            selected = status.get("selected_head")
            self.head_variable.set(next((label for label, mode in choices.items() if mode == selected), ""))
            self.head_selector.pack(side="left", padx=(6, 0), before=self.detail)
        else:
            self.head_selector.pack_forget()
        refresh_header = getattr(self.gui, "_qubitz_refresh_responsive_header", None)
        if callable(refresh_header):
            refresh_header()

    def set_busy(self, value):
        self.original_busy(value)
        self.refresh()

    def sync(self):
        # Workspace switches use dataclasses.replace and omit dynamic fields.
        for config in (self.gui.config, self.gui.agent.config):
            config.ngram_enabled = self.ngram_selection
            config.dynamic_context = self.dynamic_selection
            if self.selection is not None:
                config.mtp_enabled = self.selection
                if self.head_selection is not None:
                    config.mtp_head_mode = self.head_selection

    def change(self, _event=None):
        gui = self.gui
        enabled = self.variable.get() == "On"
        status = mtp_control_status(self.base, gui.config)
        choices = status.get("head_modes", {})
        head_mode = (choices.get(self.head_variable.get(), status.get("selected_head"))
                     if choices else None)
        if self.change_blocked():
            self.refresh()
            return
        try:
            candidate = configured_mtp(self.base, gui.config, enabled, head_mode)
        except (ValueError, RuntimeError, OSError) as exc:
            self.refresh()
            gui.messagebox.showerror("MTP selection unavailable", str(exc))
            return
        if status["enabled"] == enabled and (head_mode is None or head_mode == status.get("selected_head")):
            self.refresh()
            return
        candidate.ngram_enabled = self.ngram_selection
        self.begin("MTP", candidate)

    def change_blocked(self):
        gui = self.gui
        return bool(
            gui.busy or self.transition or self.closing or getattr(gui, "pending_prompts", ())
            or getattr(gui, "_qubitz_close_started", False)
            or getattr(gui, "_qubitz_workspace_transition", None) is not None
            or getattr(gui, "_qubitz_variant_switch_in_progress", False)
            or getattr(gui.agent, "_background_model_prewarm_in_progress", False)
            or getattr(gui, "_qubitz_manual_server_worker", None) is not None
        )

    def change_ngram(self, _event=None):
        enabled = self.ngram_variable.get() == "On"
        if self.change_blocked() or enabled == self.ngram_selection:
            self.refresh()
            return
        candidate = _mtp_copy.copy(self.gui.config)
        candidate.ngram_enabled = enabled
        self.begin("N-gram", candidate)

    def change_dynamic(self, _event=None):
        enabled = self.dynamic_variable.get() == "On"
        if self.change_blocked() or enabled == self.dynamic_selection:
            self.refresh()
            return
        candidate = _mtp_copy.copy(self.gui.config)
        candidate.dynamic_context = enabled
        self.begin("DynamicCtx", candidate)

    def begin(self, control, candidate):
        gui = self.gui
        old_agent = gui.agent
        state = {"finished": _mtp_threading.Event(), "agent": None, "error": None,
                 "cleanup_started": False, "config": candidate, "control": control}
        self.transition = state
        # Existing send/workspace guards also protect this owned transition.
        gui._qubitz_workspace_transition = state
        gui.pending_prompts.clear()
        gui._set_busy(True)
        gui.status_var.set(f"Stopping backend to change {control}...")
        gui._append_transcript("status", f"Changing {control}; waiting for verified owned backend cleanup. No model will start yet.")

        def prepare():
            try:
                state["agent"] = self.base.AgentRunner(candidate) if control == "MTP" else old_agent
                state["cleanup_started"] = True
                state["cleanup"] = reset_mtp_runner(old_agent, control)
            except Exception as exc:  # noqa: BLE001 - publish transition failures on the Tk thread.
                state["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                state["finished"].set()

        _mtp_threading.Thread(target=prepare, name="qubitz-decoder-transition", daemon=True).start()
        gui.root.after(0, self.finish)

    def finish(self):
        state, gui = self.transition, self.gui
        if state is None or self.closing:
            return
        if not state["finished"].is_set():
            gui.root.after(50, self.finish)
            return
        if state["error"]:
            control = state["control"]
            gui.status_var.set(f"{control} cleanup held; close the application." if state["cleanup_started"] else "Ready")
            gui._append_transcript("error", state["error"])
            gui.messagebox.showerror(f"{control} change failed", state["error"])
            if not state["cleanup_started"]:
                self.transition = None
                gui._qubitz_workspace_transition = None
                gui._set_busy(False)
            return
        self.commit()

    def commit(self):
        state, gui = self.transition, self.gui
        control = state["control"]
        if control == "MTP":
            gui.config, gui.agent = state["config"], state["agent"]
            self.selection = gui.config.mtp_enabled
            self.head_selection = getattr(gui.config, "mtp_head_mode", None)
            gui._qubitz_mtp_cleanup_receipt = state["cleanup"]
        else:
            if control == "N-gram":
                self.ngram_selection = state["config"].ngram_enabled
            else:
                self.dynamic_selection = state["config"].dynamic_context
            self.sync()
        self.transition = None
        gui._qubitz_workspace_transition = None
        gui.pending_prompts.clear()
        gui.cancel_requested = False
        gui._set_busy(False)
        gui.status_var.set("Ready")
        if control == "MTP":
            status = mtp_control_status(self.base, gui.config)
            label = status.get("label", "On") if self.selection else "Off"
            message = f"MTP {label} selected. Backend starts on the next task; transcript retained."
        elif control == "N-gram":
            label = "On" if self.ngram_selection else "Off"
            message = f"N-gram {label} selected for the next compatible owned backend launch."
        else:
            label = "On" if self.dynamic_selection else "Off"
            message = f"DynamicCtx {label} selected for the next owned backend launch."
        gui._append_transcript("status", message)

    def close(self):
        state, gui = self.transition, self.gui
        if state is None:
            self.original_close()
            return
        self.closing = True
        gui.root.withdraw()
        if not state["finished"].is_set():
            gui.root.after(50, self.close)
            return
        if state["error"] and state["cleanup_started"]:
            # Unknown shutdown is not retried by the ordinary GUI close path.
            print(f"[warning] {state['control']} transition cleanup remains unverified: " + state["error"], file=_mtp_sys.stderr)
            gui.root.destroy()
            return
        if not state["error"]:
            self.commit()
        else:
            self.transition = None
            gui._qubitz_workspace_transition = None
        self.original_close()
