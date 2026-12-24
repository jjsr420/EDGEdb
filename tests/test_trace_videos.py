from hashlib import sha1,sha256
from io import BytesIO
import json
from struct import pack
import unittest

from tools.trace_videos import REPORT,checksums,frame_directory,padding


def sample(end=72,peak=8,first=61,middle=64):
    return pack('<4s11I3I',b'KB2j',64,2,peak,2,1280,720,30,1,16,0,0,first,middle,end)+b'a'*12


class TraceVideo(unittest.TestCase):
    def test_frame_extent_and_region(self):
        clip=sample()
        stream=BytesIO(clip+b'\xd9'*16+b'\0'*(4096-88))
        header,info,frames=frame_directory(stream,len(clip))
        self.assertEqual([(0,60,4,1,48),(1,64,8,0,52)],frames)
        self.assertEqual(info['finalBoundary'],72)
        got,sha,pad,tags=checksums(stream,0,72,4096,header,True)
        self.assertEqual(got,sha1(clip).hexdigest())
        self.assertEqual(sha,sha256(clip).hexdigest())
        self.assertEqual(tags['framesOnly'],sha1(clip[60:]).hexdigest())
        self.assertEqual(tags['throughD9'],sha1(clip+b'\xd9'*16).hexdigest())
        self.assertEqual(tags['throughPage'],sha1(stream.getvalue()).hexdigest())
        self.assertEqual(pad['leadingD9'],16)

    def test_truncated_or_inconsistent_frame_tables(self):
        for clip in (sample(end=74),sample(middle=60),sample(first=59),sample(peak=7),sample()[:54]):
            with self.assertRaises(ValueError):frame_directory(BytesIO(clip),72)
        with self.assertRaises(ValueError):frame_directory(BytesIO(sample()),71)

    def test_alignment_and_truncation(self):
        self.assertEqual(padding(b'')['bytes'],0)
        with self.assertRaises(ValueError):padding(b'\x00\xd9')
        with self.assertRaises(ValueError):padding(b'\xde')
        for buf,end in ((sample()[:-1],4096),(sample(),4095),(sample(),4096)):
            stream=BytesIO(buf)
            header,_,_=frame_directory(stream,72)
            with self.assertRaises(ValueError):checksums(stream,0,72,end,header,False)

    @unittest.skipUnless(REPORT.exists(),'Requires generated video evidence')
    def test_saved_reconciliation(self):
        data=json.loads(REPORT.read_bytes())['catalogs']
        for cat,row in data.items():
            peer=data['stock25' if cat=='stock251' else 'stock251']
            n=row['counts']
            self.assertEqual(n['validFrames'],sum(x['frames'] for x in row['videos']))
            self.assertEqual(n['exceptions'],sum(x['actual']!=x['recorded'] for x in row['videos']))
            self.assertEqual({x['key'] for x in row['above512MiB']},{x['key'] for x in row['exceptions']})
            self.assertEqual({x['key']:x['sha256'] for x in row['videos']},{x['key']:x['sha256'] for x in peer['videos']})
            for x in row['exceptions']:
                self.assertEqual(x['header']['finalBoundary'],x['size'])
                self.assertEqual(x['recorded'],x['peer']['recorded'])
                self.assertNotEqual(x['actual'],x['recorded'])
            self.assertEqual(row['control']['actual'],row['control']['recorded'])
