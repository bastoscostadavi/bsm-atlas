"""Deterministically apply the Abelian-basis audit to a verified release."""
from hashlib import file_digest
import json

from .catalogue import write_json
from .consolidate_abelian import audit, consolidate, remap_store


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def verify_literature(old, new, mapping, groups):
    """Verify complete annotations, including every paper's rationale, quote and locator."""
    objects = papers = collisions = 0
    for paper, receipt in old['papers'].items():
        affected = [row for row in receipt['models'] if mapping.get(row['entry_id'], row['entry_id']) in groups]
        if not affected:
            continue
        papers += 1
        merged = {row['entry_id']: row for row in new['papers'][paper]['models']}
        seen = set()
        for row in affected:
            retained = mapping.get(row['entry_id'], row['entry_id'])
            collisions += retained in seen
            seen.add(retained)
            for kind in ('problems', 'mechanisms'):
                for annotation in row.get(kind, []):
                    if annotation not in merged[retained][kind]:
                        raise ValueError(f'{paper} lost a {kind} annotation for {retained}')
                    objects += 1
    return dict(affected_annotation_objects_verified=objects, affected_literature_papers=papers,
                merged_literature_rows=collisions)


def derive(files, stage, original, supplied_plan=None):
    """Write derived sources and audit to a private staging directory."""
    plan = audit(files['catalogue.json'])
    if supplied_plan is not None:
        provided = json.loads(supplied_plan.read_bytes())
        if any(provided.get(key) != value for key, value in plan.items()):
            raise ValueError('Supplied plan disagrees with the recomputed release audit')
    if plan['blocked']:
        raise ValueError('The release audit includes unresolved comparisons')
    retained = {group[0]['id'] for group in plan['groups']}
    data, mapping, merges = consolidate(json.loads(files['catalogue.json'].read_bytes()), plan)
    report = {**plan, 'before': plan['entries'], 'after': len(data['entries']),
              'merged_entries': len(merges), 'merges': merges, 'original_sha256': original}
    write_json(stage / 'catalogue.json', data)
    del data
    for name in ('literature_links.json', 'extraction_reviews.json'):
        old = json.loads(files[name].read_bytes())
        new = remap_store(name, old, mapping)
        if name == 'literature_links.json':
            report.update(verify_literature(old, new, mapping, retained))
        write_json(stage / name, new)
        del old, new
    hashes = {name: digest(stage / name) for name in files}
    report.update(updated_sha256=dict(hashes), consolidated_sha256=hashes['catalogue.json'])
    audit_name = 'abelian_basis_audit.json'
    write_json(stage / audit_name, report)
    hashes[audit_name] = digest(stage / audit_name)
    return report, hashes
