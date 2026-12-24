"""Atomic receipts and read-only comparison checks."""
import tempfile
import unittest
from pathlib import Path

from edgedb.receipts import json_text, save_receipt, sha256_file, sha256_large


class ReceiptTests(unittest.TestCase):
    def test_write_then_read_only_check(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'evidence.json'
            data = json_text({'value': 1})
            self.assertTrue(save_receipt(path, data))
            self.assertEqual(path.read_text('utf8'), data)
            self.assertFalse(save_receipt(path, data, check=True))
            with self.assertRaisesRegex(ValueError, 'Receipt differs'):
                save_receipt(path, json_text({'value': 2}), check=True)
            self.assertEqual(path.read_text('utf8'), data)

    def test_check_requires_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'missing.json'
            with self.assertRaisesRegex(ValueError, 'Receipt differs'):
                save_receipt(path, '{}', check=True)
            self.assertFalse(path.exists())

    def test_file_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.bin'
            path.write_bytes(b'abc' * 1000)
            self.assertEqual(sha256_file(path), sha256_large(path))


if __name__ == '__main__':
    unittest.main()
