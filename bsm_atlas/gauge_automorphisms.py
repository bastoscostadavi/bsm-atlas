"""Finite Dynkin-diagram automorphisms acting on complete gauge inventories.

The existing fingerprints bind coordinate-specific evidence.  This additional
orbit comparison reconciles equivalent coordinate conventions without replacing
those fingerprints or changing the representative used for presentation.
"""
from copy import deepcopy
from functools import lru_cache
from itertools import permutations, product
from math import prod
from collections import defaultdict
from fractions import Fraction
import json

from .catalogue_identity import IncompleteContent
from .json_memo import memoized_specification

MAX_ORBIT_CHOICES = 65536


@lru_cache(maxsize=None)
def diagram_automorphisms(family, rank):
    """Node permutations in the same Bourbaki order as scalar_conventions.cartan."""
    identity = tuple(range(rank))
    actions = [identity]
    if family == 'A' and rank >= 2:
        actions.append(identity[::-1])
    elif family == 'D' and rank == 4:
        # The trivalent node is 1; the three outer nodes are 0, 2, 3.
        for outer in permutations((0, 2, 3)):
            action = list(identity)
            for node, image in zip((0, 2, 3), outer):
                action[node] = image
            actions.append(tuple(action))
    elif family == 'D' and rank >= 5:
        actions.append((*identity[:-2], rank - 1, rank - 2))
    elif (family, rank) == ('E', 6):
        actions.append((5, 1, 4, 3, 2, 0))
    return tuple(sorted(set(actions)))


def specifications(spec):
    """Yield each active simultaneous node action, including the original.

    A node relabelling is applied to every matter row of one factor together.
    Inactive actions are pruned only when they fix every row's exact weight.
    Abelian charges, Lorentz representations, multiplicities and domains stay
    unchanged.  Existing identity calculation handles scalar reorientation.
    """
    factors = [a for a in spec['gauge_factors'] if a['family'] != 'U1']
    domains = []
    for factor in factors:
        weights = [tuple(f['gauge_representations'][factor['id']]['dynkin'])
                   for f in spec['matter']]
        images = {}
        for action in diagram_automorphisms(factor['family'], factor['rank']):
            signature = tuple(tuple(weight[i] for i in action) for weight in weights)
            images.setdefault(signature, action)
        domains.append(tuple(images.values()))
    if prod(map(len, domains)) > MAX_ORBIT_CHOICES:
        raise IncompleteContent('Dynkin-automorphism search exceeds safe bound; reconcile manually')
    for actions in product(*domains):
        result = deepcopy(spec)
        for factor, action in zip(factors, actions):
            for row in result['matter']:
                rep = row['gauge_representations'][factor['id']]
                rep['dynkin'] = [rep['dynkin'][i] for i in action]
        yield result


@memoized_specification(maxsize=16384)
def orbit_identity(spec):
    """A deterministic equivalence key; never a replacement evidence binding."""
    from .catalogue import identity
    best = None
    for variant in specifications(spec):
        candidate = identity(variant)
        if best is None or candidate['canonical_json'] < best['canonical_json']:
            best = candidate
    return {'fingerprint': best['fingerprint'], 'canonical_json': best['canonical_json']}


def matching_specification(spec, fingerprint):
    """Find an explicit global node action with the requested existing identity."""
    from .catalogue import identity
    for variant in specifications(spec):
        if identity(variant)['fingerprint'] == fingerprint:
            return variant
    raise IncompleteContent('Inventories are not related by a supported gauge automorphism')


def rebind_reference(reference, source, target):
    """Transport exact evidence coordinates along a proved gauge relabelling.

    Partial assumed multiplicities are split into identical source rows before
    using the ordinary provenance tracer.  No assumption is dropped or added.
    """
    import json
    from .catalogue import identity
    from .completion_provenance import empty, from_specification, validate_assumptions
    result = deepcopy(reference)
    old, new = identity(source), identity(target)
    if old['fingerprint'] == new['fingerprint']:
        return result
    image = matching_specification(source, new['fingerprint'])
    if result.get('parameter_names'):
        forward = identity(image)['parameter_renaming']
        backward = {v:k for k,v in new['parameter_renaming'].items()}
        result['parameter_names'] = {k:backward[forward[v]]
                                     for k,v in result['parameter_names'].items()}
    witness = result.get('inventory_witness')
    if witness is not None:
        if witness['fingerprint'] != old['fingerprint']:
            raise IncompleteContent('Source witness does not bind the original inventory')
        witness['fingerprint'] = new['fingerprint']
    parts = result.get('assumed_parts')
    if parts is None:
        return result
    validate_assumptions(reference, source, old['fingerprint'])
    if not any(parts[k] for k in ('gauge_factors','matter','representations')):
        result['assumed_parts'] = empty(new['fingerprint'])
        return result
    canonical = json.loads(old['canonical_json'])
    factors = [{**a,'id':'factor'+str(i)} for i,a in enumerate(canonical['gauge_factors'])]
    spec = {'schema_version':canonical['schema_version'],'inventory_complete':True,
            'gauge_factors':factors,'matter':[]}
    if spec['schema_version'] == 'field-content-3':
        spec.update(parameters=canonical['parameters'],constraints=canonical['constraints'])
    whole = {r['row']:r['copies'] for r in parts['matter']}
    cells = {(r['row'],r['factor']):r['copies'] for r in parts['representations']}
    marks = {'coordinates':'specification',
             'gauge_factors':[factors[i]['id'] for i in parts['gauge_factors']],
             'matter':[],'representations':[]}
    for i,row in enumerate(canonical['matter']):
        w = whole.get(i,0)
        cuts = sorted({0,w,row['copies']} | {w+n for (r,_),n in cells.items() if r==i})
        for left,right in zip(cuts,cuts[1:]):
            n = len(spec['matter'])
            field = {k:deepcopy(row[k]) for k in ('lorentz','reality')}
            field.update(copies=right-left,gauge_representations={a['id']:deepcopy(rep)
                         for a,rep in zip(factors,row['gauge'])})
            spec['matter'].append(field)
            if right <= w:
                marks['matter'].append(n)
            else:
                marks['representations'].extend({'row':n,'factor':factors[f]['id']}
                    for (r,f),count in cells.items() if r==i and right <= w+count)
    image = matching_specification(spec, new['fingerprint'])
    result['assumed_parts'] = from_specification(image,marks)
    validate_assumptions(result,target,new['fingerprint'])
    return result


def find_equivalent(spec, fingerprints):
    """Reuse an existing coordinate representative when any orbit image matches."""
    from .catalogue import identity
    for image in specifications(spec):
        existing = fingerprints.get(identity(image)['fingerprint'])
        if existing is not None:
            return existing
    return None


def screening_key(spec):
    """Cheap necessary invariant for normalized entries, never a merge proof.

    Forget relative node orientations and factor incidence. Numerical charges
    retain their absolute primitive values; symbolic charge expressions are
    omitted to permit parameter renaming. Only buckets with two or more entries
    need the exact orbit calculation. Copies of identical coarse rows aggregate.
    """
    rows = defaultdict(int)
    for field in spec['matter']:
        reps = []
        for factor in spec['gauge_factors']:
            rep = field['gauge_representations'][factor['id']]
            if factor['family'] == 'U1':
                value = (str(abs(Fraction(rep['charge'])))
                         if spec['schema_version']=='field-content-2' else 'symbolic')
            else:
                weight = rep['dynkin']
                value = min(tuple(weight[i] for i in action) for action in
                            diagram_automorphisms(factor['family'],factor['rank']))
            reps.append((factor['family'],factor['rank'],value))
        key = json.dumps([field['lorentz'],field['reality'],sorted(reps)],sort_keys=True)
        rows[key] += field['copies']
    return spec['schema_version'],tuple(sorted(rows.items()))
