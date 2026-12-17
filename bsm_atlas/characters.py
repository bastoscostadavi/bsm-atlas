"""Bounded exact characters and singlet multiplicities for parameter counting.

Weights use Dynkin coordinates. Freudenthal recursion reconstructs irrep
multiplicities; the Weyl denominator projects a character onto its singlets.
Limits are operation counts, so incomplete results are reproducible.
"""
from collections import deque
from functools import lru_cache
from itertools import combinations, combinations_with_replacement, product

from .field_conventions import weyl_dimension
from .lie_indices import inner, weight_metric
from .scalar_conventions import cartan

MAX_WEIGHTS = 2048
MAX_CHARACTER = 20000
MAX_OPERATIONS = 300000
MAX_WEYL = 4096


class CountingLimit(ValueError):
    pass


@lru_cache(maxsize=128)
def positive_roots(family, rank):
    if family == 'A':
        basis = [tuple(int(i == p) - int(i + 1 == p) for i in range(rank)) for p in range(rank + 1)]
        return tuple(tuple(x - y for x, y in zip(a, b)) for a, b in combinations(basis, 2))
    a = cartan(family, rank)
    pending = [tuple(int(i == j) for j in range(rank)) for i in range(rank)]
    roots = set(pending)
    while pending:
        root = pending.pop()
        for i in range(rank):
            pairing = sum(root[j] * a[j][i] for j in range(rank))
            reflected = root[:i] + (root[i] - pairing,) + root[i + 1:]
            if reflected not in roots:
                roots.add(reflected)
                pending.append(reflected)
    return tuple(tuple(sum(root[j] * a[j][i] for j in range(rank)) for i in range(rank))
                 for root in roots if all(x >= 0 for x in root))


def type_a_character(labels, dimension, weight_limit=MAX_WEIGHTS):
    """Fast weights of exterior powers, end-node symmetric powers and the adjoint."""
    rank = len(labels)
    support = [index for index, value in enumerate(labels) if value]
    if not support:
        return ((labels, 1),)
    if rank > 1 and support == [0, rank - 1] and labels[0] == labels[-1] == 1:
        if dimension - rank + 1 > weight_limit:
            raise CountingLimit('Irrep weight count exceeds the exact character budget.')
        roots = positive_roots('A', rank)
        return (((0,) * rank, rank),
                *((root, 1) for root in roots),
                *((tuple(-x for x in root), 1) for root in roots))
    if len(support) != 1:
        return None
    index = support[0]
    power = labels[index]
    if power == 2 and rank >= 3 and index in (1, rank - 2):
        if dimension > 2 * weight_limit:
            raise CountingLimit('Two-column type A representation exceeds the exact character budget.')
        # Sym²(∧² V) = V(2λ₂) ⊕ ∧⁴ V. Four distinct
        # indices occur in three pairings before the subtraction.
        indices = range(rank + 1)
        sign = 1 if index == 1 else -1
        weights = [(group, 2) for group in combinations(indices, 4)]
        weights.extend(((i, i, j, j), 1) for i, j in combinations(indices, 2))
        weights.extend(((i, i, j, k), 1) for i in indices
                       for j, k in combinations((j for j in indices if j != i), 2))
        if len(weights) > weight_limit:
            raise CountingLimit('Irrep weight count exceeds the exact character budget.')
        return tuple((type_a_weight(group, rank, sign), mult) for group, mult in weights)
    if power == 1:
        degree = min(index + 1, rank - index)
        sign = 1 if degree == index + 1 else -1
        groups = combinations(range(rank + 1), degree)
    elif index in (0, rank - 1):
        sign = 1 if index == 0 else -1
        groups = combinations_with_replacement(range(rank + 1), power)
    else:
        return None
    if dimension > weight_limit:
        raise CountingLimit('Irrep weight count exceeds the exact character budget.')
    return tuple((type_a_weight(group, rank, sign), 1) for group in groups)


def type_a_weight(indices, rank, sign):
    counts = [0] * (rank + 1)
    for index in indices:
        counts[index] += sign
    return tuple(a - b for a, b in zip(counts, counts[1:]))


@lru_cache(maxsize=8192)
def irrep_character(family, labels, *, factorized=False):
    rank = len(labels)
    dimension = weyl_dimension(family, labels)
    if family == 'A' and (dimension <= 4096 or factorized):
        # Only the direct single-factor decompositions can use large weight
        # lists. The product-character path keeps its original storage budget.
        weight_limit = 16384 if factorized else MAX_WEIGHTS
        fast = type_a_character(labels, dimension, weight_limit)
        if fast is not None:
            if sum(mult for _, mult in fast) != dimension:
                raise ArithmeticError('Type A character dimension mismatch')
            return fast
    if dimension > 4096:
        raise CountingLimit('Irrep dimension exceeds the exact character budget.')
    a = cartan(family, rank)
    # Saturate downward simple-root strings. Depth orders Freudenthal's
    # recursion; duplicate routes must give the same depth.
    depths = {labels: 0}
    pending = deque([labels])
    while pending:
        weight = pending.popleft()
        for i in range(rank):
            for k in range(1, max(0, weight[i]) + 1):
                lower = tuple(x - k * y for x, y in zip(weight, a[i]))
                if lower not in depths:
                    depths[lower] = depths[weight] + k
                    pending.append(lower)
                    if len(depths) > MAX_WEIGHTS:
                        raise CountingLimit('Irrep weight count exceeds the exact character budget.')
    metric = weight_metric(family, rank)
    shifted = tuple(x + 1 for x in labels)
    top_norm = inner(shifted, shifted, metric)
    roots = positive_roots(family, rank)
    multiplicities = {labels: 1}
    for weight in sorted(depths, key=depths.get)[1:]:
        numerator = 0
        for root in roots:
            upper = tuple(x + y for x, y in zip(weight, root))
            while upper in depths:
                numerator += inner(upper, root, metric) * multiplicities.get(upper, 0)
                upper = tuple(x + y for x, y in zip(upper, root))
        shifted = tuple(x + 1 for x in weight)
        value = 2 * numerator / (top_norm - inner(shifted, shifted, metric))
        if value.denominator != 1 or value <= 0:
            raise ArithmeticError('Invalid Freudenthal multiplicity')
        multiplicities[weight] = int(value)
    if sum(multiplicities.values()) != dimension:
        raise ArithmeticError('Character dimension mismatch')
    return tuple(multiplicities.items())


@lru_cache(maxsize=128)
def denominator(family, rank):
    a = cartan(family, rank)
    rho = (1,) * rank
    signs = {rho: 1}
    pending = [rho]
    while pending:
        weight = pending.pop()
        for i in range(rank):
            reflected = tuple(x - weight[i] * y for x, y in zip(weight, a[i]))
            if reflected not in signs:
                signs[reflected] = -signs[weight]
                pending.append(reflected)
                if len(signs) > MAX_WEYL:
                    raise CountingLimit('Weyl group exceeds the exact singlet-projection budget.')
    return tuple((tuple(x - y for x, y in zip(rho, weight)), sign)
                 for weight, sign in signs.items())


def packed_product(left, right):
    """Convolve finite supports in integer coordinates without radix carry."""
    left_bounds = [(min(column), max(column)) for column in zip(*left)]
    right_bounds = [(min(column), max(column)) for column in zip(*right)]
    lower = tuple(a + b for (a, _), (b, _) in zip(left_bounds, right_bounds))
    widths = [(b - a + d - c).bit_length() for (a, b), (c, d) in zip(left_bounds, right_bounds)]
    if sum(widths) > 256:
        return None
    shifts = []
    offset = 0
    for width in widths:
        shifts.append(offset)
        offset += width

    def encode(character, bounds):
        return [(sum((value - minimum) << shift
                     for value, (minimum, _), shift in zip(weight, bounds, shifts)), copies)
                for weight, copies in character.items()]

    product = {}
    encoded_right = encode(right, right_bounds)
    for p, x in encode(left, left_bounds):
        for q, y in encoded_right:
            key = p + q
            product[key] = product.get(key, 0) + x * y
    masks = [(1 << width) - 1 for width in widths]
    return {tuple(((key >> shift) & mask) + low for shift, mask, low in zip(shifts, masks, lower)): value
            for key, value in product.items() if value}


class Algebra:
    def __init__(self, factors):
        self.factors = factors
        self.zero = (0,) * sum(a['rank'] for a in factors)
        self.operations = 0
        terms = [((), 1)]
        for a in factors:
            block = (((0,), 1),) if a['family'] == 'U1' else denominator(a['family'], a['rank'])
            if len(terms) * len(block) > MAX_WEYL:
                raise CountingLimit('Product Weyl group exceeds the exact singlet-projection budget.')
            terms = [(x + y, s * t) for (x, s), (y, t) in product(terms, block)]
        self.projection = terms

    def representation(self, reps):
        terms = [((), 1)]
        for a in self.factors:
            rep = reps[a['id']]
            block = (((int(rep['charge']),), 1),) if a['family'] == 'U1' else irrep_character(a['family'], tuple(rep['dynkin']))
            if len(terms) * len(block) > MAX_WEIGHTS:
                raise CountingLimit('Product representation exceeds the exact character budget.')
            terms = [(x + y, s * t) for (x, s), (y, t) in product(terms, block)]
        return dict(terms)

    def multiply(self, left, right):
        self.operations += len(left) * len(right)
        if self.operations > MAX_OPERATIONS:
            raise CountingLimit('Character multiplication exceeds the exact operation budget.')
        result = packed_product(left, right) if len(left) * len(right) >= 4096 else None
        if result is None:
            result = {}
            for p, x in left.items():
                for q, y in right.items():
                    key = tuple(a + b for a, b in zip(p, q))
                    result[key] = result.get(key, 0) + x * y
            result = {key: value for key, value in result.items() if value}
        if len(result) > MAX_CHARACTER:
            raise CountingLimit('Character exceeds the exact storage budget.')
        return result

    def symmetric(self, character, degree):
        result = [{self.zero: 1}]
        for n in range(1, degree + 1):
            total = {}
            for k in range(1, n + 1):
                adams = {tuple(k * x for x in weight): mult for weight, mult in character.items()}
                for weight, value in self.multiply(adams, result[n - k]).items():
                    total[weight] = total.get(weight, 0) + value
            if any(value % n for value in total.values()):
                raise ArithmeticError('Nonintegral symmetric-power character')
            result.append({w: value // n for w, value in total.items() if value})
        return result

    def singlets(self, character):
        value = sum(sign * character.get(weight, 0) for weight, sign in self.projection)
        if value < 0:
            raise ArithmeticError('Negative singlet multiplicity')
        return value
