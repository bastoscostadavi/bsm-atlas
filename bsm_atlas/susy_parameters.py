"""Renormalizable coupling counts for exact rigid supersymmetric gauge theories."""
from .characters import Algebra, CountingLimit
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
    if n == 4 and factors and all(factor['family'] != 'U1' for factor in factors):
        value = 2 * len(factors)
        return {
            'method': 'exact-n4-super-yang-mills-1', 'convention': 'Exact N=4 supersymmetry',
            'assumptions': 'One gauge coupling and one theta angle per simple gauge factor in exact rigid N=4 super Yang–Mills.',
            'total': {'status': 'computed', 'value': value},
        }
    if n != 1:
        reason = f'The exact N={n} interaction count is outside the supported SUSY scope for this spectrum.'
        return {'method': None, 'total': unavailable(reason)}
    result = {'method': METHOD, 'convention': 'Exact N=1 supersymmetry', 'assumptions': ASSUMPTIONS}
    if spec.get('parameters'):
        reason = 'Symbolic charge families need separate interaction counts on their charge loci.'
        return {**result, 'total': unavailable(reason)}
    chirals = [row for row in spacetime['multiplets'] if row['kind'] == 'Chiral']
    abelian = [factor['id'] for factor in factors if factor['family'] == 'U1']
    simple = len(factors) - len(abelian)
    gauge = simple + len(abelian) * (len(abelian) + 1) // 2
    try:
        algebra = Algebra(factors)
        character = {}
        for chiral in chirals:
            _merge(character, algebra.representation(chiral['gauge_representations']), chiral['copies'])
        superpotential = [algebra.singlets(power) for power in algebra.symmetric(character, 3)[1:]]
    except CountingLimit as error:
        reason = str(error)
        return {**result, 'total': {**unavailable(reason), 'status': 'resource_limit'}}
    total = 2 * sum(superpotential) + gauge + simple + len(abelian)
    result['total'] = {'status': 'computed', 'value': total,
        'superpotential_complex_coefficients_by_degree': superpotential,
        'gauge_kinetic_coefficients': gauge, 'nonabelian_theta_angles': simple,
        'fayet_iliopoulos_coefficients': len(abelian)}
    return result
