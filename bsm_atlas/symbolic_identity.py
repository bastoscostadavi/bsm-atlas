"""Exact syntactic identity for integer-polynomial charge templates.

Quotient parameter names, factor/row order and repeated-factor permutations.
Constraints remain an explicit part of identity: no domain solver, parameter
shifts, charge-basis changes or general family-equivalence claim is made.
"""
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from itertools import permutations, product
from math import factorial
import json

from .catalogue_identity import IncompleteContent
from .charge_expressions import Polynomial, parameter_names, parse_charge, parse_constraints
from .parameterized_entry import normalize_parameterized

CONVENTION = 'symbolic-template-2'
MAX_CANONICAL_CHOICES = 4096


def _rename(polynomial, mapping, names):
    positions = {name: i for i, name in enumerate(names)}
    terms = {}
    for powers, coefficient in polynomial.terms.items():
        renamed = [0] * len(names)
        for old, power in zip(polynomial.names, powers):
            renamed[positions[mapping[old]]] = power
        terms[tuple(renamed)] = coefficient
    return Polynomial(names, terms).render()


def _role_orderings(spec, source_names, charges, atoms, factor_choices):
    """Invariant parameter roles bound searches that previously required n!.

    Roles only partition the allowed relabellings; the final comparison still
    serializes the complete polynomial inventory. Equal output therefore gives
    an explicit factor/parameter relabelling, never a heuristic hash match.
    Older tractable templates retain their exhaustive canonical forms.
    """
    roles = {name: [] for name in source_names}
    def skeleton(polynomial):
        return sorted((coefficient, sorted(power for power in powers if power))
                      for powers, coefficient in polynomial.terms.items())
    def register(polynomial, context):
        for powers, coefficient in polynomial.terms.items():
            for index, power in enumerate(powers):
                if power:
                    role = [context, coefficient, power,
                            sorted(p for i,p in enumerate(powers) if i != index and p)]
                    roles[source_names[index]].append(json.dumps(role, sort_keys=True, separators=(',',':')))
    # Splitting identical matter rows must not change the parameter partition.
    merged = {}
    for row, qs in zip(spec['matter'], charges):
        key = json.dumps({k:row[k] for k in ('lorentz','reality','gauge_representations')},sort_keys=True)
        if key not in merged: merged[key] = [row, qs, 0]
        merged[key][2] += row['copies']
    for row, qs, copies in merged.values():
        nonabelian = sorted((a['family'],a['rank'],row['gauge_representations'][a['id']]['dynkin'])
                             for a in spec['gauge_factors'] if a['family'] != 'U1')
        context = [row['lorentz'], row['reality'], copies, nonabelian,
                   sorted(json.dumps(skeleton(q)) for q in qs.values())]
        for polynomial in qs.values():
            register(polynomial, ['charge', context, skeleton(polynomial)])
    for left, op, right, _ in atoms:
        register(left, ['constraint',op,'left',skeleton(left),skeleton(right)])
        register(right,['constraint',op,'right',skeleton(left),skeleton(right)])
    groups = defaultdict(list)
    for name in source_names:
        groups[json.dumps(sorted(roles[name]))].append(name)
    groups = [groups[key] for key in sorted(groups)]
    choices = factor_choices
    for group in groups: choices *= factorial(len(group))
    if choices > MAX_CANONICAL_CHOICES:
        raise IncompleteContent('Symbolic parameter/factor canonicalization exceeds the safe search bound after invariant-role refinement; explicit reconciliation is required')
    return (tuple(name for group in choices for name in group)
            for choices in product(*(permutations(group) for group in groups)))


def _canonicalize_with_trace(encoded, observer=None):
    spec = json.loads(encoded)
    source_names = parameter_names(spec['parameters'])
    names = tuple('z' + str(i + 1) for i in range(len(source_names)))
    groups = defaultdict(list)
    for factor in spec['gauge_factors']:
        groups[(factor['family'], factor['rank'])].append(factor)
    groups = [groups[k] for k in sorted(groups, key=lambda k: (k[0] == 'U1', k[0], -k[1]))]
    factor_choices = 1
    for group in groups:
        factor_choices *= factorial(len(group))
    choices = factorial(len(names))*factor_choices
    atoms = parse_constraints(spec['constraints'], source_names)
    charges = [{a['id']: parse_charge(row['gauge_representations'][a['id']]['charge'], source_names)
                for a in spec['gauge_factors'] if a['family'] == 'U1'} for row in spec['matter']]
    orderings = (permutations(source_names) if choices <= MAX_CANONICAL_CHOICES else
                 _role_orderings(spec, source_names, charges, atoms, factor_choices))
    best, best_mapping, best_constraints, best_charges = None, None, None, None
    identity_candidate = None
    for ordering in orderings:
        mapping = dict(zip(ordering, names))
        identity_ordering = ordering == names
        constraints = sorted({_rename(a, mapping, names) + ' ' + op + ' ' + _rename(b, mapping, names)
                              for a, op, b, _ in atoms})
        renamed = [{key: _rename(p, mapping, names) for key, p in row.items()} for row in charges]
        for factor_choices in product(*(permutations(group) for group in groups)):
            factors = [a for group in factor_choices for a in group]
            merged = defaultdict(int)
            row_keys = []
            for row, qs in zip(spec['matter'], renamed):
                content = {'lorentz': row['lorentz'], 'reality': row['reality'],
                           'gauge': [({'charge': qs[a['id']]} if a['family'] == 'U1' else
                                      row['gauge_representations'][a['id']]) for a in factors]}
                row_key = json.dumps(content, sort_keys=True, separators=(',', ':'))
                merged[row_key] += row['copies']
                row_keys.append(row_key)
            payload = {'identity_convention': CONVENTION, 'schema_version': 'field-content-3',
                       'gauge_factors': [{k: a[k] for k in ['family', 'rank']} for a in factors],
                       'parameters': {name: {'domain': 'integer'} for name in names},
                       'constraints': constraints,
                       'matter': [{**json.loads(row), 'copies': n} for row, n in sorted(merged.items())]}
            candidate = json.dumps(payload, sort_keys=True, separators=(',', ':'))
            if observer is not None:
                observer(candidate, factors, spec['matter'], row_keys, sorted(merged))
            if identity_ordering and (identity_candidate is None or candidate < identity_candidate):
                identity_candidate = candidate
            if best is None or candidate < best:
                best, best_mapping = candidate, mapping
                best_constraints, best_charges = constraints, renamed
    # The public specification preserves factor IDs and source row order.
    # Only the identity payload removes those identifiers.
    normalized = deepcopy(spec)
    normalized['parameters'] = {name: {'domain': 'integer'} for name in names}
    normalized['constraints'] = best_constraints
    for row, charges in zip(normalized['matter'], best_charges):
        for key, charge in charges.items():
            row['gauge_representations'][key]['charge'] = charge
    normalized = normalize_parameterized(normalized)
    # Tied permutations of indistinguishable parameters can change their
    # names on every pass without changing the canonical payload. If the
    # input already attains that payload, keep its row coordinates. Preserve
    # the existing map when its application already leaves the input fixed.
    if identity_candidate == best and normalized != spec:
        normalized = spec
        best_mapping = {name: name for name in names}
    return {'fingerprint': sha256(best.encode()).hexdigest(), 'canonical_json': best,
            'normalized_entry': normalized, 'parameter_renaming': best_mapping,
            'identity_convention': CONVENTION}


@lru_cache(maxsize=128)
def _canonicalize(encoded):
    return _canonicalize_with_trace(encoded)


def canonicalize_family(spec):
    normalized = normalize_parameterized(spec)
    result = _canonicalize(json.dumps(normalized, sort_keys=True, separators=(',', ':')))
    return deepcopy(result)
