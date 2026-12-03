"""The authoritative catalogue: complete specifications and paper references."""
from copy import deepcopy
from contextlib import closing, contextmanager
from fractions import Fraction
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from .catalogue_identity import (IncompleteContent, canonicalize, normalize_spec,
                                 object_keys, primitive_charge_scale)
from .symbolic_identity import canonicalize_family
from .scalar_conventions import CONVENTION as SCALAR_CONVENTION, uniform_scalar, is_scalar
from .parameterized_entry import SCHEMA as PARAMETER_SCHEMA, specialize, validation_report
from .completion_provenance import (validate_assumptions, validate_flag, refresh_flag, merge_assumptions, normalize_references)
from .contributions import contribution, merge_contributions, validate_contributions

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'atlas/catalogue.json'
DATABASE = ROOT / 'website/downloads/field-catalogue.sqlite'


@contextmanager
def exclusive_lock(path, *, wait=False):
    """Fail rather than race another writer; the OS releases locks on crashes."""
    with Path(path).open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as error:
            raise ValueError('Another process holds the lock: ' + str(path)) from error
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def source_lock(path=SOURCE, *, wait=False):
    return exclusive_lock(Path(path).resolve().with_suffix('.json.lock'), wait=wait)


def write_json(path, data):
    """Atomically replace a JSON file, never sharing a fixed temporary filename."""
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.' + path.name + '-', delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def identity(spec):
    return canonicalize_family(spec) if spec.get('schema_version') == 'field-content-3' else canonicalize(spec)


def normalize(spec):
    if not isinstance(spec,dict):
        raise IncompleteContent('A specification must be an object')
    if spec.get('schema_version') == 'field-content-3':
        if not spec.get('parameters'):
            return normalize_spec(specialize(spec,{}))
        result=canonicalize_family(spec)['normalized_entry']
        for row in result['matter']:
            if is_scalar(row['lorentz']): uniform_scalar(row,result['gauge_factors'],result['parameters'],result.get('constraints', []))
        return result
    return normalize_spec(spec)


CONTROL_CHARACTERS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise IncompleteContent('Expected a nonempty string')
    # Stray escapes (terminal colour codes, mangled TeX) have entered names and
    # bibliography text before; they are invisible and break XML exports.
    if CONTROL_CHARACTERS.search(value):
        raise IncompleteContent('Text contains control characters: ' + repr(value))


def validate(data, *, _specification_cache=None):
    """Reject partial inputs, extra schema fields and duplicate identities."""
    object_keys(data, {'schema_version', 'papers', 'entries'})
    if data['schema_version'] != 'bsm-atlas-1':
        raise IncompleteContent('Unsupported catalogue schema')
    if not isinstance(data['papers'], list) or not isinstance(data['entries'], list):
        raise IncompleteContent('Papers and entries must be lists')
    papers, ids, fingerprints = set(), set(), set()
    for p in data['papers']:
        object_keys(p, {'id', 'arxiv', 'title', 'authors'}, {'extraction_status', 'extractor', 'url', 'date', 'date_precision', 'author_names'})
        if 'extractor' in p:
            from .extractors import validate_extractor
            validate_extractor(p['extractor'])
        for key, value in p.items():
            if key not in {'extractor', 'author_names'} and not (key == 'arxiv' and value == ''):
                text(value)
        if p.get('extraction_status', 'not_started') not in {'not_started', 'complete', 'unresolved'}:
            raise IncompleteContent('Invalid paper extraction status')
        if p['id'] in papers or (p['arxiv'] and not re.fullmatch(r'(?:\d{4}\.\d{4,5}|[a-z-]+/\d{7})v[1-9]\d*', p['arxiv'])):
            raise IncompleteContent('Use unique paper IDs and versioned arXiv identifiers')
        if not p['arxiv'] and not all(p.get(k) for k in ('url', 'date', 'date_precision')):
            raise IncompleteContent('Non-arXiv papers require a source URL and dated bibliography')
        if 'url' in p and not re.fullmatch(r'https://[^\s]+', p['url']):
            raise IncompleteContent('Paper URLs require HTTPS')
        if 'date' in p or 'date_precision' in p:
            from .attribution_research import validate_date
            validate_date(p.get('date'), p.get('date_precision'))
        if 'author_names' in p:
            if not isinstance(p['author_names'], list) or not p['author_names']:
                raise IncompleteContent('Paper author_names require individual names')
            for name in p['author_names']:text(name)
        papers.add(p['id'])
    arxiv_ids=[p['arxiv'] for p in data['papers'] if p['arxiv']]
    if len(set(arxiv_ids)) != len(arxiv_ids):
        raise IncompleteContent('Repeated paper version')
    for e in data['entries']:
        object_keys(e, {'id', 'name', 'specification', 'references'}, {'aliases','completion_assumed','contributions','spacetime'})
        if 'contributions' in e:
            validate_contributions(e['contributions'])
        text(e['id']); text(e['name'])
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', e['id']) or e['id'] in ids:
            raise IncompleteContent('Entry IDs must be unique URL slugs')
        ids.add(e['id'])
        s=e['specification']
        if not isinstance(s,dict): raise IncompleteContent('A specification must be an object')
        if s.get('schema_version') not in {'field-content-2', 'field-content-3'}:
            raise IncompleteContent('Store field-content-2 or field-content-3 specifications')
        if set(s) - {'schema_version','inventory_complete','gauge_factors','matter','parameters','constraints'}:
            raise IncompleteContent('Put names and references on the theory object, outside its specification')
        # Batch writers can reuse successful mathematical checks of exact,
        # immutable specification bytes. All entry/reference/uniqueness checks
        # below still run on every validation; editing a spec changes its key.
        from .json_memo import _plain_json
        cacheable = _specification_cache is not None and _plain_json(s)
        key = json.dumps(s, sort_keys=True, separators=(',', ':')) if cacheable else None
        if cacheable and key in _specification_cache:
            h = _specification_cache[key]
        else:
            if normalize(s) != s:
                raise IncompleteContent('Stored specifications must already be normalized: '+e['id'])
            h=identity(s)['fingerprint']
            if cacheable:
                if len(_specification_cache) >= 8192:
                    _specification_cache.clear()
                _specification_cache[key] = h
        if 'spacetime' in e:
            from .spacetime import declared
            declared(s, e['spacetime'])
        if h in fingerprints:
            raise IncompleteContent('Duplicate gauge–matter specification; combine paper references')
        fingerprints.add(h)
        if not isinstance(e['references'],list) or not e['references']:
            raise IncompleteContent('Every entry needs a paper reference')
        linked=set()
        for ref in e['references']:
            object_keys(ref, {'paper_id'}, {'locators','parameter_names','assumed_parts','inventory_witness'})
            if 'inventory_witness' in ref:
                witness=ref['inventory_witness'];object_keys(witness,{'fingerprint','model'})
                if witness['fingerprint']!=h or witness['model']!='gpt-6.1-terra':
                    raise IncompleteContent('Source witness must bind this inventory and the recorded assessor')
            validate_assumptions(ref,s,h)
            if ref['paper_id'] not in papers or ref['paper_id'] in linked:
                raise IncompleteContent('Unknown or repeated paper reference')
            linked.add(ref['paper_id'])
            if 'locators' in ref:
                if not isinstance(ref['locators'],list): raise IncompleteContent('Locators must be a list')
                for value in ref['locators']: text(value)
            if 'parameter_names' in ref:
                mapping=ref['parameter_names']
                if not isinstance(mapping,dict): raise IncompleteContent('Parameter names must be a map')
                for source,target in mapping.items():
                    text(source)
                    if target not in s.get('parameters',{}): raise IncompleteContent('Undeclared mapped parameter')
        validate_flag(e)
        if not isinstance(e.get('aliases',[]),list): raise IncompleteContent('Aliases must be a list')
        for alias in e.get('aliases',[]):
            object_keys(alias, {'id','name'}); text(alias['id']); text(alias['name'])
            if alias['id'] in ids: raise IncompleteContent('Repeated entry or alias ID')
            ids.add(alias['id'])
    return data


def load(path=SOURCE):
    return validate(json.loads(Path(path).read_text(encoding='utf-8')))


def check(spec, database=DATABASE):
    """Read-only exact and same-algebra lookup against a built SQLite export."""
    if isinstance(spec, dict) and spec.get('schema_version') == PARAMETER_SCHEMA:
        report = validation_report(spec)
        if report['normalized_entry']['parameters']:
            with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as con:
                matches = [{'entry_id': row[0], 'name': row[1]} for row in con.execute(
                    'SELECT e.entry_id,e.name FROM entry_identity i JOIN entries e ON i.entry_id=e.entry_id WHERE i.fingerprint=?',
                    (report['fingerprint'],))]
                if not matches:
                    matches = _automorphic_database_matches(report['normalized_entry'],con)
            return {**report,
                    'status': 'exact_symbolic_template_match' if matches else 'no_exact_symbolic_template_match',
                    'matches': matches,
                    'action': 'Link the paper to the existing entry.' if matches else
                    'No exact canonical template matches. A different normalized template or domain is not proof of a new family of physical models.'}
        spec = specialize(report['normalized_entry'], {})
    result = canonicalize(spec)
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as con:
        matches = [{'entry_id': row[0], 'name': row[1]} for row in con.execute(
            'SELECT e.entry_id,e.name FROM entry_identity i JOIN entries e ON i.entry_id=e.entry_id WHERE i.fingerprint=?',
            (result['fingerprint'],))]
        if not matches:
            matches = _automorphic_database_matches(spec,con)
        algebra = json.loads(result['canonical_json'])['gauge_factors']
        candidates = [{'entry_id': row[0], 'name': row[1], 'algebra': row[2]} for row in con.execute(
            'SELECT e.entry_id,e.name,a.algebra FROM entry_identity i JOIN entries e ON i.entry_id=e.entry_id JOIN full_gauge_algebras a ON a.full_algebra_id=e.full_algebra_id WHERE a.canonical_json=?',
            (json.dumps({'schema_version': 'full-gauge-algebra-1', 'gauge_factors': algebra},
                        sort_keys=True, separators=(',', ':')),))]
    return {'status': 'exact_field_content_match' if matches else 'no_exact_match',
            'fingerprint': result['fingerprint'], 'matches': matches,
            'same_algebra_candidates': [] if matches else candidates,
            'action': 'Link the paper to the existing entry; do not create a second field-content entry.' if matches else
            'No exact canonical match exists. No exact match does not prove physical novelty.',
            'limits': 'Field-content equivalence includes global finite Dynkin-diagram automorphisms, not arbitrary physical-theory equivalence. General U(1) basis mixing and different regimes require reconciliation. This is not an SM-embedding, anomaly or viability check.'}


def _automorphic_database_matches(spec, con):
    from .gauge_automorphisms import specifications
    matches = {}
    for image in specifications(spec):
        for row in con.execute(
                'SELECT e.entry_id,e.name FROM entry_identity i JOIN entries e ON i.entry_id=e.entry_id WHERE i.fingerprint=?',
                (identity(image)['fingerprint'],)):
            matches[row[0]] = {'entry_id':row[0],'name':row[1]}
    return list(matches.values())


def prepare(spec, database=None, values=None):
    """Normalize a source-established specification without writing any files."""
    if isinstance(spec, dict) and spec.get('schema_version') == PARAMETER_SCHEMA:
        if values is not None or not spec.get('parameters'):
            assignment = {} if values is None else values
            result = prepare(specialize(spec, assignment), database)
            result['parameter_assignment'] = deepcopy(assignment)
            result['constraint_check'] = 'passed'
            return result
        report = validation_report(spec)
        if database is not None:
            report['duplicate_check'] = check(spec, database)
        return report
    if values is not None:
        raise IncompleteContent('--values is only supported for field-content-3 entries')
    original = deepcopy(spec)
    normalized = normalize_spec(spec)
    transformations = []
    for factor in normalized['gauge_factors']:
        if factor['family'] != 'U1':
            continue
        scale = primitive_charge_scale(row['gauge_representations'][factor['id']]['charge']
                                       for row in original['matter'])
        transformations.append({
            'factor_id': factor['id'], 'normalization': 'primitive_integer_full_inventory',
            'positive_source_scale': str(scale) if scale is not None else None,
            'generator_orientation': 'retained',
            'note': 'All-zero assignments have no primitive nonzero unit.' if not any(
                Fraction(row['gauge_representations'][factor['id']]['charge']) for row in normalized['matter']) else
                'Scale may be combined with charge conjugation when converting source fermions.'})
    result = {'status': 'normalized_entry',
              'normalized_entry': normalized, 'transformations': transformations,
              'scalar_convention': SCALAR_CONVENTION,
              'fingerprint': canonicalize(normalized)['fingerprint'],
              'action': 'The theory specification is normalized. Writers reconcile its canonical fingerprint before insertion. Scalar copies use irreducible real gauge modules. This diagnostic command does not write data or certify source accuracy or physical consistency.'}
    if database is not None:
        result['duplicate_check'] = check(normalized, database)
    if spec != original:
        raise AssertionError('Preparation mutated the extraction input')
    return result


def ingest(data, candidate, *, _fingerprints=None, contributor=None, timestamp=None, contribution_id=None):
    """Normalize and reconcile. An internal batch index avoids quadratic scans.

    The batch caller owns a private, initially validated working copy and must
    validate the complete result before its atomic write. The public single-entry
    path remains pure and validates both input and output. Supplying the actual
    contributor records a proposal and, for a new entry, an addition. A stable
    contribution_id makes context replay idempotent while preserving its first
    recorded timestamp. Legacy dates and actors are never inferred. Explicit
    candidate contribution events survive reconciliation without modification.
    """
    batch = _fingerprints is not None
    result = data if batch else deepcopy(data)
    if not batch: validate(result)
    candidate=deepcopy(candidate)
    if (timestamp is not None or contribution_id is not None) and contributor is None:
        raise IncompleteContent('Contribution context requires a contributor')
    proposed = contribution(contributor, action='proposed', at=timestamp,
                            event_id=contribution_id) if contributor is not None else None
    # Validate shape before duplicate reconciliation; reject unrelated extras.
    object_keys(candidate, {'id','name','specification','references'}, {'aliases','completion_assumed','contributions','spacetime'})
    source_spec=candidate['specification']
    from .atlas_scope import require_bsm_inventory
    candidate['specification']=normalize(source_spec)
    require_bsm_inventory(candidate['specification'])
    normalize_references(candidate,source_spec)
    # A supplied flag is checked, not silently repaired. New source witnesses
    # derive their flag when the wrapper omits it.
    validate({'schema_version':'bsm-atlas-1','papers':result['papers'],'entries':[candidate]})
    if 'spacetime' in candidate:
        if candidate['spacetime']['algebra'] is None:
            raise IncompleteContent('A theory requires a definite spacetime assignment.')
        candidate['spacetime'].pop('note', None)
    if 'completion_assumed' not in candidate: refresh_flag(candidate)
    h=identity(candidate['specification'])['fingerprint']
    existing = _fingerprints.get(h) if batch else next(
        (e for e in result['entries'] if identity(e['specification'])['fingerprint']==h),None)
    if existing is None:
        # Coordinate fingerprints remain stable for evidence.  Reconcile the
        # extra finite gauge-automorphism orbit before admitting a new entry.
        from .gauge_automorphisms import find_equivalent
        index = _fingerprints if batch else {
            identity(e['specification'])['fingerprint']:e for e in result['entries']}
        existing = find_equivalent(candidate['specification'],index)
    if existing is not None and identity(existing['specification'])['fingerprint'] != h:
        from .gauge_automorphisms import rebind_reference
        candidate['references'] = [rebind_reference(ref,candidate['specification'],existing['specification'])
                                   for ref in candidate['references']]
        if batch:
            # Batch review callers can resolve their source-coordinate key
            # to the retained representative without creating a new entry.
            _fingerprints[h] = existing
    events = merge_contributions((existing or {}).get('contributions', []), candidate.get('contributions', []))
    if proposed is not None:
        # A replay records no new action or time. Explicit incoming histories
        # have already undergone the strict immutable-event merge above.
        previous = next((event for event in events if event['id'] == proposed['id']), None)
        if previous is not None:
            if previous['actor'] != proposed['actor'] or previous['action'] != 'proposed':
                raise IncompleteContent('Conflicting contribution context: ' + proposed['id'])
        else:
            events = merge_contributions(events, [proposed])
        if existing is None:
            added = contribution(contributor, at=proposed['at'], event_id=proposed['id'] + ':added')
            events = merge_contributions(events, [added])
    if existing:
        if incoming := candidate.get('spacetime'):
            current = existing.get('spacetime')
            if current is None or (current['algebra'] is None and incoming['algebra'] is not None):
                existing['spacetime'] = incoming
            elif incoming['algebra'] is not None and any(current.get(k) != incoming.get(k) for k in ('algebra', 'N')):
                raise IncompleteContent('Conflicting spacetime assignments for the same component spectrum. Review the sources before reconciling them.')
        if events:
            existing['contributions'] = events
        for alias in [{'id':candidate['id'],'name':candidate['name']},*candidate.get('aliases',[])]:
            if alias['id'] != existing['id'] and not any(a['id']==alias['id'] for a in existing.get('aliases',[])):
                existing.setdefault('aliases',[]).append(alias)
        for ref in candidate['references']:
            old=next((r for r in existing['references'] if r['paper_id']==ref['paper_id']),None)
            if old is None: existing['references'].append(ref)
            else:
                for locator in ref.get('locators',[]):
                    if locator not in old.get('locators',[]): old.setdefault('locators',[]).append(locator)
                if ref.get('parameter_names'):
                    if old.get('parameter_names') not in (None,ref['parameter_names']):
                        raise IncompleteContent('Conflicting source parameter names')
                    old['parameter_names']=ref['parameter_names']
                merge_assumptions(old,ref)
                if ref.get('inventory_witness'):
                    old['inventory_witness'] = deepcopy(ref['inventory_witness'])
        refresh_flag(existing)
        target=existing['id']
    else:
        if 'spacetime' not in candidate:
            # Legacy extraction receipts have no explicit spacetime field.
            # Preserve replay compatibility while recording the inferred assignment.
            from .spacetime import audit
            linked = {ref['paper_id'] for ref in candidate['references']}
            papers = {paper['id']: paper for paper in result['papers'] if paper['id'] in linked}
            assignment = audit(candidate, papers)
            if assignment['algebra'] is None:
                raise IncompleteContent('A theory requires a definite spacetime assignment: ' + assignment['note'])
            candidate['spacetime'] = {key: assignment[key] for key in ('algebra', 'N')
                                      if key in assignment}
        if events:
            candidate['contributions'] = events
        result['entries'].append(candidate); target=candidate['id']
        if batch: _fingerprints[h] = candidate
    if not batch: validate(result)
    return result,target
