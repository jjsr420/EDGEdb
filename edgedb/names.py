"""Read depot spelling candidates. Only the catalog can confirm an ID is present.

The portable input is one exact path per UTF-8 line. On Windows we can also read
the specific usedhashes.kark shipped in the tested WolvenKit.Common 10.0 build.
All three binary inputs are pinned. The managed assembly is never executed.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
from functools import lru_cache
from collections.abc import Iterator
from pathlib import Path


_ASSEMBLY = (16_662_528, "c781d73e47d3a9a355bd51fae754fb10450c5ec4557097d8751b04137d311830")
_KARK = (2_756_503, "e1f2bf54f5d24660a4a8ecff5694b39d2ca9db4a4a8ca3c3a8900dc71477a9e2")
_KRAKEN = (214_016, "41827e9ce3b4e8a9f8743a6a71d7a893a8ed80b6266e1ecf02b62949ddc4e939")
_RESOURCE_OFFSET = 6_580_796  # Only valid for the exact assembly above
_MAX_LINE = 65_536


def depot_id(name: str) -> str:
    """Exact UTF-8 FNV-1a 64. Case, separators and whitespace are significant."""
    value = 14695981039346656037
    for byte in name.encode("utf-8"):
        value = ((value ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return str(value)


def _require_known(data: bytes, identity: tuple[int, str], label: str) -> None:
    size, digest = identity
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unrecognized {label}. Supply a UTF-8 depot path list instead.")


def _read_known(path: Path, identity: tuple[int, str]) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(identity[0] + 1)
    _require_known(data, identity, path.name)
    return data


def _decode_resource(path: Path) -> bytearray:
    if path.suffix.lower() == ".dll":
        assembly = _read_known(path, _ASSEMBLY)
        payload = assembly[_RESOURCE_OFFSET:_RESOURCE_OFFSET + _KARK[0]]
        _require_known(payload, _KARK, "embedded path dictionary")
    else:
        payload = _read_known(path, _KARK)
    return decode_kark(payload, _MAX_DICTIONARY)


_MAX_DICTIONARY = 256 * 1024 * 1024


@lru_cache(maxsize=1)
def _kraken():
    """Check the DLL once per process and retain its loaded handle."""
    appdata = os.environ.get("APPDATA")
    if os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8 or not appdata:
        raise ValueError("KARK requires Windows x64 and a local REDbridge decoder.")
    decoder = (Path(appdata) / "EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk"
               / "bridge/0.24.0/kraken.dll").resolve(strict=True)
    _read_known(decoder, _KRAKEN)
    # Resolve dependencies only from System32. No probing of input directories.
    library = ctypes.WinDLL(str(decoder), winmode=0x800)
    decompress = library.Kraken_Decompress
    decompress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
    decompress.restype = ctypes.c_int
    return decompress


def decode_kark(payload: bytes, max_size: int) -> bytearray:
    """Decode a bounded KARK block from a trusted local input."""
    if len(payload) <= 8 or payload[:4] != b"KARK":
        raise ValueError("Expected a KARK block")
    size = int.from_bytes(payload[4:8], "little")
    if not 0 < size <= max_size:
        raise ValueError("KARK size exceeds the read budget")
    decompress = _kraken()
    result = bytearray(size + 64)
    destination = (ctypes.c_char * len(result)).from_buffer(result)
    if decompress(payload[8:], len(payload) - 8, destination, size) != size:
        raise ValueError("KARK decompression failed")
    del destination
    del result[size:]
    return result


def _lines(path: Path) -> Iterator[bytes | bytearray]:
    if path.suffix.lower() in {".dll", ".kark"}:
        data = _decode_resource(path)
        pos = 0
        while pos < len(data):
            end = data.find(b"\n", pos)
            if end == -1:
                end = len(data)
            yield data[pos:end]
            pos = end + 1
    else:
        with path.open("rb") as stream:
            while line := stream.readline(_MAX_LINE + 6):
                yield line.removesuffix(b"\n")


def iter_names(path: Path) -> Iterator[str]:
    """Stream exact names including repeated entries. Skip empty lines only."""
    for number, line in enumerate(_lines(Path(path)), start=1):
        if number == 1:
            line = line.removeprefix(b"\xef\xbb\xbf")
        line = line.removesuffix(b"\r")
        if not line:
            continue
        if len(line) > _MAX_LINE or b"\0" in line or b"\r" in line:
            raise ValueError(f"Invalid depot dictionary line {number}")
        yield line.decode("utf-8")
