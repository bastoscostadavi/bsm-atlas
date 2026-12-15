"""Fail-closed dispatch permission from an hourly account-usage snapshot."""
from datetime import datetime, timezone


def dispatch_permission(snapshot, policy, *, at=None):
    """Read no network/auth state; hourly supervision supplies the snapshot."""
    at = at or datetime.now(timezone.utc)
    if policy.get('enabled') is not True or policy.get('check_mode') != 'hourly_snapshot_gate':
        return False, 'usage_policy_disabled'
    if not isinstance(snapshot, dict):
        return False, 'usage_information_unavailable'
    if snapshot.get('account_sha256') != policy.get('account_sha256'):
        return False, 'usage_account_changed'
    if snapshot.get('ordinary_usage_allowed') is not True:
        return False, 'ordinary_usage_unavailable'
    remaining = snapshot.get('remaining_percent')
    if isinstance(remaining, bool) or not isinstance(remaining, (int, float)):
        return False, 'usage_information_unavailable'
    if remaining < policy['minimum_remaining_percent']:
        return False, 'allowance_at_reserve'
    try:
        observed = datetime.fromisoformat(snapshot['last_success'])
        if observed.tzinfo is None:
            return False, 'usage_information_unavailable'
        age = (at - observed).total_seconds()
    except (KeyError, ValueError, TypeError):
        return False, 'usage_information_unavailable'
    if age < -30 or age > policy['maximum_snapshot_age_seconds']:
        return False, 'usage_information_stale'
    return True, None
