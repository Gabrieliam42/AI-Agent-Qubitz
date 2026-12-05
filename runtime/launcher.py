"""Launch one selected variant through its existing normal GUI/CLI entrypoint."""
from __future__ import annotations

import argparse
import runpy
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .loader import DEVELOPER_WEB_NAMESPACE_FLAG, VARIANT_UI_INITIALIZER
from .paths import DEFAULT_VARIANT, PROJECT_ROOT, variant_path, variant_paths
from .source import compose_variant, launcher_spec
from .variant_policy import user_variant_allowed


@dataclass(frozen=True)
class DesktopSelection:
    """The inventory and UI hooks supplied by a trusted desktop entrypoint."""

    root: Path
    list_paths: Callable[[], list[Path]]
    resolve: Callable[[str], Path]
    initialize_ui: Callable[[dict[str, Any]], None]


def _public_target(filename: str) -> Path:
    if not user_variant_allowed(filename):
        raise ValueError("Developer-only variants cannot be opened through this launcher.")
    return variant_path(filename, PROJECT_ROOT)


def main(argv: Sequence[str] | None = None, *, developer_web: bool = False,
         desktop_selection: DesktopSelection | None = None) -> int:
    if developer_web and desktop_selection is not None:
        raise ValueError("A custom Tk selector cannot be combined with the browser interface.")
    root = desktop_selection.root if desktop_selection else PROJECT_ROOT
    resolve = desktop_selection.resolve if desktop_selection else _public_target

    def available_paths() -> list[Path]:
        paths = desktop_selection.list_paths() if desktop_selection else variant_paths(root)
        if not paths:
            raise ValueError("No variants were found in variants/.")
        return paths

    parser = argparse.ArgumentParser(
        description=("Open the experimental developer browser interface using a public variant."
                     if developer_web else "Open the original Qubitz Tkinter GUI using one variant from variants/."),
        epilog="Other options are forwarded unchanged to the selected variant; use its --help directly for those options.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--variant", default=DEFAULT_VARIANT if developer_web else None, metavar="BASENAME",
        help=("Exact variant filename; default: %(default)s" if developer_web
              else "Exact variant filename; omit to choose in the startup window."),
    )
    parser.add_argument("--list-variants", action="store_true", help="List available variant filenames without loading them.")
    args, forwarded = parser.parse_known_args(argv)
    try:
        if args.list_variants:
            print("\n".join(path.name for path in available_paths()))
            return 0
        if args.variant is None:
            if any(value in {"--cli", "--serve-mcp", "--prompt"} or value.startswith("--prompt=")
                   for value in forwarded):
                parser.error("--variant is required for CLI and MCP launches; use --list-variants to see choices.")
            paths = available_paths()
            from .startup_picker import choose_startup_variant

            try:
                args.variant = choose_startup_variant(paths)
            except (ImportError, RuntimeError) as exc:
                parser.error(f"Cannot open the variant chooser: {exc}. Use --variant to select explicitly.")
            if args.variant is None:
                return 0
        target = resolve(args.variant)
        if not target.is_file():
            parser.error(f"Variant is unavailable: {args.variant}")
        spec = launcher_spec(target.read_text(encoding="utf-8"))
        if spec is None or spec.get("filename") != target.name:
            parser.error(f"Variant does not contain its matching declarative specification: {target.name}")
        compose_variant(spec, target.name)
    except (OSError, ValueError, SyntaxError, TypeError) as exc:
        parser.error(str(exc))
    if not any(value == "--workspace" or value.startswith("--workspace=") for value in forwarded):
        forwarded.extend(("--workspace", str(root)))
    original_argv = sys.argv
    try:
        # run_path preserves the actual variant __file__/main identity and keeps
        # normal ownership, startup, and close handling inside the selected app.
        sys.argv = [str(target), *forwarded]
        if developer_web:
            runpy.run_path(str(target), run_name="__main__",
                           init_globals={DEVELOPER_WEB_NAMESPACE_FLAG: True})
        elif desktop_selection:
            runpy.run_path(str(target), run_name="__main__",
                           init_globals={VARIANT_UI_INITIALIZER: desktop_selection.initialize_ui})
        else:
            runpy.run_path(str(target), run_name="__main__")
    finally:
        sys.argv = original_argv
    return 0
