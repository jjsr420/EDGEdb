"""Offline tests of resumable release downloads using only synthetic data."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from urllib.error import HTTPError

from tools import download_database as dl


def describe(name, data):
    return {"name": name, "bytes": len(data), "sha256": sha256(data).hexdigest()}


def response(data):
    stream = io.BytesIO(data)
    stream.status = 200
    return stream


class ReleaseDownloads(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.err = self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(dl, "ROOT", self.root))
        self.enterContext(patch.object(dl, "BLOCK", 3))
        self.http = self.enterContext(patch.object(dl, "build_opener")).return_value.open
        self.sleep = self.enterContext(patch.object(dl.time, "sleep"))
        self.dest = self.root / "destination"
        self.src = self.root / "parts"
        self.src.mkdir()
        (self.root / "pg").mkdir()
        self.pieces = (b"first\x00", b"second\xff", b"last")
        self.data = b"".join(self.pieces)
        self.release = {"tag": dl.TAG, "files": {}}
        self.pub = {}
        for kind, name in dl.NAMES.items():
            record = describe(name, self.data)
            record["parts"] = []
            for index, chunk in enumerate(self.pieces, 1):
                filename = f"{name}.{index:03d}"
                record["parts"].append(describe(filename, chunk))
                (self.src / filename).write_bytes(chunk)
            self.release["files"][kind] = record
            self.pub[kind + "Bytes"] = record["bytes"]
            self.pub[kind + "Sha256"] = record["sha256"]
        self.backup = self.release["files"]["backup"]
        self.target = self.dest / self.backup["name"]
        self.save()

    def save(self):
        (self.root / "pg/release-assets.json").write_text(json.dumps(self.release))
        (self.root / "pg/publication.json").write_text(json.dumps(self.pub))
        (self.root / "pg/historical-release.json").write_text(json.dumps(dict(self.release, tag=dl.HISTORICAL_TAG)))
        (self.root / "pg/historical-tables.json").write_text(json.dumps(self.pub))

    def test_historical_uses_its_own_github_tag(self):
        self.http.side_effect = [response(chunk) for chunk in self.pieces]
        self.assertEqual(dl.download("historical", self.dest).read_bytes(), self.data)
        urls = [item.args[0].full_url for item in self.http.call_args_list]
        self.assertEqual(urls, [
            "https://github.com/jjsr420/EDGEdb/releases/download/historical-v1/EDGEdb-historical.pgarchive."
            + f"{i:03d}" for i in range(1, 4)])

    def test_offline_cli_and_verified_existing_files(self):
        for kind, name in dl.NAMES.items():
            output = io.StringIO()
            with redirect_stdout(output):
                dl.main(["--" + kind, "--destination", str(self.dest), "--from-parts", str(self.src)])
            target = self.dest / name
            self.assertEqual(output.getvalue().strip(), str(target))
            self.assertEqual(target.read_bytes(), self.data)
            self.assertEqual(dl.download(kind, self.dest), target)
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(dl.NAMES.values()))
        self.assertIn("Verified 3/3", self.err.getvalue())
        self.http.assert_not_called()

    def test_interruption_keeps_one_resumable_file_and_uses_fixed_url(self):
        self.http.side_effect = [response(self.pieces[0]), KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            dl.download("backup", self.dest)
        partial, = self.dest.iterdir()
        self.assertEqual(partial.read_bytes(), self.pieces[0])
        # An interrupted write may have left a short or corrupt trailing part.
        partial.write_bytes(self.pieces[0] + b"?" * len(self.pieces[1]))
        self.http.reset_mock()
        self.http.side_effect = [response(chunk) for chunk in self.pieces[1:]]
        self.assertEqual(dl.download("backup", self.dest).read_bytes(), self.data)
        self.assertEqual(list(self.dest.iterdir()), [self.target])
        urls = [item.args[0].full_url for item in self.http.call_args_list]
        self.assertEqual(urls, [dl.BASE + part["name"] for part in self.backup["parts"][1:]])

    def test_retry_rollback(self):
        self.http.side_effect = [
            HTTPError("https://example.org", 503, "Unavailable", {}, None),
            response(self.pieces[0][:-1]), response(self.pieces[0] + b"!"),
            *(response(chunk) for chunk in self.pieces),
        ]
        self.assertEqual(dl.download("backup", self.dest).read_bytes(), self.data)
        self.assertEqual(self.sleep.call_args_list, [call(1), call(2), call(4)])

    def test_exhausted_retries_retain_only_verified_prefix(self):
        self.http.side_effect = [response(self.pieces[0])] + [TimeoutError()] * dl.ATTEMPTS
        with self.assertRaisesRegex(ValueError, "Rerun"):
            dl.download("backup", self.dest)
        partial, = self.dest.iterdir()
        self.assertEqual(partial.read_bytes(), self.pieces[0])
        self.assertEqual(dl.download("backup", self.dest, self.src).read_bytes(), self.data)

    def test_offline_rejects_missing_and_corrupt_parts_without_network(self):
        part = self.src / self.backup["parts"][1]["name"]
        part.unlink()
        with self.assertRaises(FileNotFoundError):
            dl.download("backup", self.dest, self.src)
        part.write_bytes(b"!" * len(self.pieces[1]))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            dl.download("backup", self.dest, self.src)
        self.http.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_rejects_different_existing_file(self):
        self.dest.mkdir()
        original = b"!" * len(self.data)
        self.target.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "already exists"):
            dl.download("backup", self.dest)
        self.assertEqual(self.target.read_bytes(), original)
        self.http.assert_not_called()

    def test_valid_individual_digests_do_not_replace_whole_file_check(self):
        self.backup["sha256"] = self.pub["backupSha256"] = "a" * 64
        self.save()
        with self.assertRaisesRegex(ValueError, "Assembled file"):
            dl.download("backup", self.dest, self.src)
        self.assertFalse(self.target.exists())

    def test_rejects_bad_metadata_before_io(self):
        for item, key, value in (
            (self.release, "tag", "different"),
            (self.backup, "name", "../unsafe"),
            (self.backup["parts"][0], "name", "../unsafe"),
            (self.backup["parts"][0], "bytes", 1),
            (self.backup["parts"][0], "sha256", "invalid"),
            (self.pub, "backupBytes", 1),
            (self.pub, "backupSha256", "b" * 64),
        ):
            with self.subTest(key=key), patch.dict(item, {key: value}):
                self.save()
                with self.assertRaises(ValueError):
                    dl.download("backup", self.dest)
        self.http.assert_not_called()
        self.assertFalse(self.dest.exists())

    def test_rejects_insecure_redirect(self):
        with self.assertRaisesRegex(ValueError, "redirect"):
            dl.SecureRedirect().redirect_request(None, None, 302, "", {}, "http://example.org/")


if __name__ == "__main__":
    unittest.main()
