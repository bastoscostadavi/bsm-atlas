"""Conservative offline repair of expanded author initials in saved Terra responses.

This module never reads or writes stores, invokes a model, or retrieves sources. Callers
must supply the current Luna record and all complete primary texts from the receipt.
"""
import copy
import re
import unicodedata

from .attribution_review import (digest, method_hash, normalize_confirmed, route,
                                 source_provenance, validate_response)

REPAIR_POLICY = 'verified-metadata-initials-1'
_ALLOWED_ROUTES = {'investigate_cited','reassess_uncertain','recover_source'}
_NAME_ERROR = 'Proposed author names do not match oldest-paper metadata'


def _tokens(name):
    # Reject punctuation/structures where a comma or particle could change name order.
    value = unicodedata.normalize('NFKD', name)
    value = ''.join(c for c in value if not unicodedata.combining(c))
    if not re.fullmatch(r"[A-Za-z. '\-]+", value): return None
    words = re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)*", value.lower())
    return words if len(words) >= 2 else None


def _match(model, metadata):
    expanded, supplied = _tokens(model), _tokens(metadata)
    if not expanded or not supplied or len(expanded) != len(supplied): return False
    # Last name must be identical, never resolved by initials or fuzzy matching.
    if expanded[-1] != supplied[-1] or len(supplied[-1]) < 2: return False
    return all(a == b or (len(b) == 1 and len(a) > 1 and a[0] == b)
               for a, b in zip(expanded[:-1], supplied[:-1]))


def verified_metadata_names(proposed, metadata):
    """Map every model name uniquely to the exact supplied metadata, or return None."""
    if not isinstance(proposed,list) or not proposed or not isinstance(metadata,str): return None
    names = [x.strip() for x in re.split(r'\s*(?:,|;|\band\b)\s*',metadata,flags=re.I)]
    if len(names) != len(proposed) or any(not _tokens(name) for name in names): return None
    matches = [[j for j,name in enumerate(names) if _match(candidate,name)] for candidate in proposed]
    if any(len(match) != 1 for match in matches): return None
    positions = [match[0] for match in matches]
    if len(set(positions)) != len(names): return None
    return names


def repair_initials(record, luna, sources, *, current_fingerprint):
    """Return an audited repaired copy, or None; inputs and stores are never modified."""
    try:
        if record.get('route') not in _ALLOWED_ROUTES or route(luna) != record.get('route'): return None
        if record.get('decision') != 'needs_evidence' or record.get('followups'): return None
        if record.get('entry_id') != luna.get('entry_id') or record.get('fingerprint') != current_fingerprint or luna.get('fingerprint') != current_fingerprint: return None
        if record.get('luna_sha256') != digest(luna) or record.get('method_sha256') != method_hash(): return None
        if record.get('source_sha256') != digest(source_provenance(sources)): return None
        if not sources or any(not s.get('complete') or not s.get('text') for s in sources): return None
        issues = [i for i in record.get('validation_issues',[]) if i.get('kind') == 'synthesis' and i.get('error') == _NAME_ERROR]
        if len(issues) != 1: return None
        original = issues[0].get('unvalidated')
        if not isinstance(original,dict) or original.get('decision') not in {'confirmed','corrected'}: return None
        result = copy.deepcopy(original)
        source_map = {s.get('source_id'):s for s in sources}
        originals = []
        changed = False
        for proposal in result.get('proposals',[]):
            source = source_map.get(proposal.get('source_id'),{})
            metadata = source.get('metadata',{})
            if not metadata.get('metadata_verified'): return None
            authors = proposal.get('authors')
            names = verified_metadata_names(authors, metadata.get('authors'))
            if names is None: return None
            originals.append(copy.deepcopy(authors))
            if authors != names: changed = True
            proposal['authors'] = names
        if not changed: return None
        validate_response(result,sources)
        normalize_confirmed(result,luna)
        repaired = copy.deepcopy(record)
        repaired.update(result)
        repaired['followups'] = []
        repaired['repair_policy'] = REPAIR_POLICY
        repaired['repair_original_authors'] = originals
        repaired['unvalidated_response'] = copy.deepcopy(original)
        repaired['validation_issues'] = [copy.deepcopy(i) for i in record.get('validation_issues',[]) if i is not issues[0]]
        repaired['history'] = copy.deepcopy(record.get('history',[])) + [{k:copy.deepcopy(v) for k,v in record.items() if k != 'history'}]
        return repaired
    except (ValueError, KeyError, TypeError):
        return None
