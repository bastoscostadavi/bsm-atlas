"""Canonical gauge–matter identity with irreducible-real scalar modules."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from itertools import permutations, product
from math import factorial
import json

from .entry_validation import (IncompleteContent, object_keys,
    primitive_charge_scale, conjugate, normalize_spec as validate_numerical)
from .scalar_conventions import conjugate_reps, is_scalar, orient_reps, real_scalar
from .json_memo import memoized_specification

SCHEMA = 'field-content-2'
LEGACY_EXHAUSTIVE_CHOICES = 4096
MAX_CANONICAL_CHOICES = 65536


@memoized_specification(maxsize=8192)
def normalize_components(spec):
    """Validate components and primitive charge units in the source basis."""
    if isinstance(spec,dict) and spec.get('schema_version')=='field-content-3':
        raise IncompleteContent('Use python3 -m bsm_atlas prepare for parameterized validation or specialize with --values before numerical identity checking')
    if not isinstance(spec,dict) or spec.get('schema_version') != SCHEMA:
        raise IncompleteContent('Use field-content-2 numerical inputs')
    source = deepcopy(spec)
    validation = deepcopy(spec)
    validation['schema_version'] = SCHEMA
    for f in validation.get('matter',[]) if isinstance(validation.get('matter'),list) else []:
        if isinstance(f,dict) and f.get('reality') == 'real_module':
            # Validate shape/Lorentz/Dynkin/charges; the explicit real-module unit is
            # validated below, not mistaken for an ordinary real charged irrep.
            f['reality'] = 'complex'
    result = validate_numerical(validation)
    sources = []
    for f in source['matter']:
        l = f['lorentz']
        weights = [[str(Fraction(x)) for x in w] for w in l['irreps']]
        pair = l['dimension'] == 4 and sorted(weights) == sorted([['1/2','0'],['0','1/2']])
        sources.extend([f] * (2 if pair and f['reality'] != 'majorana' else 1))
    if len(sources) != len(result['matter']):
        raise IncompleteContent('Source/component correspondence failed')
    fields = []
    for f,original in zip(result['matter'],sources):
        if is_scalar(f['lorentz']):
            try:
                # Charged modules retain their representative in the stored
                # generator basis. Their full conjugates are still equivalent.
                charged = any(rep.get('charge', '0') != '0'
                              for rep in f['gauge_representations'].values())
                f, _ = real_scalar(f, result['gauge_factors'], original['reality'],
                                   orient=not charged)
            except (ValueError,KeyError,TypeError) as error:
                raise IncompleteContent(str(error)) from error
        elif original['reality'] == 'real_module':
            raise IncompleteContent('real_module is a scalar counting unit, not a fermion convention')
        fields.append(f)
    result.update(schema_version=SCHEMA,matter=fields)
    return result


def orient_charge_columns(spec):
    """Make the first largest-magnitude charge positive in each primitive column."""
    flipped = set()
    for factor in spec['gauge_factors']:
        if factor['family'] != 'U1':
            continue
        key = factor['id']
        column = [row['gauge_representations'][key] for row in spec['matter']]
        charges = [int(rep['charge']) for rep in column]
        if max(charges, key=abs, default=0) < 0:
            for rep, charge in zip(column, charges):
                rep['charge'] = str(-charge)
            flipped.add(key)
    return flipped


@memoized_specification(maxsize=8192)
def normalize_spec(spec):
    normalized = normalize_components(spec)
    orient_charge_columns(normalized)
    return normalized


def _canonicalize_with_trace(spec, observer=None, *, symmetry_tags=None):
    return _canonicalize_components(normalize_components(spec), observer, symmetry_tags=symmetry_tags)


def _canonicalize_components(spec, observer=None, *, symmetry_tags=None):
    factors, fields = spec['gauge_factors'], spec['matter']
    # Historical fingerprints and witness row positions use this orientation.
    for field in fields:
        if field['reality'] == 'real_module':
            field['gauge_representations'] = orient_reps(field['gauge_representations'], factors)
    groups = defaultdict(list)
    for a in factors: groups[(a['family'],a['rank'])].append(a)
    groups = [groups[k] for k in sorted(groups,key=lambda k:(k[0]=='U1',k[0],-k[1]))]
    bound = 2 ** sum(a['family']=='U1' for a in factors)
    for group in groups: bound *= factorial(len(group))
    plans = None
    sign_domains = None
    # Existing small orbits retain their exact exhaustive representation. For
    # larger ones, remove only actions proved to fix the entire inventory and,
    # during a provenance trace, all its assumption marks as well.
    if (bound > LEGACY_EXHAUSTIVE_CHOICES and len(factors) <= 16 and len(fields) <= 256
            and (observer is None or symmetry_tags is not None)):
        from .factor_orbits import stabilizer_plan, representative_orders
        plans, sign_domains, bound = stabilizer_plan(factors,fields,groups,symmetry_tags)
    def encode(value):
        return json.dumps(value, sort_keys=True, separators=(',', ':'))

    # Encode each possible representation and the invariant row fields once.
    # Scalar orientation still uses the first nonzero Abelian charge, or the
    # first differing Dynkin weight when all the charges vanish.
    columns = {factor['id']: i for i, factor in enumerate(factors)}
    abelian_columns = {i for i, factor in enumerate(factors) if factor['family'] == 'U1'}
    field_data = []
    for field in fields:
        reps = field['gauge_representations']
        row_tail = ',' + encode({'lorentz': field['lorentz'], 'reality': field['reality']})[1:]
        direct = tuple(encode(reps[a['id']]) for a in factors)
        charges = {i: int(reps[factors[i]['id']]['charge']) for i in abelian_columns}
        charge_signs = {i: 1 if q > 0 else -1 for i, q in charges.items() if q}
        scalar = field['reality'] == 'real_module'
        if scalar:
            dual_reps = conjugate_reps(reps, factors)
            conjugated = tuple(encode(dual_reps[a['id']]) for a in factors)
            dual_comparison = {i: reps[a['id']]['dynkin'] < dual_reps[a['id']]['dynkin']
                               for i, a in enumerate(factors)
                               if i not in abelian_columns and direct[i] != conjugated[i]}
        else:
            # A generator sign change reverses only its Abelian charge.
            conjugated = tuple(encode({'charge': str(-charges[i])}) if i in charges else token
                               for i, token in enumerate(direct))
            dual_comparison = {}
        field_data.append((direct, conjugated, charge_signs, dual_comparison,
                           scalar, row_tail, field['copies']))
    gauge_json = encode([{k: a[k] for k in ('family', 'rank')} for group in groups for a in group])
    payload_start = '{"gauge_factors":' + gauge_json + ',"matter":['
    payload_end = '],"schema_version":' + encode(SCHEMA) + '}'
    simple_count = len(factors) - len(abelian_columns)

    def actions():
        if bound > MAX_CANONICAL_CHOICES:
            from .factor_canonical_search import bounded_actions
            grouped_columns = [tuple(columns[factor['id']] for factor in group) for group in groups]
            yield from bounded_actions(field_data, grouped_columns, abelian_columns,
                                       MAX_CANONICAL_CHOICES)
            return
        orderings = ([representative_orders(plan) for plan in plans] if plans is not None
                     else [permutations(group) for group in groups])
        for choices in product(*orderings):
            order = [factor for group in choices for factor in group]
            ordered_columns = tuple(columns[factor['id']] for factor in order)
            abelian = order[simple_count:]
            domains = ([sign_domains[a['id']] for a in abelian] if sign_domains is not None
                       else [(-1, 1)] * len(abelian))
            for signs in product(*domains):
                flipped = {i for i, sign in zip(ordered_columns[simple_count:], signs) if sign < 0}
                yield ordered_columns, flipped

    best = None
    for ordered_columns, flipped in actions():
        order = [factors[i] for i in ordered_columns]
        ordered_abelian = ordered_columns[simple_count:]
        ordered_simple = ordered_columns[:simple_count]
        merged = defaultdict(int)
        row_keys = []
        for direct, conjugated, charges, comparisons, scalar, tail, copies in field_data:
            dual = False
            if scalar:
                if charges:
                    i = next(i for i in ordered_abelian if i in charges)
                    dual = (charges[i] < 0) != (i in flipped)
                else:
                    dual = next((comparisons[i] for i in ordered_simple if i in comparisons), False)
            same, opposite = (conjugated, direct) if dual else (direct, conjugated)
            reps = (opposite[i] if i in flipped else same[i] for i in ordered_columns)
            row_key = '{"gauge":[' + ','.join(reps) + ']' + tail
            merged[row_key] += copies
            row_keys.append(row_key)
        sorted_keys = sorted(merged)
        rows = ','.join('{"copies":' + str(merged[key]) + ',' + key[1:] for key in sorted_keys)
        payload = payload_start + rows + payload_end
        if observer is not None:
            observer(payload, order, fields, row_keys, sorted_keys)
        if best is None or payload < best:
            best = payload
    return {'fingerprint':sha256(best.encode()).hexdigest(),'canonical_json':best}


@memoized_specification(maxsize=8192)
def _canonicalize_normalized(spec):
    return _canonicalize_components(spec)


def canonicalize(spec):
    # Opposite units or signs use the same numerical input and cached identity.
    return _canonicalize_normalized(normalize_spec(spec))
