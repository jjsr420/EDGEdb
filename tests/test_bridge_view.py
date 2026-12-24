"""Check REDbridge input isolation with small synthetic archive indexes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgedb import bridge,stock
from edgedb.rdar import read_archive
from tests.test_rdar import make_archive


class BridgeView(unittest.TestCase):
    def setUp(self):
        home=Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent))).resolve()
        self.root=home/'source'
        self.stage=home/'staging'
        self.stage.mkdir()
        self.name='content/item.archive'
        self.gamefile=self.root/'archive/pc'/self.name
        self.gamefile.parent.mkdir(parents=True)
        self.gamefile.write_bytes(make_archive())
        (self.gamefile.parent/'extra.archive').write_bytes(b'Unlisted')
        state=stock.stamp(self.gamefile)
        a=read_archive(self.gamefile)
        self.inputs={'archives':{self.name:state}}
        self.inventory={self.name:dict(stamp=json.dumps(state),header=a.header_sha256,idx=a.index_sha256,total=len(a.rows))}
        self.manifest=self.enterContext(patch.object(bridge,'manifest',return_value=self.inputs))

    def test_only_index_and_header_are_exposed(self):
        view=bridge._stage_game(self.root,self.stage,self.inventory)
        f=view/'archive/pc'/self.name
        self.assertEqual([x for x in view.rglob('*') if x.is_file()],[f])
        self.assertEqual(read_archive(f).index_sha256,read_archive(self.gamefile).index_sha256)
        self.assertEqual(f.read_bytes()[40:64],bytes(24))
        self.assertEqual(self.gamefile.read_bytes(),make_archive())

    def test_reject_unknown_or_changed_index(self):
        with self.assertRaisesRegex(ValueError,'inventory'):
            bridge._stage_game(self.root,self.stage,{})
        self.inventory[self.name]['idx']='bad'
        with self.assertRaisesRegex(ValueError,'published inventory'):
            bridge._stage_game(self.root,self.stage,self.inventory)

    def test_reject_change_before_reader_starts(self):
        self.manifest.side_effect=[self.inputs,{}]
        with self.assertRaisesRegex(ValueError,'changed'):
            bridge._stage_game(self.root,self.stage,self.inventory)
