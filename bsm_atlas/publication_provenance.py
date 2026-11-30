"""Create a public copy of attribution stores without local research artifacts."""
from copy import deepcopy
import re

from .attribution_review import digest

_PRIVATE_KEYS = frozenset({'corpus_meta', 'path', 'pdf_path', 'cache_path', 'local_path',
                           'validation_issues', 'unvalidated_response', 'findings',
                           'raw_response', 'commands', 'command', 'usage'})
_LOCAL_PATH = re.compile(r'(?<![\w:/])/(?:Users/[^/\s]+|home/[^/\s]+|private/tmp|tmp)(?:/[^\s\"\'<>]*)?')


def _public(value, key=None):
    if isinstance(value, dict):
        return {k: _public(v, k) for k, v in value.items() if k not in _PRIVATE_KEYS}
    if isinstance(value, list):
        return [_public(item, key) for item in value]
    if isinstance(value, str) and key != 'quote':
        return _LOCAL_PATH.sub('[local path redacted]', value)
    return deepcopy(value)


def public_attribution_sources(luna_dict, reviews_dict=None):
    """Return sanitized store wrappers, retaining stale-review rejection.

    Review hashes bind the public copies; the prior audit hashes are retained
    when changed. A review is rebound to Luna only if it matched the original.
    """
    clean_luna = _public(luna_dict)
    if reviews_dict is None:
        return clean_luna, None
    clean_reviews = _public(reviews_dict)
    original_luna = {row['entry_id']: row for row in luna_dict['entries']}
    public_luna = {row['entry_id']: row for row in clean_luna['entries']}

    def bind(original, public, entry_id):
        if isinstance(original.get('sources'), list) and isinstance(public.get('sources'), list):
            if original.get('source_sha256') != digest(original['sources']):
                raise ValueError('Review source binding is invalid')
            new_hash = digest(public['sources'])
            if original.get('source_sha256') != new_hash:
                public['audit_source_sha256'] = original.get('source_sha256')
                public['source_sha256'] = new_hash
        prior = original_luna.get(entry_id)
        cleaned = public_luna.get(entry_id)
        old_hash = original.get('luna_sha256')
        if prior is not None and cleaned is not None and old_hash:
            new_hash = digest(cleaned)
            bound = old_hash == digest(prior) and original.get('fingerprint') == prior.get('fingerprint')
            if bound and old_hash != new_hash:
                public['audit_luna_sha256'] = old_hash
                public['luna_sha256'] = new_hash
            elif not bound and old_hash == new_hash:
                # Do not let a stale review accidentally become current after projection.
                public['audit_luna_sha256'] = old_hash
                public['luna_sha256'] = digest({'stale_review_luna_sha256': old_hash})
        for old, new in zip(original.get('history', []), public.get('history', [])):
            bind(old, new, entry_id)

    for original, public in zip(reviews_dict['entries'], clean_reviews['entries']):
        bind(original, public, original['entry_id'])
    return clean_luna, clean_reviews


def public_inventory_reviews(wrapper):
    """Export entry-review decisions without native jobs or copied paper text."""
    if wrapper.get('schema_version')!='luna-terra-entry-review-1' or not isinstance(wrapper.get('papers'),dict):
        raise ValueError('Unsupported inventory review registry')
    def clean(value):
        if isinstance(value,dict):
            return {k:clean(v) for k,v in value.items() if k not in
                    {'job','previous_jobs','source_job','image_path','local_text_path','text_path'}}
        if isinstance(value,list):return [clean(v) for v in value]
        return value
    result=clean(_public(wrapper))
    for record in result['papers'].values():
        adjudication=record.get('source_adjudication',{})
        for evidence in adjudication.get('evidence',[]):evidence.pop('text',None)
    result['publication_only']=True
    return result
