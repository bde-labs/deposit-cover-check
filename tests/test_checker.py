from __future__ import annotations

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

from deposit_cover_check import InputError, check_household
from deposit_cover_check.schema import parse

ROOT = Path(__file__).resolve().parent.parent


def base():
    return {"people": [{"id": x} for x in "abc"], "banks": [{"id": "b1", "charter_id": "ch1"}], "accounts": [], "stated": {"by_person_bank_category": [], "household_uninsured": 0}}


def account(category, balance, owners, **extra):
    return dict(id="x", bank="b1", category=category, balance=balance, owners=owners, **extra)


def joint(**changes):
    result = dict(natural_persons=True, each_signed_or_access=True, equal_withdrawal=True, is_cd=False)
    result.update(changes)
    return result


def trust(grantors, beneficiaries, **changes):
    result = dict(grantors=grantors, beneficiaries=[dict(id=x, kind="person", contingent=False) for x in beneficiaries])
    result.update(changes)
    return result


def rows(data):
    result = check_household(data)["expected"]
    return {(r["person"], r["charter_id"], r["category"]): (r["insured"], r["uninsured"]) for r in result["by_person_bank_category"]}


def cli(*args):
    return subprocess.run([sys.executable, "-B", "-m", "deposit_cover_check", *args], cwd=ROOT, capture_output=True, text=True)


class CheckerTests(unittest.TestCase):
    def test_rule_example_330_9_b(self):
        data = json.loads((ROOT / "samples/clean.json").read_text())
        self.assertEqual(rows(data), {('a', 'ch1', 'joint'): (25000000, 5000000), ('b', 'ch1', 'joint'): (20000000, 0), ('c', 'ch1', 'joint'): (22500000, 0)})
        self.assertEqual(check_household(data)['status'], 'ok')

    def test_branches_aggregate_charters_separate(self):
        d = base(); d['banks'] += [dict(id='b2', charter_id='ch1'), dict(id='b3', charter_id='ch2')]
        d['accounts'] = [account('single', 20000000, ['a']), dict(account('single', 10000000, ['a']), id='y', bank='b2'), dict(account('single', 10000000, ['a']), id='z', bank='b3')]
        self.assertEqual(rows(d), {('a','ch1','single'): (25000000,5000000), ('a','ch2','single'): (10000000,0)})

    def test_single_and_joint_separate(self):
        d = base(); d['accounts'] = [account('single', 25000000, ['a']), dict(account('joint', 50000000, ['a','b'], joint=joint()), id='y')]
        self.assertEqual(rows(d)[('a','ch1','joint')], (25000000,0)); self.assertEqual(rows(d)[('a','ch1','single')], (25000000,0))

    def test_nonqualifying_joint_falls_to_single(self):
        d = base(); d['accounts'] = [account('joint', 60000000, ['a','b'], joint=joint(equal_withdrawal=False))]
        self.assertEqual(rows(d)[('a','ch1','single')], (25000000,5000000))

    def test_cd_exempt_from_signature_test(self):
        d = base(); d['accounts'] = [account('joint', 200, ['a','b'], joint=joint(each_signed_or_access=False, is_cd=True))]
        self.assertIn(('a','ch1','joint'), rows(d))

    def test_trust_six_beneficiaries_capped_at_five(self):
        d = base(); d['accounts'] = [account('trust', 140000000, ['a'], trust=trust(['a'], list('uvwxyz')))]
        self.assertEqual(rows(d)[('a','ch1','trust')], (125000000,15000000))

    def test_trust_two_grantors_three_beneficiaries(self):
        d = base(); d['accounts'] = [account('trust', 180000000, ['a','b'], trust=trust(['a','b'], list('xyz')))]
        self.assertEqual(rows(d)[('a','ch1','trust')], (75000000,15000000)); self.assertEqual(rows(d)[('b','ch1','trust')], (75000000,15000000))

    def test_grantor_and_contingent_not_counted(self):
        d = base(); t = trust(['a'], ['a','x','y']); t['beneficiaries'][2]['contingent'] = True
        d['accounts'] = [account('trust', 50000000, ['a'], trust=t)]
        self.assertEqual(rows(d)[('a','ch1','trust')], (25000000,25000000))

    def test_trust_co_owners_sole_beneficiaries_is_joint(self):
        d = base(); t = trust(['a','b'], ['a','b','x']); t['beneficiaries'][2]['contingent'] = True
        d['accounts'] = [account('trust', 60000000, ['a','b'], trust=t)]
        self.assertEqual(rows(d)[('a','ch1','joint')], (25000000,5000000))
        t['subtype'] = 'irrevocable'; self.assertNotIn(('a','ch1','joint'), rows(d))

    def test_pod_and_living_trust_aggregate(self):
        d = base(); d['accounts'] = [account('trust', 20000000, ['a'], trust=trust(['a'], ['x'], subtype='pod')), dict(account('trust', 20000000, ['a'], trust=trust(['a'], ['x'], subtype='revocable')), id='y')]
        self.assertEqual(rows(d)[('a','ch1','trust')], (25000000,15000000))

    def test_ira_capped_at_250000(self):
        d = base(); d['accounts'] = [account('retirement', 30000000, ['a'])]
        self.assertEqual(rows(d)[('a','ch1','retirement')], (25000000,5000000))

    def test_servicing_pi_per_mortgagor(self):
        d = base(); d['accounts'] = [account('servicing_pi', 40000000, [], mortgagors=[dict(id='a', amount=30000000),dict(id='b', amount=10000000)])]
        self.assertEqual(rows(d)[('a','ch1','servicing_pi')], (25000000,5000000)); self.assertEqual(rows(d)[('b','ch1','servicing_pi')], (10000000,0))

    def test_servicing_ti_adds_to_single(self):
        d = base(); d['accounts'] = [account('single', 25000000, ['a']), dict(account('servicing_ti', 100, [], mortgagors=[dict(id='a', amount=100)]), id='y')]
        self.assertEqual(rows(d)[('a','ch1','single')], (25000000,100))

    def test_bad_shares_exit_2(self):
        self.assertEqual(cli('samples/invalid_shares.json').returncode, 2)

    def test_cli_clean_sample_exit_0(self):
        p = cli('samples/clean.json'); self.assertEqual(p.returncode, 0); self.assertEqual(p.stdout, 'samples/clean.json: retirement-servicing info: ' + __import__('deposit_cover_check.checker', fromlist=['INFO']).INFO + '\n')

    def test_cli_bad_sample_exit_1(self):
        p = cli('samples/bad.json'); self.assertEqual(p.returncode, 1); self.assertEqual(len(p.stdout.splitlines()), 4); self.assertIn('expected insured=125000000 uninsured=15000000', p.stdout); self.assertIn('household_uninsured expected=20000000 stated=0', p.stdout)

    def test_cli_missing_file_and_unknown_option_exit_2(self):
        for args in [(), ('missing.json',), ('--unknown',)]: self.assertEqual(cli(*args).returncode, 2)

    def test_cli_json_output_and_exit_codes(self):
        p = cli('--json', 'samples/clean.json', 'samples/bad.json'); self.assertEqual(p.returncode, 1); self.assertEqual([x['status'] for x in json.loads(p.stdout)['files']], ['ok','error'])
        p = cli('--json', 'samples/clean.json', 'missing.json'); self.assertEqual(p.returncode, 2); self.assertEqual(p.stdout, '')
        self.assertEqual(cli('--json', 'samples/clean.json').returncode, 0)

    def test_fail_closed_allowlist_exit_2(self):
        for raw in ['{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}']:
            with self.assertRaises(InputError): parse(raw)
        d = base(); d['extra'] = 1
        with self.assertRaises(InputError): check_household(d)
        for amount in [True, -1, 1.0, '1']:
            d = base(); d['accounts'] = [account('single', amount, ['a'])]
            with self.assertRaises(InputError): check_household(d)
        d = base(); d['accounts'] = [account('single', 1, ['unknown'])]
        with self.assertRaises(InputError): check_household(d)

    def test_trust_zero_eligible_beneficiaries_and_other_kind(self):
        d = base(); t = trust(['a'], ['x']); t['beneficiaries'][0]['kind'] = 'other'
        d['accounts'] = [account('trust', 100, ['a'], trust=t)]
        self.assertEqual(rows(d)[('a','ch1','trust')], (0,100))

    def test_fractional_shares_round_half_up(self):
        d = base(); d['accounts'] = [account('joint', 1, ['a','b'], joint=joint())]
        self.assertEqual(rows(d)[('a','ch1','joint')], (1,0)); self.assertEqual(rows(d)[('b','ch1','joint')], (1,0))

    def test_unexpected_stated_servicing_ti_and_household_total_error(self):
        d = base(); d['stated'] = {'by_person_bank_category': [dict(person='a', charter_id='ch1', category='servicing_ti', insured=1, uninsured=0)], 'household_uninsured': 1}
        result = check_household(d); self.assertEqual(result['status'], 'error'); self.assertEqual(len(result['findings']), 3)


if __name__ == '__main__': unittest.main()
