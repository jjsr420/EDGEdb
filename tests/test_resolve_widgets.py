"""Unit controls for Ink headers, bounded names and explicit controller paths."""
from struct import pack
from unittest import TestCase
from edgedb.packages import read_package,WIDGET
from tools.resolve_widgets import follow


def widget(second=b'x',pad=b'',size=None):
    root=b'inkWidgetLibraryItemInstance\x00'
    names=root+second+b'\x00'+pad
    desc=pack('<II',8+(len(root)<<24),8+len(root)+(((len(second)+1)%256 if size is None else size)<<24))
    table=8+len(names)
    return pack('<BBH5I',4,0,6,1,0,8,table,table+8)+desc+names+pack('<IIH',0,table+8,0)


class InkBoundary(TestCase):
    def test_header_without_component_ids(self):
        row=read_package(widget(),WIDGET)
        self.assertEqual((row['entity'],row['roots']),(-1,1))
        self.assertEqual(row['objects'][0]['status'],'widget')
        self.assertIsNone(row['objects'][0]['rootId'])
        with self.assertRaises(ValueError):
            read_package(widget())

    def test_full_name_boundary(self):
        self.assertEqual(len(read_package(widget(b'a'*284),WIDGET)['objects']),1)
        for data in (widget(b'a'*284,size=28),widget(pad=b'junk'),widget(b'a\x00b')):
            with self.assertRaises(ValueError):
                read_package(data,WIDGET)

    def test_follow_only_strong_root_paths(self):
        def edge(src,dst,kind='handle:inkWidget'):
            return dict(index=src,object=dst,field='logicController' if dst>1 else 'child',type=kind,offset=10+dst)
        row=dict(objects=[dict(type=str(i),offset=i*15) for i in range(5)],
                 handles=[edge(0,1),edge(1,0),edge(1,2),edge(1,3,'whandle:inkWidget'),edge(3,4)])
        result=list(follow(row))
        self.assertEqual([x[4] for x in result],[2])
        self.assertEqual(result[0][-1],'[[0,"child",11,1],[1,"logicController",12,2]]')
