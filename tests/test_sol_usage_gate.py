import unittest
from datetime import datetime,timezone,timedelta
from bsm_atlas.sol_usage import dispatch_permission

class SolUsageGateTests(unittest.TestCase):
    def setUp(self):
        self.at=datetime.now(timezone.utc)
        self.policy={'enabled':True,'check_mode':'hourly_snapshot_gate','account_sha256':'account','minimum_remaining_percent':10,'maximum_snapshot_age_seconds':4500}
        self.snapshot={'account_sha256':'account','ordinary_usage_allowed':True,'remaining_percent':64,'last_success':self.at.isoformat()}
    def check(self):return dispatch_permission(self.snapshot,self.policy,at=self.at)
    def test_threshold_is_strict(self):
        for left in (64,11,10):
            self.snapshot['remaining_percent']=left;self.assertEqual(self.check(),(True,None))
        self.snapshot['remaining_percent']=9;self.assertEqual(self.check(),(False,'allowance_at_reserve'))
    def test_disabled_policy_never_allows_dispatch(self):
        self.policy['enabled']=False;self.assertFalse(self.check()[0])
    def test_missing_or_unknown_reading_fails_closed(self):
        self.assertFalse(dispatch_permission(None,self.policy,at=self.at)[0])
        for value in (None,True,'64'):
            self.snapshot['remaining_percent']=value;self.assertFalse(self.check()[0])
    def test_account_and_permission_must_match(self):
        self.snapshot['account_sha256']='other';self.assertFalse(self.check()[0])
        self.snapshot['account_sha256']='account';self.snapshot['ordinary_usage_allowed']=None;self.assertFalse(self.check()[0])
    def test_stale_or_future_reading_never_allows_dispatch(self):
        for delta in (-4501,60):
            self.snapshot['last_success']=(self.at+timedelta(seconds=delta)).isoformat();self.assertFalse(self.check()[0])
    def test_recent_hourly_snapshot_is_sufficient(self):
        self.snapshot['last_success']=(self.at-timedelta(seconds=4000)).isoformat();self.assertTrue(self.check()[0])
