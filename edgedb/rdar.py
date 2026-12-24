"""Read the physical file, segment and dependency tables of a stock RDAR v12.

Every file row keeps its zero-based ordinal, including repeated path IDs.
Ranges are half-open. The digest field is copied from the index. Reading this
metadata does not verify payloads or determine which provider the game selects.
"""

from __future__ import annotations

import hashlib
import os
from array import array
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from struct import Struct
from typing import BinaryIO, ClassVar, Generic, TypeVar, overload

_HEADER = Struct("<4sIQIQIQ")
_PREFIX = Struct("<IIQIII")
_FILE = Struct("<Q8xIIIII20s")
_SEGMENT = Struct("<QII")
_DEPENDENCY = Struct("<Q")
_CHUNK_SEGMENTS = 8192
_MAX_INDEX_BYTES = 128 * 1024 * 1024

# ordinal, path ID, digest, first/end segment, stored/raw bytes, first/end dependency
FileRow = tuple[int, str, str, int, int, int, int, int, int]
_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class _Records(Sequence[_T], Generic[_T]):
    """Keep packed tables in memory. Decode only the requested rows."""

    data: bytes = field(repr=False)
    stride: ClassVar[int]

    def __len__(self) -> int:
        return len(self.data) // self.stride

    @overload
    def __getitem__(self, i: int) -> _T:
        ...

    @overload
    def __getitem__(self, i: slice) -> tuple[_T, ...]:
        ...

    def __getitem__(self, i: int | slice) -> _T | tuple[_T, ...]:
        if isinstance(i, slice):
            return tuple(self._decode(j) for j in range(*i.indices(len(self))))
        if i < 0:
            i += len(self)
        if not 0 <= i < len(self):
            raise IndexError(i)
        return self._decode(i)

    def _decode(self, ordinal: int) -> _T:
        raise NotImplementedError


class _Dependencies(_Records[str]):
    stride = _DEPENDENCY.size

    def _decode(self, ordinal: int) -> str:
        return str(_DEPENDENCY.unpack_from(self.data, ordinal * self.stride)[0])


@dataclass(frozen=True, slots=True)
class _FileRows(_Records[FileRow]):
    stride = _FILE.size
    stored: array = field(repr=False)
    raw: array = field(repr=False)

    def _decode(self, ordinal: int) -> FileRow:
        key, _, start, end, dep_start, dep_end, digest = _FILE.unpack_from(
            self.data, ordinal * self.stride
        )
        return (
            ordinal, str(key), digest.hex(), start, end,
            self.stored[end] - self.stored[start],
            self.raw[end] - self.raw[start],
            dep_start, dep_end,
        )


@dataclass(frozen=True, slots=True)
class ArchiveIndex:
    size: int
    header_sha256: str
    index_sha256: str
    index_offset: int
    index_size: int
    segment_count: int
    rows: Sequence[FileRow]
    dependencies: Sequence[str]


def _read_exact(stream: BinaryIO, length: int) -> bytes:
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Truncated RDAR header or index")
    return data


def _identity(stat: os.stat_result) -> tuple[int, ...]:
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def read_archive(path: Path, *, max_index_bytes: int = _MAX_INDEX_BYTES) -> ArchiveIndex:
    """Validate the header and complete index without reading payloads.

    The default allocation guard is per archive and can be raised for larger
    inputs. No open file handles are needed to query the returned sequences.
    """
    path = Path(path)
    with path.open("rb", buffering=0) as stream:
        stat = os.fstat(stream.fileno())
        header = _read_exact(stream, _HEADER.size)
        magic, version, offset, length, debug, debug_len, size = _HEADER.unpack(header)
        if magic != b"RDAR" or version != 12:
            raise ValueError("Expected an RDAR v12 archive")
        if size != stat.st_size:
            raise ValueError("RDAR declared size differs from file length")
        if offset < _HEADER.size or length < _PREFIX.size or offset + length > size:
            raise ValueError("Invalid RDAR index bounds")
        if length > max_index_bytes:
            raise ValueError(f"RDAR index size {length} exceeds limit {max_index_bytes}")
        if debug_len and (
            debug < _HEADER.size or debug + debug_len > size
            or (debug < offset + length and debug + debug_len > offset)
        ):
            raise ValueError("Invalid RDAR debug bounds")

        stream.seek(offset)
        prefix = _read_exact(stream, _PREFIX.size)
        start, extent, _, file_count, seg_count, dep_count = _PREFIX.unpack(prefix)
        file_bytes = file_count * _FILE.size
        dep_bytes = dep_count * _DEPENDENCY.size
        expected = _PREFIX.size + file_bytes + seg_count * _SEGMENT.size + dep_bytes
        if start != 8 or extent != length - 8 or expected != length:
            raise ValueError("Invalid RDAR index prefix or table sizes")

        index_hash = hashlib.sha256(prefix)
        files = _read_exact(stream, file_bytes)
        index_hash.update(files)
        for ordinal, row in enumerate(_FILE.iter_unpack(files)):
            _, inline, first, end, dep_first, dep_end, _ = row
            if not first < end <= seg_count or inline >= end - first:
                raise ValueError(f"Invalid segment span in file row {ordinal}")
            if not dep_first <= dep_end <= dep_count:
                raise ValueError(f"Invalid dependency span in file row {ordinal}")

        # Prefix sums keep file size queries constant-time even if two file
        # records share segments. Never allocate based on decompressed sizes.
        stored = array("Q", [0])
        raw = array("Q", [0])
        for base in range(0, seg_count, _CHUNK_SEGMENTS):
            count = min(_CHUNK_SEGMENTS, seg_count - base)
            chunk = _read_exact(stream, count * _SEGMENT.size)
            index_hash.update(chunk)
            for i, (pos, compressed, unpacked) in enumerate(_SEGMENT.iter_unpack(chunk), base):
                stop = pos + compressed
                if (
                    pos < _HEADER.size or stop > size
                    or (pos < offset + length and stop > offset)
                    or (debug_len and pos < debug + debug_len and stop > debug)
                ):
                    raise ValueError(f"Invalid data bounds in segment {i}")
                stored.append(stored[-1] + compressed)
                raw.append(raw[-1] + unpacked)
        deps = _read_exact(stream, dep_bytes)
        index_hash.update(deps)
        if (
            _identity(stat) != _identity(os.fstat(stream.fileno()))
            or _identity(stat) != _identity(path.stat())
        ):
            raise ValueError("RDAR archive changed during index read")

    return ArchiveIndex(
        size, hashlib.sha256(header).hexdigest(), index_hash.hexdigest(),
        offset, length, seg_count, _FileRows(files, stored, raw), _Dependencies(deps),
    )
