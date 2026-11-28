"""Build a small, self-contained completion example for browser regressions."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bsm_atlas.build import main_data
from bsm_atlas.catalogue import normalize
from bsm_atlas.web_bundle import make_bundle


def fixture():
    entry = json.loads((ROOT / 'atlas/examples/free-higgs-charge-entry.json').read_text())
    entry['specification'] = normalize(entry['specification'])
    paper = {'id': entry['references'][0]['paper_id'], 'arxiv': '2007.08733v5',
             'title': 'Completion test fixture', 'authors': 'Fixture Author'}
    data = main_data({'schema_version': 'bsm-atlas-1', 'entries': [entry], 'papers': [paper]})
    annotations = {kind: {'categories': [], kind: [], 'assessed': [], 'links': {}}
                   for kind in ('problems', 'mechanisms')}
    files = make_bundle(data, annotations, source_sha256='0' * 64)
    return {'data': data, 'files': {name: raw.decode() for name, raw in files.items()}}


if __name__ == '__main__':
    print(json.dumps(fixture()))
