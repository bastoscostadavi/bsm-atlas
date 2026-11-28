"""Atlas contribution history, separate from authorship of a scientific model.

Missing history means unknown. Neither a paper's authors nor its submission date
establish who added a record to the atlas or when that addition occurred.
"""
from copy import deepcopy
from datetime import datetime, timezone
import re
from uuid import uuid4

from .entry_validation import IncompleteContent, object_keys


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise IncompleteContent('Contribution values must be nonempty strings')


def validate_actor(actor):
    object_keys(actor, {'kind', 'name'}, {'provider', 'model', 'orcid'})
    for value in actor.values():
        _text(value)
    if actor['kind'] not in {'human', 'ai', 'import'}:
        raise IncompleteContent('Unknown contribution actor kind')
    if actor['kind'] == 'ai' and not {'provider', 'model'} <= actor.keys():
        raise IncompleteContent('AI contributors require an explicit provider and model')
    if actor['kind'] != 'ai' and {'provider', 'model'} & actor.keys():
        raise IncompleteContent('Provider and model belong to AI contributors')
    if 'orcid' in actor and (actor['kind'] != 'human' or not re.fullmatch(
            r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', actor['orcid'])):
        raise IncompleteContent('ORCID requires a human contributor and a canonical identifier')


def validate_timestamp(value):
    _text(value)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)', value):
        raise IncompleteContent('Contribution timestamps require an ISO 8601 time and timezone')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as error:
        raise IncompleteContent('Invalid contribution timestamp') from error
    if parsed.utcoffset() is None:
        raise IncompleteContent('Contribution timestamps require a timezone')


def validate_contributions(events):
    if not isinstance(events, list):
        raise IncompleteContent('Contributions must be a list')
    seen = set()
    for event in events:
        object_keys(event, {'id', 'action', 'at', 'actor'}, {'note', 'recorded_at'})
        _text(event['id'])
        if event['id'] in seen:
            raise IncompleteContent('Repeated contribution event ID')
        seen.add(event['id'])
        _text(event['action'])
        if event['action'] not in {'proposed', 'added', 'reviewed'}:
            raise IncompleteContent('Unknown contribution action')
        validate_timestamp(event['at'])
        if 'recorded_at' in event:
            validate_timestamp(event['recorded_at'])
        validate_actor(event['actor'])
        if 'note' in event:
            _text(event['note'])
    return events


def contribution(actor, action='added', at=None, *, event_id=None, note=None, recorded_at=None):
    """Create a measured event only when the caller supplies the actual actor."""
    now = datetime.now(timezone.utc).isoformat()
    event = {'id': str(uuid4()) if event_id is None else event_id,
             'action': action,
             'at': now if at is None else at,
             'recorded_at': now if recorded_at is None else recorded_at,
             'actor': deepcopy(actor)}
    if note is not None:
        event['note'] = note
    validate_contributions([event])
    return event


def merge_contributions(existing, incoming):
    """Deduplicate replayed events; an ID cannot acquire a different history."""
    validate_contributions(existing)
    validate_contributions(incoming)
    result = deepcopy(existing)
    by_id = {event['id']: event for event in result}
    for event in incoming:
        previous = by_id.get(event['id'])
        if previous is not None and previous != event:
            raise IncompleteContent('Conflicting contribution event: ' + event['id'])
        if previous is None:
            result.append(deepcopy(event))
            by_id[event['id']] = event
    return result
