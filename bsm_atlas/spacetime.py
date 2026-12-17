"""Four-dimensional spacetime assignments and exact supermultiplet checks."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from .characters import positive_roots
from .charge_expressions import parse_charge
from .entry_validation import IncompleteContent, object_keys
from .field_conventions import weyl_dimension
from .presentation import simple_algebra_dimension
from .scalar_conventions import dual_weight, real_scalar, representation_type, uniform_scalar

POINCARE = 'Poincaré'
SUPER = 'super-Poincaré'
SCALAR = {'dimension': 4, 'scheme': 'jL_jR', 'irreps': [['0', '0']]}
WEYL = {'dimension': 4, 'scheme': 'jL_jR', 'irreps': [['1/2', '0']]}
SUSY = re.compile(
    r'\bsupersymmetr\w*|\bsusy\b|\b\w*mssm\w*\b|super(?:field|multiplet|potential|gravity|[- ]?yang)'
    r'|hypermultiplet|gaugino|squark|higgsino|slepton|gravitino|goldstino', re.I)
NEGATED = re.compile(r'\b(?:non|un)[\s‐‑–-]*(?:susy|supersymmetr\w*)\b', re.I)
EXTENDED = re.compile(
    r'\bN\s*[=–-]\s*([234])\b\s*(?:[- ]*(?:susy|supersymmetr\w*|super[- ]?yang|vector multiplet|gauge sector))?',
    re.I)
SPECTATOR = re.compile(r'\bSM[- ]spectator(?:s| completion)?\b', re.I)
MULTIPLET_LOCATOR = re.compile(r'\b(?:chiral|vector|gauge|Higgs|matter) super(?:fields?|multiplets?)\b', re.I)
REVIEW_SCHEMA = 'atlas-spacetime-review-1'


@lru_cache(maxsize=None)
def adjoint(family, rank):
    dimension = simple_algebra_dimension(family, rank)
    return next(weight for weight in positive_roots(family, rank)
                if min(weight) >= 0 and weyl_dimension(family, weight) == dimension)


def gauge_key(reps, factors):
    return tuple(reps[f['id']]['charge'] if f['family'] == 'U1'
                 else tuple(reps[f['id']]['dynkin']) for f in factors)


def gauge_reps(weight, factors):
    return {f['id']: {'charge': value} if f['family'] == 'U1' else {'dynkin': list(value)}
            for value, f in zip(weight, factors)}


def conjugate(weight, factors, parameters):
    return tuple(parse_charge('-(' + value + ')', tuple(parameters)).render()
                 if factor['family'] == 'U1' else dual_weight(factor['family'], value)
                 for value, factor in zip(weight, factors))


def scalar_key(row, factors, parameters, constraints):
    if not parameters:
        normalized, _ = real_scalar(row, factors)
        return gauge_key(normalized['gauge_representations'], factors), normalized['copies']
    normalized = uniform_scalar(row, factors, parameters, constraints)
    weight = gauge_key(normalized['gauge_representations'], factors)
    # In a symbolic family neither sign of a nonconstant charge is preferred.
    return min(weight, conjugate(weight, factors, parameters)), normalized['copies']


def component_counts(spec):
    factors = spec['gauge_factors']
    parameters, constraints = spec.get('parameters', {}), spec.get('constraints', [])
    scalars, fermions = Counter(), Counter()
    for row in spec['matter']:
        if row['lorentz'] == SCALAR:
            weight, copies = scalar_key(row, factors, parameters, constraints)
            scalars[weight] += copies
        elif row['lorentz'] == WEYL:
            fermions[gauge_key(row['gauge_representations'], factors)] += row['copies']
        else:
            raise ValueError('A recorded Lorentz representation falls outside the supported spin-0, Weyl and gauge-vector supermultiplets.')
    return scalars, fermions


def vector_weights(factors):
    neutral = ['0' if f['family'] == 'U1' else (0,) * f['rank'] for f in factors]
    for i, factor in enumerate(factors):
        weight = neutral.copy()
        if factor['family'] != 'U1':
            weight[i] = adjoint(factor['family'], factor['rank'])
        yield factor['id'], tuple(weight)


def weyl_components(spec, n, rows):
    """Return the oriented left-handed Weyl spectrum, including gauginos."""
    factors = spec['gauge_factors']
    for row in rows:
        reps, copies = row['gauge_representations'], row['copies']
        if row['kind'] == 'Vector':
            copies *= 4 if n == 3 else n
        yield {'lorentz': WEYL, 'gauge_representations': reps, 'copies': copies, 'reality': 'none'}
        if row['kind'] == 'Hyper':
            dual = conjugate(gauge_key(reps, factors), factors, spec.get('parameters', {}))
            yield {'lorentz': WEYL, 'gauge_representations': gauge_reps(dual, factors),
                   'copies': copies, 'reality': 'none'}


def expand(spec, n, rows):
    """Expand to oriented Weyl copies, real scalar modules and gauge connections."""
    factors = spec['gauge_factors']
    parameters, constraints = spec.get('parameters', {}), spec.get('constraints', [])
    scalars, fermions, connections = Counter(), Counter(), Counter()
    for row in weyl_components(spec, n, rows):
        fermions[gauge_key(row['gauge_representations'], factors)] += row['copies']

    def scalar(reps, copies, reality):
        row = {'lorentz': SCALAR, 'copies': copies, 'reality': reality, 'gauge_representations': reps}
        weight, count = scalar_key(row, factors, parameters, constraints)
        scalars[weight] += count

    for row in rows:
        reps, copies = row['gauge_representations'], row['copies']
        weight = gauge_key(reps, factors)
        if row['kind'] == 'Vector':
            connections[(row['factor'], weight)] += copies
            if n > 1:
                scalar(reps, (2 if n == 2 else 6) * copies, 'real')
        else:
            scalar(reps, copies, 'complex')
            if row['kind'] == 'Hyper':
                dual = conjugate(weight, factors, parameters)
                scalar(gauge_reps(dual, factors), copies, 'complex')
    return scalars, fermions, connections


def multiplets(spec, n, components=None):
    """Construct multiplets, then compare their expansion to the full inventory."""
    if type(n) is not int or n not in (1, 2, 3, 4):
        raise ValueError('The supported super-Poincaré algebras have N=1, 2, 3 or 4.')
    factors = spec['gauge_factors']
    parameters = spec.get('parameters', {})
    scalars, fermions = component_counts(spec) if components is None else components
    remaining = fermions.copy()
    adjoints = list(vector_weights(factors))
    rows = []

    def add(kind, weight, copies, **extra):
        rows.append({'kind': kind, 'gauge_representations': gauge_reps(weight, factors),
                     'copies': copies, **extra})

    for factor, weight in adjoints:
        remaining[weight] -= 4 if n == 3 else n
        if remaining[weight] < 0:
            raise ValueError('Missing left-handed adjoint Weyl fields for the gauge factor ' + factor + '.')
        add('Vector', weight, 1, factor=factor)
    for weight in sorted(remaining):
        copies = remaining[weight]
        if not copies:
            continue
        if n >= 3:
            raise ValueError('There are additional Weyl fields outside the extended vector multiplets.')
        if n == 1:
            add('Chiral', weight, copies)
            continue
        dual = conjugate(weight, factors, parameters)
        if dual == weight:
            pairs, single = divmod(copies, 2)
            if pairs:
                add('Hyper', weight, pairs)
            if single:
                if representation_type(factors, gauge_reps(weight, factors)) != 'pseudoreal':
                    raise ValueError('A half-hypermultiplet requires a pseudoreal gauge representation.')
                add('Half-hyper', weight, 1)
        else:
            if remaining[dual] != copies:
                raise ValueError('The conjugate left-handed Weyl representations of a hypermultiplet have unequal multiplicities.')
            add('Hyper', weight, copies)
            remaining[dual] = 0
    expanded_scalars, expanded_fermions, connections = expand(spec, n, rows)
    if expanded_fermions != fermions or connections != Counter(adjoints):
        raise ValueError('Multiplets do not reproduce the Weyl chirality or gauge connections.')
    if expanded_scalars != scalars:
        raise ValueError('Multiplets do not reproduce the recorded real scalar representations and multiplicities.')
    return rows


def declared(spec, assignment):
    """Validate a source declaration and derive its rows in stored coordinates."""
    object_keys(assignment, {'algebra'}, {'N', 'note'})
    algebra = assignment['algebra']
    note = assignment.get('note')
    if 'note' in assignment and (not isinstance(note, str) or not note.strip()):
        raise IncompleteContent('Spacetime notes must be nonempty text.')
    if algebra is None:
        if not note or 'N' in assignment:
            raise IncompleteContent('An unresolved spacetime assignment needs a review reason.')
        return dict(assignment)
    if any(row['lorentz']['dimension'] != 4 for row in spec['matter']):
        raise IncompleteContent('A four-dimensional spacetime assignment requires a 4D inventory.')
    if algebra == POINCARE and 'N' not in assignment:
        return dict(assignment)
    if algebra != SUPER or 'N' not in assignment:
        raise IncompleteContent('Declare Poincaré, super-Poincaré with N, or an unresolved assignment.')
    try:
        return {**assignment, 'multiplets': multiplets(spec, assignment['N'])}
    except ValueError as error:
        raise IncompleteContent(str(error)) from error


def review_records(root):
    path = Path(root) / 'atlas/spacetime_reviews.json'
    if not path.is_file():
        return {}
    result = json.loads(path.read_text(encoding='utf-8'))
    if result['schema_version'] != REVIEW_SCHEMA or not isinstance(result['entries'], dict):
        raise ValueError('Invalid spacetime audit records.')
    return result['entries']


def public_catalogue(source, root):
    """Publish inventories with concrete 4D spacetime and normalized charge signs."""
    from .catalogue_identity import orient_charge_columns
    from .completion_provenance import with_completion_defaults
    papers = {paper['id']: paper for paper in source['papers']}
    reviews = review_records(root)
    entries = []
    for entry in source['entries']:
        assignment = audit(entry, papers, reviews.get(entry['id']))
        if assignment['algebra'] is not None:
            spec = entry['specification']
            if spec['schema_version'] == 'field-content-2':
                # Check the saved evidence against exact source bytes before
                # choosing the display orientation.
                spec = deepcopy(spec)
                orient_charge_columns(spec)
            entries.append({**with_completion_defaults(entry), 'specification': spec, 'spacetime': {
                key: assignment[key] for key in ('algebra', 'N') if key in assignment}})
    return {**source, 'entries': entries}


def public_catalogue_bytes(raw, root):
    source = json.loads(raw)
    public = public_catalogue(source, root)
    return raw if public == source else (json.dumps(public, ensure_ascii=False, indent=2) + '\n').encode()


def specification_digest(spec):
    raw = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return sha256(raw.encode('utf-8')).hexdigest()


def evidence(record, method, paper_id=None):
    result = {**record, 'evidence': method}
    if paper_id:
        result['paper_id'] = paper_id
    return result


def mentions_susy(text):
    return bool(SUSY.search(NEGATED.sub('', text)))


def audit(entry, papers, review=None):
    """Use exact components and entry-specific evidence to classify one theory."""
    spec = entry['specification']
    assignment = entry.get('spacetime')
    if (review is not None and review['specification_sha256'] == specification_digest(spec)
            and (assignment is None or assignment == review['assignment'])):
        paper_id = review.get('paper_id')
        return evidence(declared(spec, review['assignment']), 'source review',
                        paper_id if paper_id in papers else None)
    if assignment is not None:
        return evidence(declared(spec, assignment), 'stored assignment')
    if any(row['lorentz']['dimension'] != 4 for row in spec['matter']):
        return evidence({'algebra': None, 'note': 'The historical inventory includes non-4D Lorentz representations. Check the linked source for a separate complete 4D assignment.'}, 'recorded inventory')

    name = entry['name']
    aliases = [alias['name'] for alias in entry.get('aliases', [])]
    references = entry['references']
    relevant = [(reference['paper_id'], locator) for reference in references
                for locator in reference.get('locators', []) if mentions_susy(locator) or SPECTATOR.search(locator)]
    source_locator = next((paper_id for paper_id, locator in relevant if mentions_susy(locator)), None)
    direct = mentions_susy(name) or mentions_susy(entry['id'].replace('-', ' '))
    alias = any(mentions_susy(label) for label in aliases)
    try:
        components = component_counts(spec)
        rows = multiplets(spec, 1, components)
    except ValueError as error:
        rows, mismatch = None, str(error)
    spectator = any(SPECTATOR.search(label) for label in (name, *aliases))
    if not spectator and direct:
        spectator = bool(relevant) and all(SPECTATOR.search(locator) or not mentions_susy(locator)
                                           for _, locator in relevant)
    if spectator and rows is None and 'Missing left-handed adjoint' in mismatch:
        return evidence({'algebra': POINCARE, 'note': 'The full inventory includes ordinary SM spectators.'},
                        'recorded inventory and spectator notes', source_locator)
    if NEGATED.search(name):
        return evidence({'algebra': POINCARE}, 'entry name')
    if rows:
        possible = []
        for n in (2, 4):
            try:
                possible.append((n, multiplets(spec, n, components)))
            except ValueError:
                pass
        # Extended multiplets can always also be written in N=1 language.
        # Only a source review can select the whole theory's extended algebra.
        if possible:
            return evidence({'algebra': None, 'note': 'The inventory can form extended supermultiplets. Check the cited regime for the algebra acting on the whole assignment.'},
                            'recorded inventory', source_locator)
        if direct or source_locator:
            return evidence({'algebra': SUPER, 'N': 1, 'multiplets': rows}, 'name and inventory' if direct else 'source locator and inventory', source_locator)
        paper = next((ref['paper_id'] for ref in references
                      if mentions_susy(papers[ref['paper_id']]['title'])), None)
        reason = ('Supermultiplets match, but the source must establish supersymmetry for this assignment.'
                  if alias or paper else 'Supermultiplets match, but the entry has no explicit whole-assignment SUSY evidence.')
        return evidence({'algebra': None, 'note': reason}, 'recorded inventory', paper)
    extended_name = any(EXTENDED.search(label) for label in (name, *aliases))
    strong_locator = next((paper_id for paper_id, locator in relevant if MULTIPLET_LOCATOR.search(locator)), None)
    if direct or extended_name or strong_locator or (alias and source_locator):
        return evidence({'algebra': None, 'note': mismatch}, 'recorded inventory and SUSY source clues', source_locator)
    return evidence({'algebra': POINCARE}, 'recorded inventory')
