"""Synthetic stock builds and comparison receipts. No game installation is required."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from edgedb import stock
from tools import check_sources, source_files


class GameInputs(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.root=self.base/'selected'
        self.build='synthetic'
        self.archive='archive/pc/content/sample.archive'
        self.cache='r6/cache/tweakdb.bin'
        self.dictionary=['approved.bin',sha256(b'known').hexdigest()]
        exe=self.root/'bin/x64/Cyberpunk2077.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'stub')
        self.files={}
        for name in (self.archive,'archive/pc/ep1/expansion.archive',self.cache,
                     'r6/cache/tweakdb_ep1.bin','r6/cache/final.redscripts'):
            blob=name.encode()
            target=self.root/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(blob)
            self.files[name]=[len(blob),sha256(blob).hexdigest()]
        profile=dict(buildId='11',files=self.files,dictionaries=[self.dictionary])
        self.ver=self.enterContext(patch.object(stock,'version',return_value=self.build))
        self.policy=self.enterContext(patch.object(stock,'approved',return_value=profile))

    def test_only_approved_archives_and_caches_are_examined(self):
        for name in ('archive/pc/mod/other.archive','archive/pc/content/unlisted.archive',
                     'archive/pc/ep1/unlisted.archive','r6/cache/additional.bin'):
            path=self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'outside profile')
        with patch.object(stock,'content_digest',wraps=stock.content_digest)as digest:
            data=stock.manifest(self.root)
            stock.verify_game(self.root,data,[self.dictionary])
        self.assertEqual(set(data['archives']),{'content/sample.archive','ep1/expansion.archive'})
        self.assertEqual(set(data['unparsedCaches']),set(source_files.CACHES))
        self.assertEqual({c.args[0]for c in digest.call_args_list},{self.root/k for k in self.files})

    def test_new_stamps_do_not_approve_same_size_content_changes(self):
        stock.verify_game(self.root,stock.manifest(self.root))
        for name in (self.archive,self.cache):
            path=self.root/name
            original=path.read_bytes()
            path.write_bytes(b'?'*len(original))
            current=stock.manifest(self.root)
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,'baseline'):
                stock.verify_game(self.root,current)
            path.write_bytes(original)

    def test_unknown_executable_version_is_not_an_inventory(self):
        self.ver.return_value='unregistered-build'
        self.policy.side_effect=ValueError('Unregistered game build')
        with self.assertRaisesRegex(ValueError,'Unregistered'):
            stock.manifest(self.root)
        self.policy.assert_called_once_with('unregistered-build')

    def test_untrusted_dictionary_name_or_bytes_are_rejected(self):
        data=stock.manifest(self.root)
        for candidate in (['other.bin',self.dictionary[1]],['approved.bin','0'*64]):
            with self.subTest(candidate=candidate), self.assertRaisesRegex(ValueError,'dictionary'):
                stock.verify_game(self.root,data,[candidate])

    def test_redirected_archive_is_rejected_before_read(self):
        real=Path.lstat
        def inspect(path):
            info=real(path)
            if path==self.root/self.archive:
                return SimpleNamespace(st_mode=info.st_mode,st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return info
        with patch.object(Path,'lstat',inspect),self.assertRaisesRegex(ValueError,'[Rr]edirect'):
            stock.manifest(self.root)

    def receipts(self):
        selected={'stock251':self.root}
        peer=self.base/'historical'
        roots=dict(**selected,comparisonA=peer)
        receipt=self.base/'example.json'
        rows=[dict(path=k,size=n,sha256=h,comparisons={'comparisonA':dict(sha256=h)})for k,(n,h)in self.files.items()]
        evidence=dict(catalogs=dict(stock251=dict(build=self.build,files=rows,
                                                comparisonRoots=dict(comparisonA=str(peer)))))
        receipt.write_text(json.dumps(evidence),encoding='utf8')
        self.enterContext(patch.multiple(source_files,ROOTS=selected,SOURCES=roots,REPORT=receipt,DB=self.base/'tiny.sqlite'))
        return evidence

    def test_historical_peer_does_not_become_a_live_source(self):
        self.receipts()
        self.assertEqual(len(list(source_files.entries())),len(self.files))
        with self.assertRaisesRegex(ValueError,'comparisonA'):
            list(source_files.entries(live_peers=True))

    def test_self_consistent_wrong_receipts_fail_against_fixed_profile(self):
        evidence=self.receipts()
        for which in ('selected','peer','both','missing'):
            bad=deepcopy(evidence)
            rows=bad['catalogs']['stock251']['files']
            if which in ('selected','both'):
                rows[0]['sha256']='1'*64
            if which in ('peer','both'):
                rows[0]['comparisons']['comparisonA']['sha256']='1'*64
            if which=='missing':
                rows.pop()
            with self.subTest(which=which),self.assertRaisesRegex(ValueError,'build profile'):
                check_sources.recorded_builds(bad)

    def test_collection_cannot_replace_good_hash_with_wrong_bytes(self):
        self.receipts()
        source_files.collect()
        db=source_files.DB
        query='SELECT * FROM files WHERE tag=? AND name=?'
        params=('stock251',self.archive)
        with closing(sqlite3.connect(db))as conn:
            original=conn.execute(query,params).fetchone()
        (self.root/self.archive).write_bytes(b'X'*self.files[self.archive][0])
        with self.assertRaisesRegex(ValueError,'build profile'):
            source_files.collect(force=True)
        with closing(sqlite3.connect(db))as conn:
            self.assertEqual(original,conn.execute(query,params).fetchone())

    def test_cached_hash_cannot_override_profile(self):
        self.receipts()
        source_files.collect()
        with closing(sqlite3.connect(source_files.DB))as conn,conn:
            conn.execute('UPDATE files SET digest=? WHERE name=?',('0'*64,self.cache))
        with self.assertRaisesRegex(ValueError,'build profile'):
            source_files.collect()


class BuildRegistry(unittest.TestCase):
    def test_unregistered_real_profile(self):
        with self.assertRaisesRegex(ValueError,'Unregistered'):
            stock.approved('no-such-version')

