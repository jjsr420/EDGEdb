"""Input locations for offline tools. Resolving a path never approves its contents."""
import os
from pathlib import Path

from .stock import _local
from .types_index import BRIDGE


DEFAULT_REDBRIDGE_DIR = Path("EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk/bridge") / BRIDGE
DEFAULT_STOCK_ROOTS = {
    "stock25": Path(r"E:\Project_Re2077\Cyberpunk 2077"),
    "stock251": Path(r"E:\2077NewOrleans"),
}
DEFAULT_FRESH_ROOT = Path(r"E:\2077\Cyberpunk 2077")


def _game_path(variable, default):
    value = os.environ.get(variable)
    # Preserve lexical components for the stock readers' redirect and file checks.
    return _local(Path(value).expanduser()) if value else default


def stock_roots():
    """Get both stock locations without opening either game installation."""
    return {name: _game_path(f"EDGEDB_{name.upper()}_ROOT", default)
            for name, default in DEFAULT_STOCK_ROOTS.items()}


def fresh_root():
    """Alternate 2.51 input for follow-up studies, separate from the catalog roots."""
    return _game_path("EDGEDB_FRESH_ROOT", DEFAULT_FRESH_ROOT)


def bridge_paths(override=None, *, fallback=None):
    """Return the REDbridge directory and executable. DLL-only tools need no EXE."""
    value = override or os.environ.get("EDGEDB_REDBRIDGE")
    if value:
        path = Path(value).expanduser().absolute()
        if path.suffix.lower() == ".exe":
            return path.parent, path
        base = path
    elif fallback is not None:
        base = Path(fallback)
    elif os.environ.get("APPDATA"):
        base = Path(os.environ["APPDATA"]) / DEFAULT_REDBRIDGE_DIR
    else:
        raise ValueError("Set EDGEDB_REDBRIDGE to the REDbridge 0.24.0 folder or executable.")
    return base, base / "REDbridge.exe"


def development_bridge():
    """Keep the original sibling checkout preference for the schema studies."""
    sibling = Path(__file__).resolve().parents[2] / "EDGEkit-dev/runtime/REDbridge"
    fallback = sibling if not os.environ.get("APPDATA") or sibling.is_dir() else None
    return bridge_paths(fallback=fallback)[0]
