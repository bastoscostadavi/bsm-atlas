"""Renormalizable coupling counts for exact rigid supersymmetric gauge theories."""
from .characters import Algebra, CountingLimit
from .invariant_counts import superpotential_count
from .parameter_counts import _merge

METHOD = 'exact-n1-superpotential-1'
ASSUMPTIONS = (
    'Exact rigid 4D N=1 supersymmetry, canonical matter kinetic terms, and no '
    'extra internal selection rules. Counts independent real coordinates in '
    'the superpotential, gauge kinetic terms, non-Abelian theta angles and '
    'Abelian Fayet–Iliopoulos terms. Vacuum energy, gravity, Abelian theta angles '
    'are excluded.'
)


def unavailable(reason):
    return {'status': 'not_computed', 'value': None, 'reason': reason}


def assess(spec, spacetime):
    n = spacetime['N']
    factors = spec['gauge_factors']
    if (n in (2, 4) and factors and all(factor['family'] != 'U1' for factor in factors)
            and all(row['kind'] == 'Vector' for row in spacetime['multiplets'])):
        return {
            'method': f'exact-n{n}-super-yang-mills-1', 'convention': f'Exact N={n} supersymmetry',
            'assumptions': f'One gauge coupling and one theta angle per simple gauge factor in exact rigid N={n} super Yang–Mills.',
            'total': {'status': 'computed', 'value': 2 * len(factors)},
        }
    if n != 1:
        reason = f'The exact N={n} interaction count is outside the supported SUSY scope for this spectrum.'
        return {'method': None, 'total': unavailable(reason)}
    result = {'method': METHOD, 'convention': 'Exact N=1 supersymmetry', 'assumptions': ASSUMPTIONS}
    chirals = [row for row in spacetime['multiplets'] if row['kind'] == 'Chiral']
    abelian = [factor['id'] for factor in factors if factor['family'] == 'U1']
    simple = len(factors) - len(abelian)
    gauge = simple + len(abelian) * (len(abelian) + 1) // 2
    if spec.get('parameters'):
        return factorized(spec, chirals, result, gauge, simple, len(abelian))
    try:
        algebra = Algebra(factors)
        character = {}
        for chiral in chirals:
            _merge(character, algebra.representation(chiral['gauge_representations']), chiral['copies'])
        superpotential = [algebra.singlets(power) for power in algebra.symmetric(character, 3)[1:]]
    except CountingLimit:
        return factorized(spec, chirals, result, gauge, simple, len(abelian))
    total = 2 * sum(superpotential) + gauge + simple + len(abelian)
    result['total'] = {'status': 'computed', 'value': total,
        'superpotential_complex_coefficients_by_degree': superpotential,
        'gauge_kinetic_coefficients': gauge, 'nonabelian_theta_angles': simple,
        'fayet_iliopoulos_coefficients': len(abelian)}
    return result


def factorized(spec, chirals, result, gauge, theta, fi):
    result['method'] = 'exact-n1-factorized-superpotential-1'
    try:
        result['total'] = superpotential_count(spec, chirals, gauge, theta, fi)
    except CountingLimit as error:
        result['total'] = {**unavailable(str(error)), 'status': 'resource_limit'}
    return result
