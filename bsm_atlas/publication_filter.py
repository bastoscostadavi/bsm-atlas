"""Apply current inventory reviews to a publication copy of the catalogue."""
from copy import deepcopy

from .catalogue import identity
from .atlas_scope import four_dimensional, dimensions, standard_model_only
from .completion_provenance import refresh_flag
from .entry_review import current_sol_decision, current_no_entry_resolution
from .literature import bind_luna_receipt
from .spacetime import POINCARE, SUPER


def source_exclusion(record, paper):
    """Return the current source judgment that prevents older approvals."""
    if current_no_entry_resolution(record, paper) is not None:
        return 'resolved_without_entry'
    sol = current_sol_decision(record, paper)
    if sol is not None:
        if sol['state'] == 'unresolved':
            return 'sol_unresolved'
        return 'sol_skip' if sol.get('outcome') == 'skip' else None
    if (record and record.get('model') == 'gpt-6.1-terra'
            and record.get('paper', {}).get('arxiv') == paper['arxiv']):
        decision = (record.get('source_adjudication') or {}).get('decision')
        if decision in ('source_underspecified', 'source_conflict', 'extraction_incomplete'):
            return decision
    return None


def publication_support(record, paper, fingerprint, entry=None):
    """Return the current or preserved approval for one exact inventory."""
    from hashlib import sha256
    import json
    if source_exclusion(record, paper):
        return None
    sol = current_sol_decision(record, paper)
    if sol is not None:
        if sol.get('outcome') != 'entries' or entry is None or not sol.get('receipt_sha256'):
            return None
        assignment = entry.get('spacetime') or {}
        spacetime = {key: assignment[key] for key in ('algebra', 'N') if key in assignment}
        algebra, supersymmetries = spacetime.get('algebra'), spacetime.get('N')
        explicit = ((algebra == POINCARE and 'N' not in spacetime)
                    or (algebra == SUPER and type(supersymmetries) is int
                        and supersymmetries in (1, 2, 3, 4)))
        if not explicit:
            return None
        for accepted in sol.get('entries', []):
            if (accepted.get('entry_id') == entry['id']
                    and accepted.get('fingerprint') == fingerprint
                    and accepted.get('spacetime') == spacetime
                    and accepted.get('checked') is True):
                return {'kind': 'sol', 'paper': {'arxiv': paper['arxiv']}, 'model': sol['model'],
                        'fingerprints': [fingerprint], 'entry_id': entry['id'], 'spacetime': spacetime,
                        'receipt_sha256': sol['receipt_sha256']}
        return None
    def terra(row):
        return bool(row and row.get('applied') and row.get('state') in ('agreement','disagreement','recovered')
            and row.get('model')=='gpt-6.1-terra' and row.get('paper',{}).get('arxiv')==paper['arxiv']
            and fingerprint in (row.get('terra') or {}).get('fingerprints',[]))
    if terra(record):
        return {'kind':'terra','paper':{'arxiv':paper['arxiv']},'model':record['model'],
                'state':record['state'],'applied':True,'terra':{'fingerprints':[fingerprint]},
                'source_job':record.get('job'),'source_record_sha256':sha256(json.dumps(record,sort_keys=True,ensure_ascii=False).encode()).hexdigest()}
    for prior in (record or {}).get('prior_publication_support',[]):
        if prior.get('paper',{}).get('arxiv')!=paper['arxiv']:continue
        if prior.get('kind')=='terra' and terra(prior):
            result=deepcopy(prior);result['terra']['fingerprints']=[fingerprint];return result
        if (prior.get('kind')=='independent' and (prior.get('extractor') or {}).get('model')!='gpt-6-luna'
                and fingerprint in prior.get('fingerprints',[])):
            result=deepcopy(prior);result['fingerprints']=[fingerprint];return result
    if record is None and paper.get('extractor',{}).get('model')!='gpt-6-luna':
        return {'kind':'independent','paper':{'arxiv':paper['arxiv']},
                'extractor':deepcopy(paper.get('extractor')),'fingerprints':[fingerprint]}
    return None


def reviewed_luna_snapshot(data, links, registry):
    """Filter a publication copy; leave ingestion records and bibliography intact.

    Completed Terra corrections qualify even while awaiting Sol. Unresolved or
    unattempted Luna paper references do not qualify. Independent older support
    from other extractors/manual records remains eligible. Explicit user
    withdrawals supersede automated approvals for the same exact inventory.
    """
    if registry.get('schema_version') != 'luna-terra-entry-review-1' or not isinstance(registry.get('papers'), dict):
        raise ValueError('A valid Terra review registry is required for publication')
    result, annotations = deepcopy(data), deepcopy(links)
    papers = {paper['id']: paper for paper in result['papers']}
    records = registry['papers']
    excluded = {decision['fingerprint'] for record in records.values()
                for decision in record.get('manual_exclusions', [])}
    retained, removed_refs, removed_entries, affected = [], [], [], set()
    before_by_paper = {}
    approved_entries, sol_entries = set(), set()
    scope_excluded = []
    sm_only_excluded = []
    for original, entry in zip(data['entries'], result['entries']):
        fingerprint = identity(entry['specification'])['fingerprint']
        if not four_dimensional(entry['specification']):
            excluded.add(fingerprint)
            scope_excluded.append({'entry_id': entry['id'], 'fingerprint': fingerprint,
                                   'dimensions': dimensions(entry['specification']),
                                   'reason': 'Atlas theories are restricted to four dimensions'})
        if standard_model_only(entry['specification'], fingerprint=fingerprint):
            excluded.add(fingerprint)
            sm_only_excluded.append({'entry_id': entry['id'], 'fingerprint': fingerprint,
                                     'reason': 'Unextended Standard Model gauge and matter inventory'})
        references = []
        for ref in entry['references']:
            paper_id = ref['paper_id']
            before_by_paper.setdefault(paper_id, []).append(original)
            paper = papers[paper_id]
            record = records.get(paper_id)
            luna_origin = paper.get('extractor', {}).get('model') == 'gpt-6-luna' or record is not None
            support = publication_support(record, paper, fingerprint, entry)
            witness = ref.get('inventory_witness', {})
            source_witness = (witness.get('fingerprint') == fingerprint
                              and witness.get('model') == 'gpt-6.1-terra'
                              and current_sol_decision(record, paper) is None
                              and not source_exclusion(record, paper))
            approved = bool(fingerprint not in excluded and (support or source_witness))
            if approved and ((support or {}).get('kind')=='terra' or source_witness):
                approved_entries.add(entry['id'])
            if approved and (support or {}).get('kind') == 'sol':
                sol_entries.add(entry['id'])
            if fingerprint not in excluded and (not luna_origin or approved):
                references.append(ref)
            else:
                affected.add(paper_id)
                removed_refs.append({'entry_id': entry['id'], 'paper_id': paper_id})
        entry['references'] = references
        refresh_flag(entry)
        if references:
            retained.append(entry)
        else:
            removed_entries.append(entry['id'])
    result['entries'] = retained
    fingerprints = {identity(entry['specification'])['fingerprint']: entry for entry in retained}
    for paper_id in affected:
        receipt = annotations['papers'].get(paper_id)
        if receipt is None:
            continue
        if (receipt.get('extractor') or {}).get('model') not in (None, 'gpt-6-luna'):
            # Explicit withdrawals also remove independent support, preserving
            # its original producer and evidence rather than relabeling it Luna.
            bindings = {name: identity(entry['specification'])['fingerprint']
                        for entry in before_by_paper[paper_id]
                        for name in [entry['id'], *[a['id'] for a in entry.get('aliases', [])]]}
            bindings.update(receipt.get('model_fingerprints', {}))
            removed_ids = {ref['entry_id'] for ref in removed_refs if ref['paper_id'] == paper_id}
            if any(bindings.get(entry_id) not in excluded for entry_id in removed_ids):
                raise ValueError('Inventory review requires the original Luna annotation receipt')
            for model in list(receipt['models']):
                fp = bindings.get(model['entry_id'])
                if fp in excluded:
                    detached = {'fingerprint': fp, 'model': model}
                    if detached not in receipt.setdefault('detached_models', []):
                        receipt['detached_models'].append(detached)
                    receipt['models'].remove(model)
                    receipt.get('model_fingerprints', {}).pop(model['entry_id'], None)
            continue
        annotations['papers'][paper_id] = bind_luna_receipt(annotations['papers'].get(paper_id),
            before_by_paper[paper_id], retained, papers[paper_id], fingerprints=fingerprints)
    report = {'policy': 'Use definitive Sol decisions when available and completed Terra reviews otherwise',
              'before': {'entries': len(data['entries']), 'papers': len(data['papers'])},
              'after': {'entries': len(retained), 'papers': len(result['papers'])},
              'source_excluded_papers': [{'paper_id': pid, 'arxiv': papers[pid]['arxiv'], 'decision': source_exclusion(record, papers[pid])}
                  for pid, record in records.items() if pid in papers and source_exclusion(record, papers[pid])],
              'dimensional_scope': '4D only',
              'scope_excluded_entries': scope_excluded,
              'sm_only_excluded_entries': sm_only_excluded,
              'retained_terra_reviewed_entries': len(approved_entries),
              'retained_sol_reviewed_entries': len(sol_entries),
              'retained_other_supported_entries': len(retained)-len(approved_entries | sol_entries),
              'removed_luna_only_entry_ids': sorted(removed_entries),
              'removed_unverified_luna_references': removed_refs,
              'affected_luna_papers': len(affected)}
    return result, annotations, report
