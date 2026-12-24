import unittest

from edgedb.vocabulary import EXAMPLES, describe


class VocabularyTests(unittest.TestCase):
    def test_confirmed_titles_do_not_require_a_resolved_path(self):
        records = (
            ("16981794023684367237", "Vendor character template", "Entity template"),
            ("6983223067121973451", "Vendor appearance options", "Appearance options"),
            ("5562996267941259776", "SMG combat animations", "Animation set"),
            ("9562379042030747676", "Mantis blade facial animation", "Animation set"),
            ("15310493020661802135", "Blunt finisher facial animation", "Animation set"),
        )
        for ident, title, kind in records:
            key = "depot:" + ident
            with self.subTest(key=key):
                self.assertEqual(EXAMPLES[key], title)
                result = describe(key, None)
                self.assertEqual((result["title"], result["kind"]), (title, kind))
                self.assertEqual(result["basis"], "known example")

    def test_common_formats_and_machine_contract(self):
        for suffix in (
            "wem mesh json xbm streamingsector gidata ent mlsetup anims mi envprobe scene "
            "acousticdata streamingsector_inplace mlmask particle community effect workspot "
            "questphase app inkwidget opuspak rig inkatlas smartobjects gamedef scenerid "
            "quest inkanim bk2 cookedprefab animgraph facialsetup mt mltemplate cfoliage "
            "w2mesh w2mi behavior env envparam inkstyle bnk curveset csv morphtarget hp phys"
        ).split():
            with self.subTest(suffix=suffix):
                item = describe("depot:1", "test.dir/subfolder/test_entry." + suffix.upper())
                self.assertEqual(set(item), {"title", "kind", "role", "basis"})
                self.assertTrue(all(isinstance(v, str) and v.strip() for v in item.values()))
                self.assertEqual(item["title"], "Test entry")
                self.assertEqual(item["basis"], "file extension")
                self.assertTrue(item["role"].endswith("."))

    def test_readable_names_preserve_coordinates_and_distinguishing_numbers(self):
        for filename, label in (
            (r"base\weapons\smg__idlePose_03.anims", "SMG idle Pose 03"),
            ("interior_-77_-80_-1_0.streamingsector", "Interior -77 -80 -1 0"),
            ("-28_21_3.gidata", "Indirect lighting -28 21 3"),
            ("street_vendor_04_ab12cd34ab12cd34.wem", "Street vendor 04"),
            ("ab12cd34ab12cd34.wem", "Audio clip ab12cd34ab12cd34"),
            ("café_ui-portrait.xbm", "Café UI portrait"),
        ):
            with self.subTest(filename=filename):
                self.assertEqual(describe("depot:1", filename)["title"], label)

    def test_namespace_and_unresolved_data(self):
        number = "18446744073709551615"
        synthetic = describe("event:" + number, "SMG combat · clip 14")
        self.assertEqual(synthetic["title"], "SMG combat · clip 14")
        self.assertEqual(synthetic["basis"], "synthetic example")
        unknown = describe("depot:" + number, None)
        self.assertEqual(unknown["title"], "depot:" + number)
        self.assertEqual(unknown["basis"], "unknown")
        for name in ("asset.odd", "anims", "foo.mesh.unknown", "", None):
            self.assertEqual(describe("depot:1", name)["basis"], "unknown")
