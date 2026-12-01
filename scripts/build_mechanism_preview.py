#!/usr/bin/env python3
"""Export navigation topics from linked papers' titles and abstracts."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bsm_atlas.topics import preview


def payload():
    return preview('mechanisms')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = payload()
    content = 'window.ATLAS_MECHANISMS = ' + json.dumps(result, ensure_ascii=False, separators=(',', ':')) + ';\n'
    target = ROOT / 'website/mechanism-data.js'
    if args.check:
        if target.read_text() != content:
            raise ValueError('Stale website mechanism preview; run scripts/build_mechanism_preview.py')
    else:
        target.write_text(content)
    print(f"Mechanism topics: {len(result['mechanisms'])} topics, {sum(len(x) for x in result['links'].values())} entry–topic links; {len(result['assessed'])} entries with complete title/abstract coverage.")


if __name__ == '__main__':
    main()
