"""Portable, synthetic checks for raw sound indexes and explicit paths."""

from io import BytesIO
from struct import pack
import unittest

from edgedb.media import inspect_media, opus_candidate


def inspect(data, kind):
    prefix = b"other archive content"
    stream = BytesIO(prefix + data + b"tail outside segment")
    return inspect_media(stream, len(prefix), len(data), kind)


def chunk(tag, body):
    return tag + pack("<I", len(body)) + body


def bank_header(version=150):
    return chunk(b"BKHD", pack("<II", version, 0xFFFFFFFF) + bytes(40))


def opus_table(position=82):
    return b"".join((
        b"SND \x02\x00\x00\xf0\x00\x00\x00\x00",
        pack("<II", 3, 2),
        pack("<III", 19, 0xFFFFFFFF, 42),
        pack("<HHH", 0, 0, 7),
        pack("<III", 0, position, 0),
        pack("<HHH", 64, 64, 64),
        pack("<III", 82, 86, 90),
        pack("<III", 200, 420, 640),
        bytes(8),
    ))


class MediaTests(unittest.TestCase):
    def test_json_paths_keep_spelling_and_locations(self):
        data = br'[{"ResourcePath":"A\\B.bnk"},{"ResourcePath":"A\\B.bnk"}]'
        result = inspect(data, "Plain JSON")
        self.assertEqual(result["status"], "inspected")
        self.assertEqual(result["numeric"], [])
        self.assertEqual(result["links"], [
            dict(path=r"A\B.bnk", role="resource-path", location=f"$[{i}].ResourcePath",
                 offset=None) for i in range(2)
        ])
        for unknown in (b'[{"Name":"test"}]', b"{}"):
            self.assertEqual(inspect(unknown, "Plain JSON")["status"], "unsupported")
        for invalid in (b'[{"ResourcePath":""}]', b"bad JSON"):
            with self.subTest(data=invalid), self.assertRaises(ValueError):
                inspect(invalid, "Plain JSON")

    def test_wwise_metadata_uses_relative_offsets_and_skips_payloads(self):
        header = bank_header()
        index = chunk(b"DIDX", pack("<III", 42, 2, 8))
        data = chunk(b"DATA", b"a" * 64)
        name = chunk(b"STID", pack("<IIIB", 1, 1, 459, 3) + b"sfx")
        block = header + index + data + name
        start = len(header + index) + 8

        class Reader(BytesIO):
            def read(self, count=-1):
                if count < 0 or self.tell() < start + 64 and self.tell() + count > start:
                    raise AssertionError("Read an audio payload")
                return super().read(count)

        result = inspect_media(Reader(block), 0, len(block), "Wwise bank")
        self.assertEqual(result["status"], "inspected")
        self.assertFalse(result["links"])
        bank, media, match = result["numeric"]
        self.assertEqual((bank["namespace"], bank["role"], bank["id"], bank["offset"]),
                         ("wwise.bank", "identity", "4294967295", 12))
        self.assertEqual((media["namespace"], media["id"], media["position"], media["size"]),
                         ("wwise.media", "42", 2, 8))
        self.assertEqual(media["offset"], len(header) + 8)
        self.assertEqual((match["role"], match["name"], match["id"]), ("bank-name", "sfx", "459"))
        self.assertEqual(match["offset"], len(header + index + data) + 16)

    def test_wwise_boundaries_and_unknown_versions(self):
        self.assertEqual(inspect(bank_header(1), "Wwise bank")["status"], "unsupported")
        header = bank_header()
        for suffix in (
            b"bad",
            b"DATA" + pack("<I", 0xFFFFFFFF),
            chunk(b"DIDX", b"short") + chunk(b"DATA", b"x"),
            chunk(b"DIDX", pack("<III", 42, 0, 6)) + chunk(b"DATA", b"12345"),
            chunk(b"STID", pack("<IIIB", 1, 1, 42, 6) + b"tiny"),
            header,
        ):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                inspect(header + suffix, "Wwise bank")

    def test_opus_numeric_intervals_do_not_invent_links(self):
        result = inspect(opus_table(), "Audio index")
        self.assertEqual(result["status"], "inspected")
        self.assertFalse(result["links"])
        entries = result["numeric"]
        self.assertEqual(len(entries), 3)
        self.assertEqual(
            [(e["container"], e["position"], e["size"]) for e in entries],
            [(0, 0, 82), (0, 82, 86), (7, 0, 90)],
        )
        self.assertEqual((entries[1]["namespace"], entries[1]["id"], entries[1]["offset"]),
                         ("opus.audio", "4294967295", 24))
        self.assertEqual(opus_candidate(7), r"base\sound\soundbanks\sfx_container_7.opuspak")
        with self.assertRaises(ValueError):
            opus_candidate(65536)

    def test_opus_inconsistent_tables(self):
        for data in (opus_table()[:-1], opus_table(83), opus_table(1), b"bad"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                inspect(data, "Audio index")

    def test_audio_video_and_icu_require_no_payload_reads(self):
        for kind in ("RIFF audio", "Bink video", "ICU data"):
            result = inspect_media(BytesIO(), 123, 2**31, kind)
            self.assertEqual(result["status"], "no-table")
            self.assertFalse(result["links"] or result["numeric"])
        self.assertEqual(inspect(b"unknown", "other")["status"], "unsupported")

    def test_budget_and_short_reads(self):
        for length in (1 << 30, 500):
            with self.assertRaises(ValueError):
                inspect_media(BytesIO(b"[]"), 0, length, "Plain JSON")


if __name__ == "__main__":
    unittest.main()
