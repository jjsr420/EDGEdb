"""Build a local, offline EDGE atlas from the checked placement grid."""
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.hud import stylesheet
from edgedb.storage import HOME


def render():
    grid=(ROOT/'artifacts/world-grid.json').read_text('utf8')
    state=json.loads((HOME/'structures/current.json').read_text('utf8'))
    for item in json.loads(grid)['builds']:
        if item['generation']!=state['generation'] or item['snapshot']!=state['catalogs'][item['catalog']]['snapshot']:
            raise ValueError('Rebuild the world grid for the current catalog')
    template=(ROOT/'tools/atlas.html').read_text('utf8')
    output=template.replace('/*HUD*/',stylesheet()).replace('/*DATA*/',grid.replace('<','\\u003c'))
    (ROOT/'artifacts/World.html').write_text(output,encoding='utf8')


if __name__=='__main__':
    render()
