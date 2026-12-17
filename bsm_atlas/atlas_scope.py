"""Atlas admission scope; archived mathematical specifications remain readable."""
from .entry_validation import IncompleteContent
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
import json
from pathlib import Path


def dimensions(specification):
    return sorted({row['lorentz']['dimension'] for row in specification.get('matter', [])})


def four_dimensional(specification):
    rows = specification.get('matter', [])
    return bool(rows) and all(row['lorentz']['dimension'] == 4 for row in rows)


def require_four_dimensions(specification):
    if not four_dimensional(specification):
        raise IncompleteContent(
            'Atlas scope is four-dimensional: every matter field must have Lorentz dimension 4. '
            'A higher-dimensional paper qualifies only through an explicitly source-specified '
            '4D inventory; do not relabel bulk fields or invent a compactification.')


@lru_cache(maxsize=1)
def standard_model_fingerprints():
    """The fixed SM reference, including equivalent global colour conventions."""
    from .catalogue_identity import canonicalize
    from .gauge_automorphisms import specifications
    reference = json.loads((Path(__file__).resolve().parents[1] /
                            'atlas/reference_spectra.json').read_text())['R_SM']['specification']
    return frozenset(canonicalize(image)['fingerprint'] for image in specifications(reference))


def standard_model_only(specification, *, fingerprint=None):
    """Compare the complete inventory, never its name or one SM-like subblock.

    A varying symbolic hypercharge family is not rejected because one member
    equals the SM. A constant inventory with unused symbolic parameters is
    still the unextended SM, regardless of its parameter-domain bookkeeping.
    """
    algebra = sorted((a['family'], a['rank']) for a in specification['gauge_factors'])
    if algebra != [('A', 1), ('A', 2), ('U1', 1)]:
        return False
    if specification.get('schema_version') == 'field-content-3':
        try:
            for row in specification['matter']:
                for rep in row['gauge_representations'].values():
                    if 'charge' in rep:
                        Fraction(rep['charge'])
        except (ValueError, TypeError, ZeroDivisionError):
            return False
        specification = deepcopy(specification)
        specification['schema_version'] = 'field-content-2'
        specification.pop('parameters', None)
        specification.pop('constraints', None)
        fingerprint = None
    if fingerprint is None:
        from .catalogue_identity import canonicalize
        fingerprint = canonicalize(specification)['fingerprint']
    return fingerprint in standard_model_fingerprints()


def require_bsm_inventory(specification):
    require_four_dimensions(specification)
    if standard_model_only(specification):
        raise IncompleteContent(
            'Unextended Standard Model inventory: the complete gauge algebra and '
            'matter representations equal R_SM. Different interactions, gravity, '
            'names or mechanisms do not create a new Atlas theory.')
