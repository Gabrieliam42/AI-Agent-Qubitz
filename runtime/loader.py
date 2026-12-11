"""Instantiate shared source without sharing patched classes or mutable globals."""
from __future__ import annotations

import ast
import linecache
import sys
from pathlib import Path
from typing import Any

from .source import compose_variant

DEVELOPER_WEB_NAMESPACE_FLAG = "_QUBITZ_DEVELOPER_WEB_UI"
VARIANT_UI_INITIALIZER = "_QUBITZ_VARIANT_UI_INITIALIZER"


def initialize_variant(namespace: dict[str, Any], spec: dict[str, Any]) -> None:
    developer_web = namespace.pop(DEVELOPER_WEB_NAMESPACE_FLAG, False) is True
    ui_initializer = namespace.pop(VARIANT_UI_INITIALIZER, None)
    if ui_initializer is not None and not callable(ui_initializer):
        raise TypeError("The variant UI initializer must be a trusted callable")
    if developer_web and ui_initializer is not None:
        raise ValueError("A custom Tk selector cannot be combined with the browser interface")
    path = Path(namespace["__file__"]).resolve()
    source = compose_variant(spec, path.name)
    tree = ast.parse(source, filename=str(path))
    run_main = namespace.get("__name__") == "__main__"
    if run_main and not any(flag in sys.argv for flag in ("--help", "-h")):
        from .wsl_driver import bind_wsl_driver

        bind_wsl_driver()
    if (run_main and path.name in {
        "AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ3_XXS.py",
        "AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ4_XS.py",
    }
            and not any(flag in sys.argv for flag in ("--help", "-h"))):
        from .bootstrap import ensure_application_dependencies

        ensure_application_dependencies(path.parent.parent)
    if run_main:
        expected = ast.parse('if __name__ == "__main__":\n    main()\n').body[0]
        if not tree.body or ast.dump(tree.body[-1]) != ast.dump(expected):
            raise ValueError("The variant's normal main guard is not recognized; dispatch was not changed.")
        # Defer only the final dispatch, not initialization or variant patches.
        tree.body.pop()
    code = compile(tree, str(path), "exec", dont_inherit=True)
    namespace.pop("_initialize_variant", None)
    namespace.pop("_QUBITZ_VARIANT_SPEC", None)
    for name in ("_qubitz_bootstrap_sys", "_QubitzBootstrapPath", "_qubitz_bootstrap_root"):
        namespace.pop(name, None)
    namespace["__doc__"] = None
    # The real launcher remains the ownership/entrypoint identity. Its effective
    # source must also remain available to traceback and inspect consumers.
    linecache.cache[str(path)] = (len(source.encode("utf-8")), None, source.splitlines(keepends=True), str(path))
    exec(code, namespace, namespace)  # noqa: S102 - trusted project source, not user/model text
    from .dynamic_context import install_launch_bound
    from .mtp_controls import install_mtp_defaults
    from .session_controls import install_session_controls
    from .workflow import install_workflow_records

    install_workflow_records(namespace["_APP"].base)
    install_launch_bound(namespace["_APP"].base)
    from .glm53_mtp import SHARD_KEY
    from .glm53_mtp import install as install_glm53_mtp

    if SHARD_KEY in namespace:
        install_glm53_mtp(namespace)
    if "QWEN38_FLASH_NEXT_TUNING_ENV_PREFIX" in namespace:
        from .qwen_flash_runtime import install_mtp_policy

        install_mtp_policy(namespace)
    install_mtp_defaults(namespace)
    install_session_controls(namespace)
    if ui_initializer is not None:
        ui_initializer(namespace)
    if developer_web:
        from .browser_entrypoint import install_browser_entrypoint

        install_browser_entrypoint(namespace)
    if run_main:
        namespace["main"]()
