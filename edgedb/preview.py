"""Read-only, on-demand preview of one stock texture copy.

The preview reads only archive bytes named by the pinned local stock catalog.
It checks the catalog pointer and game build, the archive header and index
hashes, and the decoded file digest. The local REDbridge runtime decodes one
temporary .xbm into one temporary PNG. Nothing is cached or written to the
game folder.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import struct
import subprocess
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer

from .names import decode_kark
from .query import read_info
from .rdar import read_archive
from .stock import game_root as checked_game_root, stamp, version
from .storage import HOME, current, open_readonly, validate_id

MAX_RAW_BYTES = 64 * 1024 * 1024
MAX_STORED_BYTES = 64 * 1024 * 1024
MAX_PNG_BYTES = 32 * 1024 * 1024
MAX_DIMENSION = 16384
DEFAULT_BRIDGE_TIMEOUT = 60
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
KEY_PATTERN = re.compile(r"depot:(0|[1-9][0-9]{0,19})")
_EXE = Path("bin/x64/Cyberpunk2077.exe")
_PC = Path("archive/pc")

# Pinned files of the local REDbridge 0.24.0 / WolvenKit 10.0.0 runtime.
DECODER_FILES = {
    "DirectXTexNet.dll": (22_528, "4a77b44b886fde8d49bc8a294c943f8a5a007fb3ce675907dcbea6a533ffd3a8"),
    "lib/texconv.dll": (857_600, "6f1c84e23ad219dc832b3a1910cc84aa2d94e82912bf10dbe6ae49910a509a41"),
    "lib/DirectXTexNetImpl.dll": (1_061_888, "f375c515e180838d11042c403ca058ff031d1b833929579d823f678e59749b92"),
    "lib/Ijwhost.dll": (117_536, "351bac4584ed1301052458a259232f5cd00a50533f2dab7a0abf6c4c80e1f13f"),
    "WolvenKit.Common.dll": (16_662_528, "c781d73e47d3a9a355bd51fae754fb10450c5ec4557097d8751b04137d311830"),
    "WolvenKit.Modkit.dll": (539_136, "a139038e1781e9b4af223d26f7445e0ac0fab9bad029b61c10c4b59dfbf44b2d"),
}
DECODER_VERSION = "0.24.0"
WOLVENKIT_VERSION = "10.0.0"
DEFAULT_REDBRIDGE_DIR = (
    Path("EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk/bridge") / DECODER_VERSION
)


class PreviewError(ValueError):
    """A named preview failure that the local API can map to an HTTP status."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def as_dict(self):
        return {"code": self.code, "message": self.message}


def normalize_key(value):
    if not isinstance(value, str):
        raise PreviewError("bad_request", "Expected one depot: key.")
    value = value.strip()
    match = KEY_PATTERN.fullmatch(value)
    if not match or int(match.group(1)) >= 2**64:
        raise PreviewError("bad_request", "Expected one depot: key with a decimal unsigned 64-bit ID.")
    return value


def _archive_path(root: Path, name: str) -> Path:
    if not isinstance(name, str) or "\\" in name or name.startswith("/"):
        raise PreviewError("snapshot_mismatch", "The catalog archive name is not a stock archive path.")
    rel = Path(name)
    if (
        rel.is_absolute()
        or len(rel.parts) != 2
        or rel.parts[0] not in ("content", "ep1")
        or rel.suffix.lower() != ".archive"
        or ".." in rel.parts
    ):
        raise PreviewError("snapshot_mismatch", "The catalog archive name is not a stock archive path.")
    base = root / _PC
    path = base / rel
    try:
        resolved = path.resolve(strict=True)
        parent = base.resolve(strict=True)
    except OSError as exc:
        raise PreviewError("source_missing", "The source archive file is missing from the game root.") from exc
    if not resolved.is_relative_to(parent) or not resolved.is_file():
        raise PreviewError("source_missing", "The source archive file is missing from the game root.")
    return path


def resolve_bridge(override=None):
    """Return (runtime folder, REDbridge executable) without executing anything."""
    value = override if override is not None else os.environ.get("EDGEDB_REDBRIDGE")
    if value:
        raw = Path(value).expanduser()
        if raw.is_file():
            return raw.parent, raw
        return raw, raw / "REDbridge.exe"
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise PreviewError("decoder_missing", "APPDATA is not set, so the local REDbridge runtime cannot be found.")
    base = Path(appdata) / DEFAULT_REDBRIDGE_DIR
    return base, base / "REDbridge.exe"


def verify_decoder(base, exe=None):
    """Check the local decoder files against the pinned 0.24.0 / 10.0.0 runtime."""
    base = Path(base)
    exe = Path(exe) if exe is not None else base / "REDbridge.exe"
    if not exe.is_file():
        raise PreviewError("decoder_missing", "The local REDbridge 0.24.0 runtime is not installed.")
    for rel, (size, digest) in DECODER_FILES.items():
        path = base / rel
        if not path.is_file():
            raise PreviewError("decoder_missing", f"A pinned decoder file is missing: {rel}.")
        try:
            if path.stat().st_size != size:
                raise PreviewError("decoder_mismatch", f"Decoder file {rel} does not match the pinned runtime.")
            hasher = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1 << 20), b""):
                    hasher.update(block)
        except PreviewError:
            raise
        except OSError as exc:
            raise PreviewError("decoder_mismatch", f"Could not read decoder file {rel}.") from exc
        if hasher.hexdigest() != digest:
            raise PreviewError("decoder_mismatch", f"Decoder file {rel} does not match the pinned runtime.")
    return exe


def _read_reply(stream, limit=1 << 20):
    size = None
    left = 8192
    while True:
        line = stream.readline(left)
        if not line or len(line) >= left:
            raise ValueError("Truncated or oversized REDbridge header")
        left -= len(line)
        if line in (b"\n", b"\r\n"):
            break
        key, _, value = line.partition(b":")
        if key.strip().lower() == b"content-length":
            if size is not None or not value.strip().isdigit():
                raise ValueError("Invalid REDbridge frame")
            size = int(value.strip())
    if not size or size > limit:
        raise ValueError("Missing or excessive REDbridge body length")
    body = stream.read(size)
    if len(body) != size:
        raise ValueError("Incomplete REDbridge body")
    return json.loads(body)


def render_with_bridge(exe, xbm_path, png_path, *, timeout=DEFAULT_BRIDGE_TIMEOUT):
    """Run REDbridge without a game and decode one temporary .xbm to PNG."""
    exe = Path(exe)
    xbm_path = Path(xbm_path).resolve()
    png_path = Path(png_path).resolve()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = os.environ.copy()
    env.pop("REDBRIDGE_GAME", None)
    try:
        proc = subprocess.Popen(
            [str(exe)],
            cwd=str(xbm_path.parent),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    except OSError as exc:
        raise PreviewError("decoder_failed", "The local REDbridge runtime could not start.") from exc

    def call(seq, method, params):
        request = json.dumps(
            {"jsonrpc": "2.0", "id": seq, "method": method, "params": params},
            separators=(",", ":"),
        ).encode("utf-8")
        timed_out = [False]

        def expire():
            timed_out[0] = True
            try:
                proc.kill()
            except OSError:
                pass

        timer = Timer(timeout, expire)
        timer.start()
        try:
            proc.stdin.write(f"Content-Length: {len(request)}\r\n\r\n".encode("ascii") + request)
            proc.stdin.flush()
            while True:
                message = _read_reply(proc.stdout)
                if "id" not in message:
                    continue
                if message.get("id") != seq:
                    raise PreviewError("decoder_failed", "REDbridge returned an unexpected response ID.")
                if message.get("error"):
                    error = message["error"]
                    detail = error.get("message") if isinstance(error, dict) else error
                    raise PreviewError(
                        "decode_failed",
                        f"REDbridge could not decode this texture: {str(detail)[:300]}",
                    )
                if "result" not in message:
                    raise PreviewError("decoder_failed", "REDbridge returned no result.")
                return message["result"]
        except PreviewError:
            raise
        except (BrokenPipeError, OSError, ValueError, EOFError) as exc:
            if timed_out[0]:
                raise PreviewError("timeout", "The local texture decoder took too long.") from exc
            raise PreviewError("decoder_failed", f"REDbridge communication failed: {str(exc)[:200]}") from exc
        finally:
            timer.cancel()
            timer.join()

    try:
        info = call(1, "bridge.info", {})
        if not isinstance(info, dict):
            raise PreviewError("decoder_failed", "REDbridge returned no status information.")
        reported_version = str(info.get("version", ""))
        reported_wolvenkit = str(info.get("wolvenKit", ""))
        if not reported_version.startswith("0.24.") or reported_wolvenkit != WOLVENKIT_VERSION:
            raise PreviewError(
                "decoder_mismatch",
                "The local REDbridge runtime does not report 0.24.x / WolvenKit 10.0.0.",
            )
        if info.get("gameLoaded") is not False or info.get("archives", 0) not in (0, None):
            raise PreviewError("decoder_mismatch", "The texture decoder must run without a loaded game.")
        result = call(2, "texture.fileToPng", {"file": str(xbm_path), "outFile": str(png_path)})
        if not isinstance(result, dict):
            raise PreviewError("decoder_failed", "REDbridge returned an unexpected texture result.")
        reported_file = result.get("file")
        if reported_file and Path(reported_file).resolve() != png_path:
            raise PreviewError("decoder_failed", "REDbridge wrote a different output file.")
        return {"version": reported_version, "wolvenKit": reported_wolvenkit}
    finally:
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def _extract_payload(stream, archive, prov, *, max_raw, max_stored):
    lo, hi = int(prov["segLo"]), int(prov["segHi"])
    ordinal = int(prov["ordinal"])
    if not 0 <= ordinal < len(archive.rows):
        raise PreviewError("snapshot_mismatch", "The catalog file ordinal is outside the archive index.")
    if not 0 <= lo < hi <= archive.segment_count:
        raise PreviewError("snapshot_mismatch", "The catalog segment range is outside the archive index.")
    row = archive.rows[ordinal]
    if (
        row[1] != prov["k"][6:]
        or row[2] != prov["digest"]
        or row[3] != lo
        or row[4] != hi
        or row[5] != int(prov["storedSize"])
        or row[6] != int(prov["rawSize"])
    ):
        raise PreviewError("snapshot_mismatch", "The archive index entry does not match the pinned catalog.")

    count = hi - lo
    table_start = archive.index_offset + 28 + 56 * len(archive.rows) + 16 * lo
    stream.seek(table_start)
    table = stream.read(16 * count)
    if len(table) != 16 * count:
        raise PreviewError("source_changed", "The archive segment table is truncated.")

    # RDAR file rows use two different representations. The first segment is the
    # decoded CR2W header/object block. Later segments are the CR2W buffer blobs kept
    # in their stored (often KARK-compressed) form; WolvenKit reads that representation
    # directly. The archive SHA-1 covers the same mixed byte stream.
    out = bytearray()
    stored_seen = 0
    raw_seen = 0
    for index in range(count):
        pos, stored, raw = struct.unpack_from("<QII", table, 16 * index)
        if not (0 < raw and 0 < stored and pos + stored <= archive.size):
            raise PreviewError("source_changed", "The archive segment bounds are invalid.")
        if stored > max_stored or stored_seen + stored > max_stored or raw > max_raw:
            raise PreviewError("too_large", "The stored texture exceeds the preview size limit.")
        stream.seek(pos)
        data = stream.read(stored)
        if len(data) != stored:
            raise PreviewError("source_changed", "The archive segment is truncated.")
        stored_seen += stored
        raw_seen += raw
        if index == 0:
            if data[:4] == b"KARK":
                if len(data) < 8 or int.from_bytes(data[4:8], "little") != raw:
                    raise PreviewError("decode_failed", "KARK and archive segment sizes disagree.")
                try:
                    block = decode_kark(data, raw)
                except FileNotFoundError as exc:
                    raise PreviewError("decoder_missing", "The local KARK decoder is missing.") from exc
                except ValueError as exc:
                    text = str(exc)
                    if text.startswith("Unrecognized kraken.dll") or text.startswith("KARK requires"):
                        raise PreviewError(
                            "decoder_mismatch", "The local KARK decoder does not match the pinned runtime."
                        ) from exc
                    raise PreviewError("decode_failed", f"KARK decode failed: {text}") from exc
                if len(block) != raw:
                    raise PreviewError("source_changed", "Decoded segment size differs from the archive index.")
                piece = bytes(block)
            else:
                if stored != raw:
                    raise PreviewError("decode_failed", "Unknown archive compression.")
                piece = data
        else:
            piece = data
        if len(out) + len(piece) > max_raw + max_stored:
            raise PreviewError("too_large", "The stored texture exceeds the preview size limit.")
        out += piece

    if stored_seen != int(prov["storedSize"]) or raw_seen != int(prov["rawSize"]):
        raise PreviewError("snapshot_mismatch", "Archive segment sizes differ from the catalog.")
    if hashlib.sha1(out).hexdigest() != prov["digest"]:
        raise PreviewError("digest_mismatch", "Extracted texture bytes do not match the archive digest.")
    if out[:4] != b"CR2W":
        raise PreviewError("decode_failed", "The extracted resource is not a CR2W texture.")
    return bytes(out)


def _read_png(path: Path, *, max_png, max_dimension):
    try:
        stat = path.stat()
    except OSError as exc:
        raise PreviewError("decode_failed", "The decoder did not write a PNG file.") from exc
    if stat.st_size <= 0:
        raise PreviewError("png_invalid", "The decoder wrote an empty PNG file.")
    if stat.st_size > max_png:
        raise PreviewError("too_large", "The texture PNG exceeds the preview size limit.")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise PreviewError("decode_failed", "The preview PNG file could not be read.") from exc
    if len(data) > max_png:
        raise PreviewError("too_large", "The texture PNG exceeds the preview size limit.")
    if len(data) < 33 or data[:8] != PNG_SIGNATURE:
        raise PreviewError("png_invalid", "The decoder output is not a valid PNG file.")
    if data[8:16] != b"\x00\x00\x00\rIHDR":
        raise PreviewError("png_invalid", "The decoder PNG has no valid IHDR header.")
    width, height = struct.unpack(">II", data[16:24])
    if width > max_dimension or height > max_dimension:
        raise PreviewError("too_large", "The texture dimensions exceed the preview limit.")
    if width == 0 or height == 0:
        raise PreviewError("png_invalid", "The decoder PNG has invalid dimensions.")
    if data[-12:-4] != b"\x00\x00\x00\x00IEND":
        raise PreviewError("png_invalid", "The decoder PNG is incomplete.")
    return data, width, height


def preview_texture(
    key,
    *,
    out,
    catalog="stock251",
    game_root=None,
    redbridge=None,
    home=None,
    bridge_timeout=DEFAULT_BRIDGE_TIMEOUT,
    max_raw=MAX_RAW_BYTES,
    max_stored=MAX_STORED_BYTES,
    max_png=MAX_PNG_BYTES,
    max_dimension=MAX_DIMENSION,
):
    """Decode one stock .xbm copy to PNG at ``out`` and return provenance metadata."""
    key = normalize_key(key)
    try:
        catalog = validate_id(catalog)
    except ValueError as exc:
        raise PreviewError("bad_request", str(exc)) from exc
    try:
        timeout = float(bridge_timeout)
    except (TypeError, ValueError) as exc:
        raise PreviewError("bad_request", "Invalid decoder timeout.") from exc
    if not 0 < timeout <= 3600:
        raise PreviewError("bad_request", "Decoder timeout must be between 1 second and 1 hour.")
    game_root = game_root if game_root is not None else os.environ.get("EDGEDB_GAME_ROOT")
    if not game_root:
        raise PreviewError("game_root_missing", "Set EDGEDB_GAME_ROOT to the local game folder.")
    try:
        root = checked_game_root(game_root)
    except (OSError, ValueError) as exc:
        raise PreviewError("game_root_invalid", f"The game root is not usable: {exc}") from exc
    exe = root / _EXE
    if not exe.is_file():
        raise PreviewError("game_root_invalid", "The game root has no bin/x64/Cyberpunk2077.exe.")
    build = version(exe)
    if build == "unknown":
        raise PreviewError("game_root_invalid", "The game build could not be read from the executable.")
    home = Path(home) if home is not None else HOME

    try:
        db_path = current(home, catalog)
    except FileNotFoundError as exc:
        raise PreviewError("catalog_missing", f"Catalog {catalog} is not published in the local catalog folder.") from exc
    except (KeyError, ValueError, OSError) as exc:
        raise PreviewError("snapshot_mismatch", f"The catalog pointer for {catalog} is invalid.") from exc
    if not db_path.is_file():
        raise PreviewError("catalog_missing", f"Catalog {catalog} database is missing. Build the stock catalog first.")

    try:
        db = open_readonly(db_path)
    except (OSError, sqlite3.Error) as exc:
        raise PreviewError("snapshot_mismatch", "The pinned catalog database is unreadable.") from exc

    with closing(db):
        try:
            info = read_info(db)
            if info.get("id") != catalog:
                raise PreviewError("snapshot_mismatch", "Catalog ID does not match the catalog pointer.")
            if db_path.stem != f"{catalog}-{info.get('snapshot')}":
                raise PreviewError("snapshot_mismatch", "Catalog pointer and snapshot disagree.")
            if info.get("kind") != "stock":
                raise PreviewError("snapshot_mismatch", "Only stock catalogs can be previewed.")
            if info.get("build") != build:
                raise PreviewError(
                    "snapshot_mismatch",
                    f"Game build {build} does not match catalog build {info.get('build')}.",
                )
            name_rows = db.execute(
                "SELECT name FROM names WHERE k=? AND lower(name) LIKE '%.xbm' ORDER BY name",
                (key,),
            ).fetchall()
            if not name_rows:
                raise PreviewError("not_texture", f"This key has no .xbm name in {catalog}.")
            name = name_rows[0][0]
            prov_rows = [
                dict(row)
                for row in db.execute(
                    "SELECT k, sid, ordinal, digest, storedSize, rawSize, segLo, segHi "
                    "FROM providers WHERE k=? ORDER BY sid, ordinal",
                    (key,),
                ).fetchall()
            ]
            if not prov_rows:
                raise PreviewError("not_found", f"No stored copy of this texture is recorded in {catalog}.")
            prov = prov_rows[0]
            copies = len({(row["sid"], row["ordinal"]) for row in prov_rows})
            source_row = db.execute(
                "SELECT id, name, stamp, header, idx, size, total FROM sources WHERE id=?",
                (prov["sid"],),
            ).fetchone()
            if source_row is None:
                raise PreviewError("not_found", "The archive source row for this copy is missing.")
            source = dict(source_row)
        except PreviewError:
            raise
        except (KeyError, ValueError, sqlite3.Error) as exc:
            raise PreviewError("snapshot_mismatch", "The pinned catalog database is unreadable.") from exc

    if (
        not isinstance(prov.get("digest"), str)
        or not re.fullmatch("[0-9a-f]{40}", prov["digest"])
        or not isinstance(source.get("header"), str)
        or not re.fullmatch("[0-9a-f]{64}", source["header"])
        or not isinstance(source.get("idx"), str)
        or not re.fullmatch("[0-9a-f]{64}", source["idx"])
    ):
        raise PreviewError("snapshot_mismatch", "The pinned catalog has an invalid digest value.")
    try:
        raw_size = int(prov["rawSize"])
        stored_size = int(prov["storedSize"])
        expected_total = int(source["total"])
        expected_size = int(source["size"])
    except (TypeError, ValueError) as exc:
        raise PreviewError("snapshot_mismatch", "The pinned catalog has invalid size values.") from exc
    if raw_size <= 0 or stored_size <= 0:
        raise PreviewError("snapshot_mismatch", "The pinned catalog has an empty texture size.")
    if raw_size > max_raw or stored_size > max_stored:
        raise PreviewError("too_large", "The stored texture exceeds the preview size limit.")

    path = _archive_path(root, source["name"])
    try:
        # The catalog stamp records the scan-time file identity and is not portable to
        # another install. Use the current identity only to detect a change during this read;
        # the header, index and file digest checks prove the archive matches the catalog.
        state = stamp(path)
        archive = read_archive(path)
    except PreviewError:
        raise
    except (OSError, ValueError) as exc:
        raise PreviewError("source_changed", f"The source archive index is not readable: {exc}") from exc
    if (
        archive.header_sha256 != source["header"]
        or archive.index_sha256 != source["idx"]
        or len(archive.rows) != expected_total
        or archive.size != expected_size
    ):
        raise PreviewError("source_changed", "The source archive differs from the published stock inventory.")

    try:
        with path.open("rb") as stream:
            payload = _extract_payload(stream, archive, prov, max_raw=max_raw, max_stored=max_stored)
            if stamp(path) != state:
                raise PreviewError("source_changed", "The source archive changed while it was read.")
    except PreviewError:
        raise
    except OSError as exc:
        raise PreviewError("source_changed", "The source archive could not be read.") from exc

    out_path = Path(out).resolve()
    if out_path.is_relative_to(root):
        raise PreviewError("bad_request", "Choose an output path outside the game folder.")

    with TemporaryDirectory(prefix="edgedb-preview-") as temp:
        folder = Path(temp)
        xbm_path = folder / "texture.xbm"
        png_path = folder / "preview.png"
        xbm_path.write_bytes(payload)
        base, bridge_exe = resolve_bridge(redbridge)
        bridge_exe = verify_decoder(base, bridge_exe)
        decode_info = render_with_bridge(bridge_exe, xbm_path, png_path, timeout=timeout)
        png, width, height = _read_png(png_path, max_png=max_png, max_dimension=max_dimension)

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(png)
    except OSError as exc:
        raise PreviewError("internal", "The preview PNG could not be written to the output path.") from exc

    return {
        "key": key,
        "catalog": catalog,
        "name": name,
        "archive": source["name"],
        "sid": int(prov["sid"]),
        "ordinal": int(prov["ordinal"]),
        "copies": copies,
        "rawBytes": raw_size,
        "storedBytes": stored_size,
        "pngBytes": len(png),
        "width": width,
        "height": height,
        "snapshot": info["snapshot"],
        "build": build,
        "digest": prov["digest"],
        "headerSha256": archive.header_sha256,
        "indexSha256": archive.index_sha256,
        "decoder": f"REDbridge {decode_info.get('version', DECODER_VERSION)} / WolvenKit "
        f"{decode_info.get('wolvenKit', WOLVENKIT_VERSION)}",
    }


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Read-only local texture preview for the EDB Explorer.")
    parser.add_argument("key", help="depot:<decimal> key")
    parser.add_argument("--catalog", default="stock251", help="stock catalog ID (default: stock251)")
    parser.add_argument("--out", required=True, help="PNG output path in the OS temp folder")
    parser.add_argument("--game-root", default=os.environ.get("EDGEDB_GAME_ROOT"))
    parser.add_argument("--redbridge", default=os.environ.get("EDGEDB_REDBRIDGE"))
    parser.add_argument("--bridge-timeout", type=float, default=DEFAULT_BRIDGE_TIMEOUT)
    args = parser.parse_args(argv)
    try:
        result = preview_texture(
            args.key,
            out=args.out,
            catalog=args.catalog,
            game_root=args.game_root,
            redbridge=args.redbridge,
            bridge_timeout=args.bridge_timeout,
        )
    except PreviewError as exc:
        print(json.dumps({"ok": False, "error": exc.as_dict()}, ensure_ascii=False))
        return 1
    except Exception:
        print(json.dumps({"ok": False, "error": {"code": "internal", "message": "Texture preview failed."}}))
        return 1
    print(json.dumps({"ok": True, **result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
