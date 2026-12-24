import unittest

from tools.sector_looks import role_name


def name(path,value,at):
    return (path,'CName',at,2,'scalar',value,-1)


class SelectionTests(unittest.TestCase):
    def test_separate_roles(self):
        fields=[name('meshAppearance','green',12),name('staticMeshAppearance','red',40),
                name('meshFracturedAppearance','blue',98)]
        self.assertEqual(role_name('mesh',fields),('green',12))
        self.assertEqual(role_name('staticMesh',fields),('red',40))
        self.assertEqual(role_name('meshFractured',fields),('blue',98))

    def test_no_secondary_inheritance(self):
        fields=[name('meshAppearance','green',12),name('appearanceName','other',42)]
        self.assertEqual(role_name('mesh',fields),('green',12))
        self.assertEqual(role_name('staticMesh',fields),(None,None))
        self.assertEqual(role_name('meshFractured',fields),(None,None))
        self.assertEqual(role_name('meshRef',fields[1:]),('other',42))
        self.assertEqual(role_name('mesh',[]),(None,None))
