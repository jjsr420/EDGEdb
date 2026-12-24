"""Report coverage rebuilds against minimal synthetic, snapshot-linked receipts."""
import unittest

from tools import report


def sample():
    builds = []
    resource = dict(schema=2, types=dict(available=True, types=3, enums=1, source='Test <SDK>'), catalogs={})
    media = {}
    packages = dict(catalogs={})
    for catalog in report.BUILDS:
        stamp = 'snapshot-' + catalog
        builds.append(dict(snapshot=stamp, totalFileEntries=12, headersDecoded=9,
                           other=3, headerImports=150, embedded=1))
        row = dict(root='CMesh', decoded=8, chunks=16, fields=1234, buffers=1, bindings=156,
                   handles=6, arrays=5, opaque=2, unknownBytes=16, partial=1,
                   imports=75, bound=70, embedded=1, overflow=0)
        other = dict(row, root='<oldName>' if catalog == 'stock25' else 'newName', decoded=1, embedded=0)
        total = {k:row[k]+other[k] for k in row if k != 'root'}
        resource['catalogs'][catalog] = dict(total, checked=12, other=3, snapshot=stamp, roots=2,
                                             unbound=10, classes=[row, other])
        media[catalog] = dict(catalog=catalog, snapshot=stamp, formats={'RIFF audio':3},
                              checked=3, mapped=0, partial=3, failed=0, unsupported=0, opusEntries=0,
                              fields=12, storedBytes=160, mappedBytes=40, unknownBytes=120)
        stats = dict(slots=7, decoded=7, failed=0, objects=10, fields=26, opaqueFields=1,
                     imports=12, unboundImports=0, authoredArrays=0)
        stats['id-agrees'] = 2
        packages['catalogs'][catalog] = dict(snapshot=stamp, providers=4, status={'decoded':4}, coverage=stats)
    return builds, resource, media, packages, [(86, 87), (86, 87)]


class StructureReportTests(unittest.TestCase):
    def test_two_build_class_union_is_searchable_and_escaped(self):
        html = report.structure_summary(*sample())
        self.assertIn('Browse all 3 root classes', html)
        self.assertEqual(html.count('data-entries='), 3)
        self.assertEqual(html.count('data-changed="1"'), 2)
        self.assertIn('data-entries="0"', html)
        self.assertIn('<td>—</td>', html)
        self.assertIn('2,468', html)
        self.assertIn('id="root-search"', html)
        self.assertIn('Test &lt;SDK&gt;', html)
        self.assertIn('&lt;oldName&gt;', html)
        self.assertNotIn('<oldName>', html)
        self.assertIn('python -m edgedb structure stock251 16981794023684367237 --text', html)
        self.assertIn('opaque', html)

    def test_each_receipt_is_snapshot_pinned(self):
        for index in (1, 2, 3):
            args = sample()
            receipt = args[index] if index == 2 else args[index]['catalogs']
            receipt['stock25']['snapshot'] = 'stale'
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, 'snapshots'):
                report.structure_summary(*args)

    def test_class_totals_and_import_binding_overflow_rejected(self):
        for field in ('fields', 'decoded', 'imports', 'unknownBytes', 'partial', 'bound'):
            args = sample()
            args[1]['catalogs']['stock251']['classes'][0][field] += 30
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'CR2W'):
                report.structure_summary(*args)

    def test_other_receipts_reconcile_with_coverage(self):
        args = sample()
        args[2]['stock251']['unknownBytes'] += 1
        with self.assertRaisesRegex(ValueError, 'media'):
            report.structure_summary(*args)
        args = sample()
        args[3]['catalogs']['stock25']['coverage']['slots'] += 1
        with self.assertRaisesRegex(ValueError, 'packages'):
            report.structure_summary(*args)

    def test_vendor_counts_must_come_from_both_builds(self):
        args = sample()
        args[-1][1] = (86, 86)
        with self.assertRaisesRegex(ValueError, 'vendor'):
            report.structure_summary(*args)

    def test_vendor_lookup_uses_target_file_and_exact_name(self):
        choices = [dict(target=report.APPEARANCE, value='vendor_ma_05'),
                   dict(target=report.MECHANIC, value='default')]
        vendor = [dict(name=f'vendor_ma_{i:02}') for i in range(1, 6)]
        mechanic = [dict(name='default'), dict(name='vendor_ma_05')]
        self.assertEqual(report._variant_counts(choices, vendor, mechanic), (2, 5))
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            report._variant_counts(choices, vendor + [vendor[-1]], mechanic)
        with self.assertRaisesRegex(ValueError, 'Missing'):
            report._variant_counts(choices, vendor, [dict(name='Default')])

    def test_stock_vendor_template_reference_totals(self):
        builds = sample()[0]
        counts = dict(outerRefs=2, compiledRefs=2, bindings=4, externalPaths=3,
                      unresolvedIds=1, unresolvedUses=1)
        rows = {key:dict(snapshot=b['snapshot'], counts=counts.copy())
                for key,b in zip(report.BUILDS, builds, strict=True)}
        pilot = dict(version='stock-vendor-1', status='verified', catalogs=rows)
        self.assertIn('4 stored reference locations', report._pilot_summary(builds, pilot))
        for field, value in [('bindings',5),('outerRefs',3),('unresolvedIds',4),('unresolvedUses',0)]:
            with self.subTest(field=field):
                rows['stock251']['counts'] = dict(counts, **{field:value})
                with self.assertRaisesRegex(ValueError, 'template coverage'):
                    report._pilot_summary(builds, pilot)

    def test_reject_legacy_input(self):
        with self.assertRaisesRegex(ValueError, 'Unverified game template'):
            report._pilot_summary(sample()[0], dict(version='legacy', status='verified'))
