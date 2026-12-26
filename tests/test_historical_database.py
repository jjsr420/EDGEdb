"""Offline historical archive checks. Tests do not require a game or server."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import restore_historical as recovery


class HistoricalDatabase(unittest.TestCase):
    def setUp(self):
        self.reference = recovery.inventory()
        self.counts = self.reference['tables']
        self.rows = [['count', name, count] for name, count in self.counts.items()]
        self.rows.append(['indexes', 503])
        self.rows.extend(['redaction', name, self.counts[name], 0]
                         for name in (*recovery.STAMPS, *recovery.verify.DOCUMENT_TABLES))

    def check(self, rows):
        raw = b'\n'.join(json.dumps(row).encode() for row in rows)
        return recovery.compare(raw, self.reference)

    def test_reference_and_privacy_coverage(self):
        report = self.check(self.rows)
        self.assertTrue(report['ok'])
        self.assertEqual(report['rows'], 219895532)
        self.assertEqual(sum(self.counts[k] for k in recovery.STAMPS), 810)
        self.assertEqual(len(report['identityChecks']), 11)
        self.assertIn('READ ONLY', recovery.historical_sql())

    def test_rejects_missing_extra_or_modified_records(self):
        for rows in (self.rows[:-1], self.rows[1:], self.rows + [['count', 'public.extra', 0]],
                     [r if r[0] != 'indexes' else ['indexes', 502] for r in self.rows],
                     self.rows[:-1] + [[*self.rows[-1][:-1], 1]]):
            self.assertFalse(self.check(rows)['ok'])
        with self.assertRaises(ValueError):
            self.check(self.rows + [self.rows[0]])

    def test_wrong_archive_rejected_offline(self):
        with TemporaryDirectory() as folder, patch.object(recovery.full_database, 'restore_archive') as restore:
            path = Path(folder) / 'wrong.pgarchive'
            path.write_bytes(b'wrong release')
            with self.assertRaisesRegex(ValueError, 'Wrong historical archive'):
                recovery.verify_backup(path, self.reference)
            restore.assert_not_called()
