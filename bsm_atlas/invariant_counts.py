"""Exact degree-four invariant counts in a factorized gauge character ring."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations_with_replacement, product
from math import comb, factorial, gcd, prod

from .characters import CountingLimit, irrep_character
from .charge_expressions import Polynomial, parse_charge, parse_constraints
from .field_conventions import weyl_dimension
from .scalar_domain import excludes_joint_zero
from .scalar_conventions import cartan, dual_weight, representation_type

MAX_MONOMIALS = 1600000

# (cycle lengths, number of permutations of that type). The character of a
# symmetric power is the corresponding cycle-index sum divided by degree!.
CYCLES = {
    1: (((1,), 1),),
    2: (((1, 1), 1), ((2,), 1)),
    3: (((1, 1, 1), 1), ((1, 2), 3), ((3,), 2)),
    4: (((1, 1, 1, 1), 1), ((1, 1, 2), 6), ((2, 2), 3), ((1, 3), 8), ((4,), 6)),
}


@lru_cache(maxsize=32768)
def shifted_dominant(family, point):
    """Fold a shifted weight into the open chamber and remove the Weyl vector."""
    sign = 1
    if family == 'A':
        # The Weyl action permutes coordinates whose successive differences
        # are the Dynkin labels.
        coordinates = [0]
        for value in reversed(point):
            coordinates.append(coordinates[-1] + value)
        if len(set(coordinates)) != len(coordinates):
            return (), 0
        permutation = sorted(range(len(coordinates)), key=coordinates.__getitem__)
        ordered = [coordinates[i] for i in permutation]
        visited = set()
        cycles = 0
        for i in range(len(permutation)):
            if i not in visited:
                cycles += 1
                while i not in visited:
                    visited.add(i)
                    i = permutation[i]
        # Coordinates were accumulated in reverse order, so ascending
        # order corresponds to a dominant weight.
        sign = (-1) ** (len(permutation) - cycles)
        return tuple(ordered[i] - ordered[i - 1] - 1 for i in range(len(ordered) - 1, 0, -1)), sign

    matrix = cartan(family, len(point))
    while any(value < 0 for value in point):
        index = next(i for i, value in enumerate(point) if value < 0)
        point = tuple(value - point[index] * root
                      for value, root in zip(point, matrix[index]))
        sign = -sign
    if not all(point):
        return (), 0
    return tuple(value - 1 for value in point), sign


def decompose(family, character, highest, power):
    """Apply the shifted Weyl (Racah–Speiser) product formula."""
    result = Counter()
    for weight, copies in character:
        point = tuple(a + power * b + 1 for a, b in zip(highest, weight))
        label, sign = shifted_dominant(family, point)
        if sign:
            result[label] += sign * copies
    return {label: count for label, count in result.items() if count}


@lru_cache(maxsize=8192)
def tensor_pair(family, labels):
    if len(labels) == 1:
        return {labels[0]: 1}
    light, heavy = sorted(labels, key=lambda weight: weyl_dimension(family, weight))
    return decompose(family, irrep_character(family, light, factorized=True), heavy, 1)


@lru_cache(maxsize=8192)
def adams_decomposition(family, labels, power):
    return decompose(family, irrep_character(family, labels, factorized=True), (0,) * len(labels), power)


@lru_cache(maxsize=16384)
def simple_invariant(family, factors):
    if not factors:
        return 1
    ordinary = tuple(labels for labels, power in factors if power == 1)
    virtual = [(labels, power) for labels, power in factors if power != 1]
    if len(ordinary) == 2 and not virtual:
        return int(dual_weight(family, ordinary[0]) == ordinary[1])
    parts = [tensor_pair(family, ordinary[start:start + 2])
             for start in range(0, len(ordinary), 2)]
    parts.extend(adams_decomposition(family, labels, power) for labels, power in virtual)
    if len(parts) == 1:
        return parts[0].get((0,) * len(factors[0][0]), 0)
    # Every cycle partition has total degree at most four, so after grouping
    # unscaled characters into pairs there are at most two factors to match.
    first, second = sorted(parts, key=len)
    return sum(copies * second.get(dual_weight(family, label), 0) for label, copies in first.items())


class Invariants:
    """Project each monomial independently, keeping its total Abelian weight."""

    def __init__(self, spec):
        self.simple = sorted((f for f in spec['gauge_factors'] if f['family'] != 'U1'),
                             key=lambda factor: factor['rank'])
        self.abelian = [f['id'] for f in spec['gauge_factors'] if f['family'] == 'U1']
        self.names = tuple(sorted(spec.get('parameters', {})))
        self.constraints = parse_constraints(spec.get('constraints', []), self.names) if self.names else []
        self.condition_polynomials = {}
        self.polynomials = {
            (key, charge): parse_charge(charge, self.names).terms
            for key, charge in {(key, row['gauge_representations'][key]['charge'])
                                for key in self.abelian for row in spec['matter']}
        } if self.names else {}
        self.factors = spec['gauge_factors']
        self.monomials = [
            sorted({(0,) * len(self.names)} | {powers for (factor, _), terms in self.polynomials.items()
                                              if factor == key for powers in terms})
            for key in self.abelian
        ]
        self.attempted = 0
        self.centers = {}
        self.center_slots = []
        shift = 0
        for factor in self.simple:
            if factor['family'] == 'A':
                rank = factor['rank']
                width = (4 * rank).bit_length()
                self.center_slots.append((shift, (1 << width) - 1, rank + 1))
                shift += width
            else:
                self.center_slots.append(None)
        self.active_centers = [slot for slot in self.center_slots if slot is not None]

    def center(self, weights):
        return sum((sum((i + 1) * label for i, label in enumerate(weight)) % slot[2]) << slot[0]
                   for weight, slot in zip(weights, self.center_slots) if slot is not None)

    def charges(self, reps):
        if not self.names:
            return tuple((int(reps[key]['charge']),) for key in self.abelian)
        charges = []
        for key, monomials in zip(self.abelian, self.monomials):
            charge = reps[key]['charge']
            terms = self.polynomials.get((key, charge))
            if terms is None:
                # A chiral multiplet can use the conjugate representative.
                terms = parse_charge(charge, self.names).terms
                self.polynomials[key, charge] = terms
            charges.append(tuple(terms.get(power, 0) for power in monomials))
        return tuple(charges)

    def species(self, rows, *, scalar=False):
        result = Counter()
        for row in rows:
            reps = row['gauge_representations']
            weights = tuple(tuple(reps[f['id']]['dynkin']) for f in self.simple)
            charges = self.charges(reps)
            result[weights, charges] += row['copies']
            if weights not in self.centers:
                self.centers[weights] = self.center(weights)
            # A complex scalar contributes both R and its dual, including
            # when the two become equal on a special charge locus.
            if not scalar:
                continue
            if row['reality'] == 'complex' or (
                    row['reality'] == 'real_module'
                    and representation_type(self.factors, reps) != 'real'):
                dual = tuple(dual_weight(f['family'], weight) for f, weight in zip(self.simple, weights))
                opposite = tuple(tuple(-x for x in block) for block in charges)
                result[dual, opposite] += row['copies']
                if dual not in self.centers:
                    self.centers[dual] = self.center(dual)
        return result

    @staticmethod
    def choices(species, power, repeats):
        for group in combinations_with_replacement(species, repeats):
            multiplicity = factorial(repeats) // prod(factorial(n) for n in Counter(group).values())
            multiplicity *= prod(species[key] for key in group)
            yield tuple((key, power) for key in group), multiplicity

    def piece(self, groups, coefficient, result):
        choices = prod(comb(len(species) + repeats - 1, repeats) for species, _, repeats in groups)
        self.attempted += choices
        if self.attempted > MAX_MONOMIALS:
            raise CountingLimit('Invariant monomials exceed the exact species budget.')
        if not choices:
            return
        for selection in product(*(self.choices(*group) for group in groups)):
            terms = tuple(term for monomials, _ in selection for term in monomials)
            # An invariant must be neutral under each type-A center. A cycle
            # partition has degree at most four, so these sums do not carry.
            center = sum(power * self.centers[gauge] for (gauge, _), power in terms)
            if any(((center >> shift) & mask) % modulus
                   for shift, mask, modulus in self.active_centers):
                continue
            charges = []
            for index, _ in enumerate(self.abelian):
                charge = tuple(map(sum, zip(*(tuple(power * x for x in block[index])
                                               for (_, block), power in terms))))
                if charge[0] and not any(charge[1:]):
                    break
                charges.append(charge)
            else:
                weight = coefficient * prod(count for _, count in selection)
                for index, factor in enumerate(self.simple):
                    labels = tuple(sorted((gauge[index], power) for (gauge, _), power in terms
                                          if any(gauge[index])))
                    weight *= simple_invariant(factor['family'], labels)
                    if not weight:
                        break
                if weight:
                    result[tuple(charges)] += weight

    def symmetric(self, species, degree, spectator=None):
        result = defaultdict(int)
        for cycles, coefficient in CYCLES[degree]:
            groups = [(species, power, repeats) for power, repeats in Counter(cycles).items()]
            if spectator is not None:
                groups.append((spectator, 1, 1))
            self.piece(groups, coefficient, result)
        divisor = factorial(degree)
        if any(value % divisor or value < 0 for value in result.values()):
            raise ArithmeticError('Invalid symmetric-power invariant multiplicity')
        return {charge: value // divisor for charge, value in result.items() if value}

    def conditions(self, charge):
        result = set()
        for block, monomials in zip(charge, self.monomials):
            if not any(block):
                continue
            divisor = gcd(*block)
            if next(x for x in reversed(block) if x) < 0:
                divisor = -divisor
            terms = {power: coeff // divisor for power, coeff in zip(monomials, block) if coeff}
            polynomial = Polynomial(self.names, terms)
            condition = polynomial.render() + ' == 0'
            self.condition_polynomials[condition] = polynomial
            result.add(condition)
        return tuple(sorted(result))

    def total(self, contributions, fixed):
        """Return a numeric total or an exact formula on the allowed domain."""
        conditions = Counter()
        for multiplicities, scale in contributions:
            for charge, count in multiplicities.items():
                conditions[self.conditions(charge)] += scale * count
        unconditional = fixed + conditions.pop((), 0)
        if self.constraints:
            conditions = {when: count for when, count in conditions.items()
                          if not excludes_joint_zero(
                              [self.condition_polynomials[test] for test in when], self.constraints)}
        if not conditions:
            return {'status': 'computed', 'value': unconditional}
        return {'status': 'conditional', 'value': None, 'unconditional': unconditional,
                'conditions': [{'when': list(when), 'additional': count}
                               for when, count in sorted(conditions.items())]}


def component_count(spec, gauge, theta):
    invariants = Invariants(spec)
    scalar = invariants.species([row for row in spec['matter']
                                 if row['lorentz']['irreps'] == [['0', '0']]], scalar=True)
    fermion = invariants.species([row for row in spec['matter']
                                  if row['lorentz']['irreps'] == [['1/2', '0']]])
    potential = [invariants.symmetric(scalar, degree) for degree in range(1, 5)]
    masses = invariants.symmetric(fermion, 2)
    yukawas = invariants.symmetric(fermion, 2, spectator=scalar)
    result = invariants.total([*((degree, 1) for degree in potential), (masses, 2), (yukawas, 2)],
                              gauge + theta)
    if result['status'] == 'computed' and not spec.get('parameters'):
        scalar_counts = [sum(degree.values()) for degree in potential]
        mass_count = sum(masses.values())
        yukawa_count = sum(yukawas.values())
        result.update(matter_real_coefficients=result['value'] - gauge - theta,
                      scalar_potential_by_degree=scalar_counts,
                      fermion_mass_complex_coefficients=mass_count,
                      yukawa_complex_coefficients=yukawa_count,
                      gauge_kinetic_coefficients=gauge, nonabelian_theta_angles=theta)
    return result


def superpotential_count(spec, chirals, gauge, theta, fi):
    invariants = Invariants(spec)
    species = invariants.species(chirals)
    potential = [invariants.symmetric(species, degree) for degree in range(1, 4)]
    result = invariants.total([(degree, 2) for degree in potential], gauge + theta + fi)
    if result['status'] == 'computed' and not spec.get('parameters'):
        result.update(superpotential_complex_coefficients_by_degree=[sum(degree.values()) for degree in potential],
                      gauge_kinetic_coefficients=gauge, nonabelian_theta_angles=theta,
                      fayet_iliopoulos_coefficients=fi)
    return result
