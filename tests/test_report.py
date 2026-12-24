"""Portable checks for the two-build reading edition. No game data required."""
import sqlite3
import unittest
from unittest.mock import patch

from tools import report


def fixture(catalog, count):
    main = dict(format=".mesh", checked=10, decoded=9, other=0, failed=1, imports=count)
    other = dict(format="<unknown>", checked=3, decoded=0, other=3, failed=0, imports=0)
    deep = dict(checked=13, decoded=9, other=3, failed=1, imports=count, missing=4,
                withImports=7, zero=2, embedded=1, formats=[main, other])
    info = dict(snapshot=catalog, id=catalog, kind="stock", rows=13, named=9,
                distinct=10, sources=2, build=report.BUILD_NUMBERS[catalog],
                rdarEdges=8, imports=count, missingImports=4, deep=deep)
    saved = dict(snapshot=catalog, build=info["build"], distinctPathIds=10, named=9, unnamed=1,
                 headerImports=count, missingImports=4, rdarEdges=8, totalFileEntries=13,
                 archiveCount=2, baseCount=1, ep1Count=1, sourcesWithSpans=4, distinctTargets=7,
                 absentTargetIds=1, unresolvedTargetHits=0)
    return info, saved


class PortableReader:
    def __init__(self, info):
        self.info = info
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE edges(src TEXT,dst TEXT,verb TEXT)")
        self.db.execute("CREATE TABLE sources(name TEXT)")
        self.db.executemany("INSERT INTO sources VALUES (?)", [("x0",), ("x1",)])
        self.db.execute("CREATE TABLE names(k TEXT, name TEXT, origin TEXT)")
        self.db.executemany("INSERT INTO edges VALUES (?,?,?)", [
            (report.VENDOR, report.APPEARANCE, "archive-dependency"),
            (report.VENDOR, report.APPEARANCE, "imports"),
            *((report.APPEARANCE, key, "imports") for key in report.CASES),
        ])

    def _edge(self, row):
        return dict(sourceName=row["src"], targetName=row["dst"], location="sample <location>",
                    evidence="CR2W header" if row["verb"] == "imports" else "RDAR index")

    def providers(self, key):
        return ("absent-in-scope", [], False) if key in report.CASES else ("selected", [key], False)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.data = {catalog: fixture(catalog, 1001 + i) for i, catalog in enumerate(report.BUILDS)}
        self.saved = dict(builds=[b for _, b in self.data.values()],
                          comparison=dict(common=9, leftOnly=1, rightOnly=1, changedIndexes=2,
                                          changedPathIdSets=2, changedProviders=0, changedDigests=3))
        self.enterContext(patch.object(report, "current", lambda home, key: key))
        self.enterContext(patch.object(report, "approved", lambda build: {
            "files": {"archive/pc/x0": {}, "archive/pc/x1": {}}}))
        self.enterContext(patch.object(report, "Reader", lambda key: PortableReader(self.data[key][0])))

    def test_counts_traces_and_escaped_labels(self):
        page = report.make_report(self.saved)
        for text in ("1,001", "1,002", "3D model", "sample &lt;location&gt;", "No extension"):
            self.assertIn(text, page)
        self.assertNotIn("three resource headers", page)
        self.assertNotIn("<unknown>", page)
        self.assertEqual(page.count('<article class="trace">'), 2)
        for key in report.CASES:
            self.assertIn(key[6:], page)
        self.assertEqual(page.count('data-version="2.51"'), 2)

    def test_reject_stale_snapshot(self):
        self.saved["builds"][0]["snapshot"] = "stale"
        with self.assertRaisesRegex(ValueError, "Recalibrate"):
            report.make_report(self.saved)

    def test_reject_inconsistent_format_totals(self):
        self.data["stock251"][0]["deep"]["formats"][0]["failed"] = 0
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            report.make_report(self.saved)

    def test_reject_profile_key_and_names_count_drift(self):
        self.saved["builds"][0]["profileKeys"] = {
            "x0": "archive/pc/x0", "x1": "archive/pc/wrong"}
        with self.assertRaisesRegex(ValueError, "profile keys"):
            report.make_report(self.saved)
        self.saved["builds"][0]["profileKeys"] = {
            "x0": "archive/pc/x0", "x1": "archive/pc/x1"}
        self.saved["builds"][0]["names"] = {
            "rows": 5, "distinctKeys": 0, "providerIdsNamed": 9, "providerIds": 10}
        with self.assertRaisesRegex(ValueError, "Name table counts"):
            report.make_report(self.saved)

    def test_unrelated_archival_link_cannot_substitute_for_header_import(self):
        with PortableReader({}) as db:
            db.db.execute("DELETE FROM edges WHERE verb='imports'")
            with self.assertRaisesRegex(ValueError, "Unconfirmed"):
                report.direct(db, report.VENDOR, report.APPEARANCE)
