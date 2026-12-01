"""Atlas admission scope; archived mathematical specifications remain readable."""
from .entry_validation import IncompleteContent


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
