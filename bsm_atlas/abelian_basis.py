"""Exact comparison of normalized charge inventories under a common GL(k,Q).

The numerical coefficient vectors of every charge monomial transform by the
same matrix. Their weighted Gram form gives basis-independent inner products
on their span. These prune the search for images of a spanning set; a match
always requires equality of the complete transformed inventory and constraints.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import json

from .charge_expressions import parse_charge, parse_constraints
from .entry_validation import IncompleteContent, primitive_charge_scale
from .gauge_automorphisms import diagram_automorphisms
from .scalar_conventions import dual_weight, is_scalar


MAX_SEARCH = 65536


def _pivots(matrix):
    """Column pivots of the row span, including for an empty matrix."""
    echelon = {}
    for row in matrix:
        v = list(row)
        for i in sorted(echelon):
            if v[i]:
                scale = v[i]
                v = [x - scale * y for x, y in zip(v, echelon[i])]
        pivot = next((i for i, x in enumerate(v) if x), None)
        if pivot is not None:
            scale = Fraction(1, v[pivot])
            echelon[pivot] = tuple(x * scale for x in v)
    return tuple(sorted(echelon))


def _inverse(square):
    size = len(square)
    rows = [list(row) + [int(i == j) for j in range(size)] for i, row in enumerate(square)]
    for i in range(size):
        pivot = next(j for j in range(i, size) if rows[j][i])
        rows[i], rows[pivot] = rows[pivot], rows[i]
        scale = Fraction(1, rows[i][i])
        rows[i] = [x * scale for x in rows[i]]
        for j, row in enumerate(rows):
            if j != i and row[i]:
                rows[j] = [x - row[i] * y for x, y in zip(row, rows[i])]
    return [row[size:] for row in rows]


def _apply(v, matrix):
    return tuple(sum(x * y for x, y in zip(v, column)) for column in zip(*matrix))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _extend(basis, size):
    # Standard units off the pivot columns complement the entire active span.
    pivots = set(_pivots(basis))
    return list(basis) + [tuple(int(i == j) for j in range(size))
                          for i in range(size) if i not in pivots]


@dataclass(frozen=True)
class ChargePresentation:
    source_factors: tuple
    transform: tuple

    def apply(self, charges):
        return [str(charge) for charge in _apply(tuple(map(Fraction, charges)), self.transform)]

    def metadata(self):
        return {'sourceFactors': list(self.source_factors),
                'transform': [[str(value) for value in row] for row in self.transform]}


def charge_presentation(spec):
    """The primitive, signed transpose of rational RREF for ordered matter rows."""
    factors = tuple(factor['id'] for factor in spec['gauge_factors'] if factor['family'] == 'U1')
    charges = [tuple(Fraction(row['gauge_representations'][key]['charge']) for key in factors)
               for row in spec['matter']]
    # The pivot columns of Q^T select the first independent matter rows.
    # Sending those rows to the standard units gives RREF(Q^T)^T. Complete
    # their frame to preserve all generators, including neutral directions.
    pivot_rows = [charges[i] for i in _pivots(zip(*charges))]
    change = _inverse(_extend(pivot_rows, len(factors)))
    reduced = [_apply(row, change) for row in charges]
    scales = []
    for column in zip(*reduced):
        leading = max(column, key=abs)
        scale = primitive_charge_scale(column) or 1
        scales.append(-scale if leading < 0 else scale)
    if not charges:
        scales = [1] * len(factors)
    transform = tuple(tuple(value * scale for value, scale in zip(row, scales))
                      for row in change)
    return ChargePresentation(factors, transform)


def _coarse_weight(factor, weight):
    family, rank = factor[:2]
    return family, rank, min(tuple(weight[i] for i in perm)
                             for perm in diagram_automorphisms(family, rank))


def _charge_terms(row, factors, names):
    reps = row['gauge_representations']
    if not names:
        v = tuple(Fraction(reps[key]['charge']) for key in factors)
        return (((), v),) if any(v) else ()
    by_power = defaultdict(lambda: [0] * len(factors))
    for i, key in enumerate(factors):
        for power, coefficient in parse_charge(reps[key]['charge'], names).terms.items():
            by_power[power][i] = coefficient
    return tuple(sorted((p, tuple(v)) for p, v in by_power.items()))


@dataclass
class _Inventory:
    factors: tuple
    simple: tuple
    names: tuple
    constraints: frozenset
    rows: Counter
    # For every coefficient vector, retain its coordinates in independent
    # columns and its metric-dual coordinates for exact mixed inner products.
    coords: dict
    duals: dict
    norms: dict
    rank: int
    key: tuple


def _encoded(spec):
    return json.dumps(spec, sort_keys=True, separators=(',', ':'))


@lru_cache(maxsize=4096)
def _read(encoded):
    spec = json.loads(encoded)
    factors = tuple(a['id'] for a in spec['gauge_factors'] if a['family'] == 'U1')
    simple = tuple((a['family'], a['rank'], a['id']) for a in spec['gauge_factors']
                   if a['family'] != 'U1')
    names = tuple(sorted(spec.get('parameters', {})))
    constraints = frozenset((tuple(sorted(a.terms.items())), op, tuple(sorted(b.terms.items())))
                            for a, op, b, _ in parse_constraints(spec.get('constraints', []), names))
    rows = Counter()
    vector_counts = Counter()
    for row in spec['matter']:
        lorentz = row['lorentz']
        label = (lorentz['dimension'], lorentz['scheme'], tuple(map(tuple, lorentz['irreps'])), row['reality'])
        weights = tuple(tuple(row['gauge_representations'][key]['dynkin']) for _, _, key in simple)
        terms = _charge_terms(row, factors, names)
        orientations = [(weights, terms)]
        if is_scalar(lorentz):
            # A scalar and its complete dual specify one real gauge module.
            # Duplicating self-dual rows as well makes this encoding injective
            # for multisets of conjugation-orbits without choosing an orientation.
            dual = tuple(dual_weight(family, weight) for (family, _, _), weight in zip(simple, weights))
            orientations.append((dual, tuple((p, tuple(-x for x in v)) for p, v in terms)))
        for w, t in orientations:
            rows[label, w, t] += row['copies']
            for _, v in t:
                vector_counts[v] += row['copies']
    pivots = _pivots(vector_counts)
    coords = {v: tuple(v[i] for i in pivots) for v in vector_counts}
    # Restriction to pivot columns is injective on the row span. In any
    # coordinates there, G = sum_v n_v v^T v is positive definite, and
    # v G^-1 w^T is unchanged by an invertible common coordinate change.
    gram = [[sum(n*v[i]*v[j] for v, n in vector_counts.items())
             for j in pivots] for i in pivots]
    inv = _inverse(gram)
    duals = {v: _apply(x, inv) for v, x in coords.items()}
    norms = {v: _dot(x, duals[v]) for v, x in coords.items()}
    screen = Counter()
    for (label, weights, terms), count in rows.items():
        coarse = tuple(sorted(_coarse_weight(f, w) for f, w in zip(simple, weights)))
        support = tuple(sorted((tuple(sorted(p)), norms[v]) for p, v in terms))
        screen[label, coarse, support] += count
    key = (spec['schema_version'], len(factors), tuple(sorted(f[:2] for f in simple)),
           len(names), len(pivots), tuple(sorted(screen.items())))
    return _Inventory(factors, simple, names, constraints, rows, coords, duals, norms, len(pivots), key)


def screening_key(spec):
    """Necessary invariant on validated, normalized spectra; equal keys do not prove identity."""
    return _read(_encoded(spec)).key


def _simple_maps(src, dst, tick):
    """Maps into target-factor order, acting simultaneously on every source weight."""
    seen = [tuple(sorted({w[i] for _, w, _ in src.rows})) for i in range(len(src.simple))]
    target_seen = [tuple(sorted({w[i] for _, w, _ in dst.rows})) for i in range(len(dst.simple))]
    options = []
    for target, expected in zip(dst.simple, target_seen):
        choices = []
        for i, f in enumerate(src.simple):
            if f[:2] != target[:2]:
                continue
            visited = set()
            for action in diagram_automorphisms(*f[:2]):
                image = tuple(tuple(w[j] for j in action) for w in seen[i])
                if image not in visited and tuple(sorted(image)) == expected:
                    choices.append((i, action))
                visited.add(image)
        options.append(choices)

    def visit(order, used):
        if len(order) == len(options):
            yield tuple(order)
            return
        for i, action in options[len(order)]:
            if i not in used:
                tick()
                yield from visit(order + [(i, action)], used | {i})
    yield from visit([], set())


def _roles(inv, rows):
    """Necessary parameter roles invariant under Abelian mixing."""
    profiles = [Counter() for _ in inv.names]
    for (label, weights, terms), count in rows.items():
        for powers, vector in terms:
            for i, exponent in enumerate(powers):
                if exponent:
                    profiles[i][label, weights, tuple(sorted(powers)), exponent, inv.norms[vector]] += count
    # Constraints do not carry a gauge coordinate. Their exact integer
    # coefficients and the sides of each comparison survive every allowed map.
    for left, op, right in inv.constraints:
        shape = tuple(tuple(sorted((tuple(sorted(p)), c) for p, c in side)) for side in (left, right))
        for side_index, side in enumerate((left, right)):
            for powers, coefficient in side:
                for i, exponent in enumerate(powers):
                    if exponent:
                        profiles[i]['constraint', op, shape, side_index, tuple(sorted(powers)),
                                    coefficient, exponent] += 1
    return [frozenset(p.items()) for p in profiles]


def _parameter_maps(left_roles, right_roles, prerequisites, tick):
    # Yield source indices in target order; a rename is positional, not a
    # polynomial change of variables. Do not materialize symmetric permutations.
    if Counter(left_roles) != Counter(right_roles):
        return
    def visit(order):
        if len(order) == len(right_roles):
            yield tuple(order)
            return
        for i, role in enumerate(left_roles):
            if (role == right_roles[len(order)] and i not in order
                    and (i not in prerequisites or prerequisites[i] in order)):
                tick()
                yield from visit(order + [i])
    yield from visit([])


def _rename(terms, perm):
    return tuple(sorted((tuple(p[i] for i in perm), value) for p, value in terms))


def _parameter_prerequisites(inv):
    """Use one order among parameters whose exact transposition fixes the source."""
    roles = _roles(inv, inv.rows)
    prerequisites = {}
    for i, role in enumerate(roles):
        for j in range(i - 1, -1, -1):
            if roles[j] != role:
                continue
            swap = list(range(len(roles)))
            swap[i], swap[j] = swap[j], swap[i]
            if any((_rename(a, swap), op, _rename(b, swap)) not in inv.constraints
                   for a, op, b in inv.constraints):
                continue
            if any(inv.rows[label, weights, _rename(terms, swap)] != count
                   for (label, weights, terms), count in inv.rows.items()):
                continue
            # Proven transpositions in one block generate every ordering of it.
            # Reordering these names leaves all later row/constraint checks equal.
            prerequisites[i] = j
            break
    return prerequisites


def _vector_roles(rows, norms):
    roles = defaultdict(Counter)
    for (label, weights, terms), count in rows.items():
        pattern = tuple((p, norms[v]) for p, v in terms)
        for p, v in terms:
            roles[v][label, weights, pattern, p] += count
    return {v: frozenset(counts.items()) for v, counts in roles.items()}


def _matrix(src, dst, rows, target_roles, tick):
    source_roles = _vector_roles(rows, src.norms)
    if Counter(source_roles.values()) != Counter(target_roles.values()):
        return None
    options = defaultdict(list)
    for v, role in target_roles.items():
        options[role].append(v)
    anchors = []
    domains = []
    for v in sorted(source_roles, key=lambda v: (len(options[source_roles[v]]), v)):
        if len(_pivots(anchors + [v])) > len(anchors):
            anchors.append(v)
            domains.append(options[source_roles[v]])
        if len(anchors) == src.rank:
            break
    size = len(src.factors)
    inverse = _inverse(_extend(anchors, size))
    products = [[_dot(src.coords[v], src.duals[w]) for w in anchors[:i]]
                for i, v in enumerate(anchors)]

    def visit(images):
        i = len(images)
        if i < len(anchors):
            for v in domains[i]:
                tick()
                if all(_dot(dst.coords[v], dst.duals[w]) == x for w, x in zip(images, products[i])):
                    found = visit(images + [v])
                    if found is not None:
                        return found
            return None
        # Norms agree by the vector roles and off-diagonal inner products
        # agree by the recursion. Thus these images are linearly independent.
        # Extend both bases to include spectator gauge directions and solve
        # X A = Y over the rationals. Every admissible action on the charged
        # span has such an invertible extension.
        extended = _extend(images, size)
        transform = tuple(_apply(row, extended) for row in inverse)
        images_by_vector = {v: _apply(v, transform) for v in source_roles}
        transformed = {(label, weights, tuple((p, images_by_vector[v]) for p, v in terms)): count
                       for (label, weights, terms), count in rows.items()}
        if transformed == dst.rows:
            return transform
        return None
    return visit([])


def match(source_spec, target_spec):
    """Return a JSON certificate for normalized spectra, or None for a proved nonmatch.

    The certificate maps source to target via q_target = q_source @ matrix.
    Factor lists order the matrix axes. The caller compares spacetime/multiplet
    information outside the component specification separately. An exhausted
    search raises IncompleteContent rather than returning a false nonmatch.
    """
    return deepcopy(_match(_encoded(source_spec), _encoded(target_spec)))


@lru_cache(maxsize=256)
def _match(source, target):
    src = _read(source)
    dst = _read(target)
    if len(src.factors) < 2 or src.key != dst.key:
        return None
    work = 0
    def tick():
        nonlocal work
        work += 1
        if work > MAX_SEARCH:
            raise IncompleteContent('Abelian basis comparison exceeds the exact search bound; reconcile manually')

    prerequisites = _parameter_prerequisites(src)
    target_roles = _roles(dst, dst.rows)
    vector_roles = _vector_roles(dst.rows, dst.norms)
    for factors in _simple_maps(src, dst, tick):
        rows = {(label, tuple(tuple(weights[i][j] for j in action) for i, action in factors), terms): n
                for (label, weights, terms), n in src.rows.items()}
        for perm in _parameter_maps(_roles(src, rows), target_roles, prerequisites, tick):
            tick()
            constraints = frozenset((_rename(a, perm), op, _rename(b, perm)) for a, op, b in src.constraints)
            if constraints != dst.constraints:
                continue
            renamed = {(label, weights, _rename(terms, perm)): n for (label, weights, terms), n in rows.items()}
            transform = _matrix(src, dst, renamed, vector_roles, tick)
            if transform is not None:
                return {'source_factors': list(src.factors), 'target_factors': list(dst.factors),
                        'matrix': [list(map(str, row)) for row in transform],
                        'parameter_map': {src.names[i]: name for i, name in zip(perm, dst.names)},
                        'simple_factors': {src.simple[i][2]: {'target': f[2], 'nodes': list(action)}
                                           for (i, action), f in zip(factors, dst.simple)}}
    return None
