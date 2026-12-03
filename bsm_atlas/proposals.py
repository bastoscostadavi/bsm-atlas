"""Dated human/AI proposals, including models without a literature reference.

Run ``python3 -m bsm_atlas.proposals --help``. Proposals stay outside the
accepted catalogue until explicit acceptance with supporting paper references.
"""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path

from .catalogue import (ROOT, SOURCE, identity, ingest, load, normalize, validate,
                        source_lock, write_json)
from .catalogue_identity import object_keys
from .contributions import contribution, merge_contributions, validate_contributions

STORE = ROOT / 'atlas/proposals.json'
VERSION = 'bsm-atlas-proposals-1'


def read_store(path=STORE):
    path = Path(path)
    data = json.loads(path.read_text()) if path.exists() else {'schema_version': VERSION, 'proposals': []}
    object_keys(data, {'schema_version', 'proposals'})
    if data['schema_version'] != VERSION or not isinstance(data['proposals'], list):
        raise ValueError('Unsupported proposal store')
    seen = set()
    for item in data['proposals']:
        object_keys(item, {'id', 'fingerprint', 'status', 'candidate', 'contributions'}, {'entry_id', 'reason'})
        if not isinstance(item['id'], str) or not item['id'].strip() or item['id'] in seen:
            raise ValueError('Proposal IDs must be unique nonempty strings')
        seen.add(item['id'])
        if item['status'] not in {'proposed', 'accepted', 'rejected'}:
            raise ValueError('Unknown proposal status')
        if item['fingerprint'] != identity(item['candidate']['specification'])['fingerprint']:
            raise ValueError('Proposal specification changed')
        validate_contributions(item['contributions'])
    return data


def propose(candidate, actor, *, path=STORE, at=None, proposal_id=None):
    """Persist one proposal; repeating its ID with identical content is a no-op."""
    candidate = deepcopy(candidate)
    object_keys(candidate, {'id', 'name', 'specification'}, {'references', 'aliases', 'spacetime'})
    for key in ('id', 'name'):
        if not isinstance(candidate[key], str) or not candidate[key].strip():
            raise ValueError('A proposal needs a nonempty ' + key)
    candidate['specification'] = normalize(candidate['specification'])
    if 'spacetime' in candidate:
        from .spacetime import declared
        declared(candidate['specification'], candidate['spacetime'])
    fingerprint = identity(candidate['specification'])['fingerprint']
    event = contribution(actor, 'proposed', at, event_id=proposal_id)
    item = {'id': event['id'], 'fingerprint': fingerprint, 'status': 'proposed',
            'candidate': candidate, 'contributions': [event]}
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with source_lock(path, wait=True):
        data = read_store(path)
        previous = next((p for p in data['proposals'] if p['id'] == item['id']), None)
        if previous is not None:
            if previous['candidate'] != candidate or previous['contributions'][0]['actor'] != actor:
                raise ValueError('Conflicting proposal ID')
            return previous
        data['proposals'].append(item)
        write_json(path, data)
    return item


def accept(proposal_id, actor, *, path=STORE, source=SOURCE, references=None, at=None):
    """Accept through ordinary catalogue validation and canonical reconciliation."""
    path, source = Path(path), Path(source)
    with source_lock(path, wait=True):
        proposals = read_store(path)
        item = next((p for p in proposals['proposals'] if p['id'] == proposal_id), None)
        if item is None:
            raise ValueError('Unknown proposal ID')
        if item['status'] == 'accepted':
            return item
        if item['status'] != 'proposed':
            raise ValueError('Only an open proposal can be accepted')
        candidate = deepcopy(item['candidate'])
        if references is not None:
            candidate['references'] = deepcopy(references)
        if not candidate.get('references'):
            raise ValueError('Acceptance requires supporting references to papers in the catalogue')
        event = contribution(actor, 'reviewed', at, event_id=proposal_id + ':accepted')
        with source_lock(source, wait=True):
            catalogue = load(source)
            prior_entry = None
            for entry in catalogue['entries']:
                previous = next((e for e in entry.get('contributions', []) if e['id'] == event['id']), None)
                if previous is None:
                    continue
                if (prior_entry is not None or previous['actor'] != actor or previous['action'] != 'reviewed'
                        or identity(entry['specification'])['fingerprint'] != item['fingerprint']):
                    raise ValueError('Conflicting proposal acceptance event')
                # The catalogue may have committed before a failed queue write.
                # Reuse measured history instead of assigning a new review time.
                event = deepcopy(previous)
                prior_entry = entry
            events = merge_contributions(item['contributions'], [event])
            if prior_entry is not None:
                previous_addition = next((e for e in prior_entry.get('contributions', [])
                                          if e['id'] == proposal_id + ':added'), None)
                if previous_addition is not None:
                    events = merge_contributions(events, [previous_addition])
            candidate['contributions'] = events
            count = len(catalogue['entries'])
            catalogue, target = ingest(catalogue, candidate)
            if len(catalogue['entries']) > count:
                stored = next(e for e in catalogue['entries'] if e['id'] == target)
                addition = contribution(actor, 'added', event['at'], event_id=proposal_id + ':added')
                stored['contributions'] = merge_contributions(stored['contributions'], [addition])
                candidate['contributions'] = merge_contributions(candidate['contributions'], [addition])
                validate(catalogue)
            write_json(source, catalogue)
        item.update(status='accepted', entry_id=target,
                    contributions=candidate['contributions'])
        write_json(path, proposals)
        return item


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--store', type=Path, default=STORE)
    actions = parser.add_subparsers(dest='action', required=True)
    submit = actions.add_parser('propose', help='Save a dated proposal without requiring a paper')
    submit.add_argument('candidate', type=Path)
    submit.add_argument('--actor', type=json.loads, required=True, help='Explicit human or AI contributor JSON')
    submit.add_argument('--id', dest='proposal_id')
    submit.add_argument('--at')
    actions.add_parser('list', help='List proposal IDs, names, statuses and proposers')
    approval = actions.add_parser('accept', help='Accept a paper-supported proposal into the catalogue')
    approval.add_argument('proposal_id')
    approval.add_argument('--actor', type=json.loads, required=True)
    approval.add_argument('--source', type=Path, default=SOURCE)
    approval.add_argument('--references', type=Path, help='JSON list of existing paper references')
    approval.add_argument('--at')
    args = parser.parse_args(argv)
    if args.action == 'propose':
        result = propose(json.loads(args.candidate.read_text()), args.actor, path=args.store,
                         at=args.at, proposal_id=args.proposal_id)
    elif args.action == 'accept':
        references = json.loads(args.references.read_text()) if args.references else None
        result = accept(args.proposal_id, args.actor, path=args.store, source=args.source,
                        references=references, at=args.at)
    else:
        result = [{k: p[k] for k in ('id', 'status', 'contributions')} |
                  {'name': p['candidate']['name']} for p in read_store(args.store)['proposals']]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
