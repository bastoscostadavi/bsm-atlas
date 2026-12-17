"""Counts for the unrestricted renormalizable component Lagrangian.

This counts real coefficient components, not operator types. It does not
attribute a paper's additional Z2, SUSY, CP or flavor assumptions to an entry.
"""
from functools import lru_cache
import json
from pathlib import Path

from .characters import Algebra, CountingLimit
from .invariant_counts import component_count
from .scalar_conventions import conjugate_reps, representation_type

METHOD = 'renormalizable-characters-1'
ASSUMPTIONS = ('Generic four-dimensional renormalizable scalar/Weyl component theory, '
    'canonical kinetic terms; no imposed SUSY, CP or extra discrete/global symmetry. '
    'Counts real coefficient components, including scalar tadpoles, gauge couplings, '
    'Abelian kinetic mixing and non-Abelian theta angles. Vacuum energy, gravity '
    'and Abelian theta terms excluded. This is not a count of a paper-specific restricted model.')
ROOT = Path(__file__).resolve().parent.parent


def _merge(target, source, copies):
    for weight, value in source.items():
        target[weight] = target.get(weight, 0) + copies * value


@lru_cache(maxsize=1)
def certificates():
    path = ROOT / 'atlas/parameter_certificates.json'
    return json.loads(path.read_text()) if path.exists() else {}


def assess(spec, fingerprint=None, spacetime=None):
    if spacetime is not None:
        from .spacetime import SUPER
        from .susy_parameters import assess as assess_susy, unavailable
        if spacetime['algebra'] == SUPER:
            return assess_susy(spec, spacetime)
        if spacetime['algebra'] is None:
            reason = 'The spacetime assignment needs review before counting interactions.'
            return {'method': None, 'total': unavailable(reason)}
    result = {'method': METHOD, 'assumptions': ASSUMPTIONS,
              'total': {'status': 'not_computed', 'value': None}}
    certificate = certificates().get(fingerprint)
    if certificate:
        result['total'] = {'status': 'computed', 'value': certificate['total'],
                           'matter_real_coefficients': certificate['matter'],
                           'source': certificate['source'], **certificate.get('breakdown', {})}
        return result
    if any(row['lorentz']['dimension'] != 4 or row['lorentz']['scheme'] != 'jL_jR'
           or row['lorentz']['irreps'] not in ([['0', '0']], [['1/2', '0']])
           for row in spec['matter']):
        result['total']['reason'] = 'Only four-dimensional scalars and left-handed Weyl matter are supported.'
        return result
    n = sum(a['family'] == 'U1' for a in spec['gauge_factors'])
    simple = len(spec['gauge_factors']) - n
    gauge = simple + n * (n + 1) // 2
    if spec.get('parameters'):
        return factorized(spec, result, gauge, simple)
    try:
        algebra = Algebra(spec['gauge_factors'])
        scalar, fermion = {}, {}
        for row in spec['matter']:
            reps = row['gauge_representations']
            char = algebra.representation(reps)
            if row['lorentz']['irreps'] == [['1/2', '0']]:
                _merge(fermion, char, row['copies'])
            else:
                _merge(scalar, char, row['copies'])
                if representation_type(spec['gauge_factors'], reps) != 'real':
                    _merge(scalar, algebra.representation(conjugate_reps(reps, spec['gauge_factors'])), row['copies'])
        powers = algebra.symmetric(scalar, 4)
        potential = [algebra.singlets(char) for char in powers[1:]]
        fermion_pair = algebra.symmetric(fermion, 2)[2]
        masses = algebra.singlets(fermion_pair)
        yukawa = algebra.singlets(algebra.multiply(scalar, fermion_pair))
        matter = sum(potential) + 2 * (masses + yukawa)
        result['total'] = {'status': 'computed', 'value': matter + gauge + simple,
            'matter_real_coefficients': matter, 'scalar_potential_by_degree': potential,
            'fermion_mass_complex_coefficients': masses, 'yukawa_complex_coefficients': yukawa,
            'gauge_kinetic_coefficients': gauge, 'nonabelian_theta_angles': simple}
    except CountingLimit:
        return factorized(spec, result, gauge, simple)
    return result


def factorized(spec, result, gauge, theta):
    result['method'] = 'renormalizable-factorized-1'
    try:
        result['total'] = component_count(spec, gauge, theta)
    except CountingLimit as error:
        result['total'].update(status='resource_limit', reason=str(error))
    return result
