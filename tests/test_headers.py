"""Hand-built CR2W v195 first segments, independent of archive tools."""

import struct
import unittest

from edgedb.headers import parse_header


_STRINGS = b"\0CMesh\0base\\shared.mesh\0base\\other.mesh\0"
_SHARED = _STRINGS.index(b"base\\shared")
_OTHER = _STRINGS.index(b"base\\other")
_HASH = 2**64 - 3
_STRIDES = (1, 8, 8, 16, 24, 24, 16)
_IMPORT_START = 160 + len(_STRINGS) + 16


def make_header(*, embedded_import=2, embedded_chunk=1, class_index=1):
    names = struct.pack("<IIII", 0, 0, 1, 0)
    imports = b"".join([
        struct.pack("<IHH", _SHARED, class_index, 0),
        struct.pack("<IHH", _SHARED, class_index, 4),
        struct.pack("<IHH", _OTHER, 0, 2),
    ])
    embedded = struct.pack("<IIQ", embedded_import, embedded_chunk, _HASH)
    properties = bytes(16)
    body = bytes(8)
    object_start = _IMPORT_START + len(imports) + len(properties) + 2 * 24 + len(embedded)
    objects_end = object_start + len(body)
    exports = b"".join(
        struct.pack("<HHIIIII", 1, 0, 0, 4, object_start + i * 4, 0, 0)
        for i in range(2)
    )
    tables = (_STRINGS, names, imports, properties, exports, b"", embedded)
    header = bytearray(160)
    struct.pack_into("<4sIIQIIIII", header, 0, b"CR2W", 195, 1, 0, 0, objects_end,
                     objects_end, 0, 2)
    for i, (table, size) in enumerate(zip(tables, _STRIDES, strict=True)):
        if table:
            struct.pack_into("<III", header, 40 + 12 * i, len(header), len(table) // size, 0)
            header.extend(table)
    header.extend(body)
    return bytes(header)


def replace_u32(block, offset, value):
    return block[:offset] + struct.pack("<I", value) + block[offset + 4:]


class HeaderTests(unittest.TestCase):
    def test_repeated_paths_preserve_occurrences_and_embedded_mapping(self):
        block = make_header()
        self.assertEqual(struct.unpack_from("<I", block, 24)[0], len(block))
        result = parse_header(block)
        self.assertEqual((result["version"], result["flags"]), (195, 1))
        imports = result["imports"]
        self.assertEqual(len(imports), 3)
        expected = [
            (r"base\shared.mesh", 0, "CMesh"),
            (r"base\shared.mesh", 4, "CMesh"),
            (r"base\other.mesh", 2, ""),
        ]
        for i, (path, flags, cls) in enumerate(expected):
            item = imports[i]
            self.assertEqual(item["ordinal"], i)
            self.assertEqual(item["path"], path)
            self.assertEqual(item["className"], cls)
            self.assertEqual(item["flags"], flags)
            self.assertEqual(item["offset"], _IMPORT_START + 8 * i)
        self.assertEqual([len(item["embedded"]) for item in imports], [0, 1, 0])
        entry = imports[1]["embedded"][0]
        self.assertEqual(entry["chunk"], 1)
        self.assertEqual(entry["pathHash"], str(_HASH))

    def test_first_and_last_embedded_import_are_one_based(self):
        for index in (1, 3):
            with self.subTest(index=index):
                imports = parse_header(make_header(embedded_import=index))["imports"]
                self.assertEqual([i for i, item in enumerate(imports) if item["embedded"]],
                                 [index - 1])

    def test_class_index_zero_reads_the_first_name(self):
        block = replace_u32(make_header(class_index=0), 160 + len(_STRINGS), 1)
        imports = parse_header(block)["imports"]
        self.assertEqual([item["className"] for item in imports], ["CMesh"] * 3)

    def test_invalid_embedded_references(self):
        for params in ({"embedded_import": 0}, {"embedded_import": 4}, {"embedded_chunk": 2}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                parse_header(make_header(**params))

    def test_reject_invalid_header_or_table_bounds(self):
        block = make_header()
        for label, malformed in [
            ("short header", block[:159]),
            ("magic", b"TEST" + block[4:]),
            ("version", replace_u32(block, 4, 999)),
            ("truncated segment", block[:-1]),
            ("objects end before tables", replace_u32(block, 24, 160)),
            ("string table out of bounds", replace_u32(block, 40, len(block))),
            ("import table out of bounds", replace_u32(block, 64, len(block) - 7)),
            ("impossible import count", replace_u32(block, 68, 0xFFFFFFFF)),
            ("embedded table out of bounds", replace_u32(block, 112, len(block) - 15)),
        ]:
            with self.subTest(label=label), self.assertRaises(ValueError):
                parse_header(malformed)

    def test_reject_bad_string_references(self):
        block = make_header()
        end = 160 + len(_STRINGS)
        for label, malformed in [
            ("path outside strings", replace_u32(block, _IMPORT_START, len(_STRINGS))),
            ("path inside a string", replace_u32(block, _IMPORT_START, _SHARED + 1)),
            ("empty path", replace_u32(block, _IMPORT_START, 0)),
            ("class outside names", make_header(class_index=2)),
            ("name outside strings", replace_u32(block, end + 8, len(_STRINGS))),
            ("unterminated path", block[:end-1] + b"x" + block[end:]),
        ]:
            with self.subTest(label=label), self.assertRaises(ValueError):
                parse_header(malformed)


if __name__ == "__main__":
    unittest.main()
