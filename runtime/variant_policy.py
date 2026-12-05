"""Public discovery and validation scope; developer launchers remain maintainable."""
from collections.abc import Iterable as _VisibilityIterable



def user_variant_allowed(filename: str) -> bool:
    name = str(filename).replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return "-wx-" not in name.replace("_", "-")


def require_user_variants_allowed(filenames: _VisibilityIterable[str]) -> None:
    rejected = [str(name) for name in filenames if not user_variant_allowed(name)]
    if rejected:
        raise ValueError("Developer-only variants excluded from automated validation by user policy: " + ", ".join(rejected))
