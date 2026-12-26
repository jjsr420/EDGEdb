"""Unit tests for trace-mesh-proxies, trace-cache-refs, trace-parent-materials, and trace-anims-selection."""
import json
from pathlib import Path
import unittest

from edgedb.anims_selection import classify_anim_exposure, foreign_collisions
from edgedb.cache_refs import summarize_cache_row
from edgedb.mesh_proxies import classify_mesh_role
from edgedb.parent_materials import summarize_parent_row

PLAN = Path(__file__).resolve().parents[1] / 'planning'


class AdvanceTracesTest(unittest.TestCase):
    def test_mesh_role_classification(self):
        self.assertEqual(
            classify_mesh_role({'roles': {'appearanceAppearanceDefinition.proxyMesh': 2}, 'proxy': {'fields': 2, 'otherMesh': 1}}, None),
            ('proxy-with-peer', 2, 1),
        )
        self.assertEqual(
            classify_mesh_role({'roles': {'appearanceAppearanceDefinition.proxyMesh': 1}, 'proxy': {'fields': 1, 'otherMesh': 0}}, None),
            ('proxy-no-peer', 1, 0),
        )
        self.assertEqual(
            classify_mesh_role({'roles': {'entEntityTemplate.resolvedDependencies[]': 3}, 'bindings': 3}, None),
            ('resolved-dependency', 3, 0),
        )
        self.assertEqual(
            classify_mesh_role(None, {'group': 'world', 'kind': 'mesh', 'alignment': {'placed': 2, 'hidden': 2}}),
            ('cooked-visibility-off', 2, 2),
        )

    def test_cache_ownership_classification(self):
        owned = summarize_cache_row({'editions': {'base': {'state': 'owner only', 'owners': 1, 'consumerArchiveUses': 0, 'fields': [{'label': 'Vehicle.x.entityTemplatePath'}]}}})
        self.assertEqual(owned['cls'], 'owned-record-field')
        self.assertTrue(owned['hasOwner'])

        consumer = summarize_cache_row({'editions': {'ep1': {'state': 'owner only', 'owners': 1, 'consumerArchiveUses': 2, 'fields': [{'label': 'Character.y.entityTemplatePath'}]}}})
        self.assertEqual(consumer['cls'], 'owned-with-archive-consumer')

        unowned = summarize_cache_row({'editions': {'base': {'state': 'no owner', 'owners': 0, 'consumerArchiveUses': 0, 'fields': [{'label': 'Character.z.entityTemplatePath'}]}}})
        self.assertEqual(unowned['cls'], 'unowned-flat')
        self.assertFalse(unowned['hasOwner'])

    def test_parent_material_classification(self):
        assigned = summarize_parent_row({'assigned': 3}, [{'name': 'a.mesh', 'allLooks': True, 'embedded': None}])
        self.assertEqual(assigned['cls'], 'assigned-mesh-slot')
        self.assertEqual(assigned['everyLookUses'], 1)
        self.assertEqual(assigned['embeddedUses'], 0)

        unselected = summarize_parent_row({'unselected': 2}, [])
        self.assertEqual(unselected['cls'], 'unselected-only')

    def test_anim_exposure_tiers(self):
        self.assertEqual(classify_anim_exposure({'actors': 1, 'lookup': {'presentUses': 1}, 'localOnMiss': {}}, {}, 'explained'), 'covered-control')
        self.assertEqual(classify_anim_exposure({'actors': 0, 'lookup': {}, 'localOnMiss': {}}, {}, 'priority'), 'non-scene-or-other')
        self.assertEqual(classify_anim_exposure({'actors': 2, 'lookup': {'presentUses': 1, 'sceneMiss': 1}, 'localOnMiss': {'differentMissing': 1}}, {}, 'mixed'), 'cross-actor-direct')
        self.assertEqual(classify_anim_exposure({'actors': 1, 'lookup': {'sceneMiss': 1}, 'localOnMiss': {'sameMissing': 1}}, {'twin': {'path': 'x'}, 'versionEvidence': 'revision-only'}, 'priority'), 'direct-miss-confirmed-revision')
        self.assertEqual(classify_anim_exposure({'actors': 1, 'lookup': {'sceneMiss': 1}, 'localOnMiss': {'sameMissing': 1}}, {'twin': {'path': 'x'}, 'versionEvidence': 'path-and-voice-only'}, 'priority'), 'direct-miss-twin-unconfirmed')
        self.assertEqual(classify_anim_exposure({'actors': 1, 'lookup': {'sceneMiss': 1}, 'localOnMiss': {'sameMissing': 1}}, {'twin': None, 'versionEvidence': 'none'}, 'priority'), 'direct-miss-no-twin')

        cols = foreign_collisions({'bindings': [
            {'scene': 's1', 'role': 'player', 'actor': 2, 'name': 'Player', 'voice': 'v', 'lookup': 'sceneMiss', 'local': 'differentMissing', 'localKey': 'depot:1', 'events': 5},
            {'scene': 's1', 'role': 'player', 'actor': 2, 'name': 'Player', 'voice': 'v', 'lookup': 'sceneMiss', 'local': 'differentMissing', 'localKey': 'depot:1', 'events': 5},
        ]})
        self.assertEqual(len(cols), 1)

    @unittest.skipUnless((PLAN / 'trace-mesh-proxies.json').is_file(), 'Requires the mesh proxy study')
    def test_generated_mesh_proxy_invariants(self):
        mp = json.loads((PLAN / 'trace-mesh-proxies.json').read_bytes())
        self.assertEqual(mp['counts']['total'], len(mp['byID']))
        self.assertEqual(mp['counts']['proxyTotal'], 418)

    @unittest.skipUnless((PLAN / 'trace-cache-refs.json').is_file(), 'Requires the cache reference study')
    def test_generated_cache_ref_invariants(self):
        cr = json.loads((PLAN / 'trace-cache-refs.json').read_bytes())
        self.assertEqual(cr['counts']['owned'] + cr['counts']['unownedFlat'], cr['counts']['total'])
        self.assertEqual(cr['counts']['unownedFlat'], 48)

    @unittest.skipUnless((PLAN / 'trace-parent-materials.json').is_file(), 'Requires the parent material study')
    def test_generated_parent_material_invariants(self):
        pm = json.loads((PLAN / 'trace-parent-materials.json').read_bytes())
        self.assertEqual(pm['counts']['assignedMeshSlot'] + pm['counts']['unselectedOnly'], pm['counts']['total'])
        self.assertEqual(pm['counts']['assignedMeshSlot'], 100)

    @unittest.skipUnless((PLAN / 'trace-anims-selection.json').is_file(), 'Requires the animation selection study')
    def test_generated_animation_invariants(self):
        ans = json.loads((PLAN / 'trace-anims-selection.json').read_bytes())
        self.assertEqual(ans['counts']['total'], 17520)
        self.assertEqual(ans['counts']['open'], 13379)
        self.assertEqual(sum(ans['counts']['openTiers'].values()), 13379)
        self.assertEqual(ans['counts']['crossActorDirect'], 277)


if __name__ == '__main__':
    unittest.main()
