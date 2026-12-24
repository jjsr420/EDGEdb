from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from tools import check_sources as audit
from tools.source_files import stamp


class SourceControls(TestCase):
    def test_new_missing_or_renamed_inputs(self):
        with self.assertRaisesRegex(ValueError,'inventory'):
            audit.compare({('game','expected'):''},[('game','unexpected',[])],{},False)

    def test_peer_hash_is_separate(self):
        row={'path':'file','sha256':'one','comparisons':{'copy':{'sha256':'two'}}}
        evidence={'catalogs':{'game':{'files':[row]}}}
        self.assertEqual(audit.pins(evidence),{('game','file'):'one',('copy','file'):'two'})
        evidence['catalogs']['game']['files'].append(row)
        with self.assertRaisesRegex(ValueError,'Repeated'):
            audit.pins(evidence)

    def test_same_size_change_detected_and_unchanged_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            roots={'test':Path(folder)}
            src=Path(folder)/'cache'
            src.write_bytes(b'a')
            with patch.dict('tools.source_files.SOURCES',roots):
                expected={('test','cache'):audit.sha256(b'a').hexdigest()}
                audit.compare(expected,[('test','cache',stamp(src))],roots,True)
                src.write_bytes(b'b')
                with self.assertRaisesRegex(ValueError,'contents changed'):
                    audit.compare(expected,[('test','cache',stamp(src))],roots,True)
                self.assertEqual(src.read_bytes(),b'b')
                self.assertEqual(expected['test','cache'],audit.sha256(b'a').hexdigest())
