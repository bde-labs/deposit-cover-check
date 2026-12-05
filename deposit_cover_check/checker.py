from __future__ import annotations

from collections import defaultdict
from fractions import Fraction

from .rules import load_rules, validate_rules
from .schema import shares, validate

INFO = "April 10, 2026 GENIUS Act stablecoin-reserve proposal (FR doc 2026-06974, proposed 12 CFR 330.11(a)(3)) is not final as of 2026-11-30 and is not modelled"
CHECKS = {"single": "aggregate", "joint": "joint", "trust": "trust", "retirement": "retirement-servicing", "servicing_pi": "retirement-servicing", "servicing_ti": "retirement-servicing"}


def check_household(data, file_label="<memory>", rules=None):
    validate(data)
    if rules is None:
        rules = load_rules()
    else:
        validate_rules(rules)
    banks = {bank["id"]: bank["charter_id"] for bank in data["banks"]}
    buckets = defaultdict(Fraction)
    eligible = defaultdict(set)
    for account in data["accounts"]:
        charter = banks[account["bank"]]
        category = account["category"]
        balance = account["balance"]
        owners = account["owners"]
        if category in ("single", "retirement"):
            buckets[(owners[0], charter, category)] += balance
        elif category == "joint":
            joint = account["joint"]
            qualifies = joint["natural_persons"] and joint["equal_withdrawal"] and (joint["each_signed_or_access"] or joint["is_cd"])
            for owner, share in shares(joint.get("shares"), owners).items():
                buckets[(owner, charter, "joint" if qualifies else "single")] += balance * share
        elif category == "trust":
            trust = account["trust"]
            grantors = trust["grantors"]
            beneficiaries = [b for b in trust["beneficiaries"] if not b["contingent"]]
            reroute = trust.get("subtype") != "irrevocable" and len(grantors) >= 2 and bool(beneficiaries) and all(b["kind"] == "person" for b in beneficiaries) and {b["id"] for b in beneficiaries} == set(grantors)
            for grantor, share in shares(trust.get("grantor_shares"), grantors).items():
                buckets[(grantor, charter, "joint" if reroute else "trust")] += balance * share
                if not reroute and balance > 0:
                    eligible[(grantor, charter)].update(b["id"] for b in beneficiaries if b["kind"] in ("person", "charity", "nonprofit") and b["id"] not in grantors)
        else:
            target = "servicing_pi" if category == "servicing_pi" else "single"
            for mortgagor in account["mortgagors"]:
                buckets[(mortgagor["id"], charter, target)] += mortgagor["amount"]
    expected = {}
    for key, amount in buckets.items():
        balance = (amount.numerator * 2 + amount.denominator) // (2 * amount.denominator)
        if not balance: continue
        person, charter, category = key
        limit = rules["retirement_limit"] if category == "retirement" else rules["smdia"]
        if category == "trust":
            limit *= min(len(eligible[(person, charter)]), rules["trust_beneficiary_cap"])
        insured = min(balance, limit)
        expected[key] = (insured, balance - insured)
    stated = {(r["person"], r["charter_id"], r["category"]): (r["insured"], r["uninsured"]) for r in data["stated"]["by_person_bank_category"]}
    findings = []
    def finding(check_id, severity, message):
        findings.append({"file": file_label, "check_id": check_id, "severity": severity, "message": message})
    for key in sorted(set(expected) | set(stated)):
        exp = expected.get(key, (0, 0)); actual = stated.get(key, (0, 0))
        if exp != actual:
            person, charter, category = key
            finding(CHECKS[category], "error", f"person={person} charter_id={charter} category={category} expected insured={exp[0]} uninsured={exp[1]} stated insured={actual[0]} uninsured={actual[1]}")
    total = sum(value[1] for value in expected.values())
    stated_total = data["stated"]["household_uninsured"]
    if total != stated_total:
        finding("retirement-servicing", "error", f"household_uninsured expected={total} stated={stated_total}")
    finding("retirement-servicing", "info", INFO)
    rows = [{"person": p, "charter_id": c, "category": cat, "insured": val[0], "uninsured": val[1]} for (p, c, cat), val in sorted(expected.items())]
    return {"file": file_label, "status": "error" if any(f["severity"] == "error" for f in findings) else "ok", "expected": {"by_person_bank_category": rows, "household_uninsured": total}, "findings": findings}
