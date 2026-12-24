"""Bounded readers for non-CR2W stock metadata.

Offsets refer to the start of the resource. Numeric entries describe records
in the source, not playback or event dispatch. Only explicit ResourcePath
strings are returned as links. Media payloads are skipped by seeking.
"""

import json
from struct import iter_unpack, unpack_from

_MAX_TABLE_BYTES = 8 * 1024 * 1024
_MAX_ENTRIES = 100_000
_NO_TABLE = {
    "RIFF audio": "RIFF/WAVE audio. No external reference table inspected.",
    "Bink video": "Bink video. No external reference table inspected.",
    "ICU data": "ICU localization data. No depot reference table inspected.",
}


def opus_candidate(container: int) -> str:
    """Candidate spelling observed on stock 2.5. Check provider and byte spans."""
    if not 0 <= container <= 65535:
        raise ValueError("Opus container ID outside unsigned 16-bit range")
    return fr"base\sound\soundbanks\sfx_container_{container}.opuspak"


def _result(summary, *, status="inspected", links=None, numeric=None):
    return dict(status=status, summary=summary, links=links or [], numeric=numeric or [])


def _json_paths(data):
    try:
        records = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed JSON metadata") from exc
    if not isinstance(records, list) or not all(
        isinstance(row, dict) and isinstance(row.get("ResourcePath"), str)
        for row in records
    ):
        return _result("Unrecognized JSON resource table.", status="unsupported")
    if len(records) > _MAX_ENTRIES:
        raise ValueError("JSON record count exceeds budget")
    links = []
    for i, row in enumerate(records):
        path = row["ResourcePath"]
        if not path or "\0" in path or len(path.encode("utf-8")) > 65536:
            raise ValueError(f"Invalid JSON ResourcePath at row {i}")
        links.append(dict(path=path, location=f"$[{i}].ResourcePath", offset=None,
                          role="resource-path"))
    return _result(f"JSON array with {len(links)} explicit ResourcePath entries.", links=links)


def _opus(data):
    # The observed v2 table has six parallel arrays, then a separate trailer.
    if len(data) < 20 or data[:4] != b"SND ":
        raise ValueError("Invalid Opus index header")
    if data[4:12] != b"\x02\x00\x00\xf0\x00\x00\x00\x00":
        return _result("Unsupported Opus index version.", status="unsupported")
    count, words = unpack_from("<II", data, 12)
    if count > _MAX_ENTRIES or 20 + count * 20 + words * 4 != len(data):
        raise ValueError("Invalid Opus index dimensions")
    numeric = []
    ends = {}
    for i in range(count):
        offset = 20 + i * 4
        media_id = unpack_from("<I", data, offset)[0]
        container = unpack_from("<H", data, 20 + count * 4 + i * 2)[0]
        position = unpack_from("<I", data, 20 + count * 6 + i * 4)[0]
        size = unpack_from("<I", data, 20 + count * 12 + i * 4)[0]
        if not size or position != ends.get(container, 0):
            raise ValueError(f"Discontinuous Opus container span at row {i}")
        ends[container] = position + size
        numeric.append(dict(namespace="opus.audio", id=str(media_id), role="container-entry",
                            location=f"Opus.entries[{i}]", offset=offset,
                            container=container, position=position, size=size))
    return _result(
        f"Opus index with {count} numeric entries across {len(ends)} container IDs. "
        "Internal ranges checked. Container paths and trailing words are outside this table.",
        numeric=numeric,
    )


def _bank(read, stored):
    chunks = {}
    at = 0
    for _ in range(256):
        if at == stored:
            break
        tag, size = unpack_from("<4sI", read(at, 8))
        if at + 8 + size > stored or (at == 0 and tag != b"BKHD"):
            raise ValueError("Invalid Wwise chunk header")
        if tag in (b"BKHD", b"DATA", b"DIDX", b"STID"):
            if tag in chunks:
                raise ValueError("Duplicate Wwise table")
            chunks[tag] = at + 8, size
        at += 8 + size
    if at != stored or b"BKHD" not in chunks or chunks[b"BKHD"][1] < 8:
        raise ValueError("Invalid Wwise bank structure")
    version, bank_id = unpack_from("<II", read(8, 8))
    if version != 150:
        return _result(f"Unsupported Wwise bank version {version}.", status="unsupported")
    numeric = [dict(namespace="wwise.bank", id=str(bank_id), role="identity",
                    location="BKHD.bankId", offset=12)]
    media_count = name_count = 0
    if b"DIDX" in chunks:
        index, length = chunks[b"DIDX"]
        if b"DATA" not in chunks or length % 12 or length // 12 > _MAX_ENTRIES:
            raise ValueError("Invalid Wwise media index")
        media_count = length // 12
        for i, (media_id, position, size) in enumerate(iter_unpack("<III", read(index, length))):
            if position + size > chunks[b"DATA"][1]:
                raise ValueError(f"Wwise media span outside DATA at row {i}")
            numeric.append(dict(namespace="wwise.media", id=str(media_id), role="embedded",
                                location=f"DIDX[{i}]", offset=index + 12 * i,
                                position=position, size=size))
    if b"STID" in chunks:
        index, length = chunks[b"STID"]
        table = read(index, length)
        if length < 8:
            raise ValueError("Truncated STID header")
        category, name_count = unpack_from("<II", table)
        if category != 1 or name_count > _MAX_ENTRIES:
            raise ValueError("Unsupported STID table")
        at = 8
        for i in range(name_count):
            if at + 5 > length:
                raise ValueError("Truncated STID entry")
            key, size = unpack_from("<IB", table, at)
            if not size or at + 5 + size > length:
                raise ValueError("Invalid STID name span")
            try:
                name = table[at + 5:at + 5 + size].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("Invalid STID name encoding") from exc
            numeric.append(dict(namespace="wwise.bank", id=str(key), name=name, role="bank-name",
                                location=f"STID[{i}]", offset=index + at))
            at += 5 + size
        if at != length:
            raise ValueError("Unexpected trailing STID data")
    return _result(
        f"Wwise v150 bank identity, {media_count} DATA-relative media spans and "
        f"{name_count} bank names. Event logic and audio payloads were skipped.",
        numeric=numeric,
    )


def inspect_media(stream, pos: int, stored: int, kind: str) -> dict:
    """Inspect a signature-classified uncompressed segment in a read-only stream."""
    if pos < 0 or stored <= 0:
        raise ValueError("Invalid media segment bounds")

    def read(start, length):
        if start < 0 or length < 0 or start + length > stored or length > _MAX_TABLE_BYTES:
            raise ValueError("Invalid media table span or read budget exceeded")
        stream.seek(pos + start)
        data = stream.read(length)
        if len(data) != length:
            raise ValueError("Truncated media metadata")
        return data

    if kind in _NO_TABLE:
        return _result(_NO_TABLE[kind], status="no-table")
    if kind == "Plain JSON":
        return _json_paths(read(0, stored))
    if kind == "Audio index":
        return _opus(read(0, stored))
    if kind == "Wwise bank":
        return _bank(read, stored)
    return _result("Unrecognized media kind.", status="unsupported")
