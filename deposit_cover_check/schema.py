from __future__ import annotations

import json
import re
from fractions import Fraction


class InputError(ValueError):
    pass


CATEGORIES = {"single", "joint", "trust", "retirement", "servicing_pi", "servicing_ti"}


def fail(message):
    raise InputError(message)


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            fail("duplicate key: " + key)
        result[key] = value
    return result


def parse(text):
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=lambda value: fail("invalid constant: " + value))
    except (ValueError, RecursionError) as exc:
        raise InputError(str(exc)) from exc


def obj(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= set(value) or set(value) - set(required) - set(optional):
        fail("invalid object keys")


def array(value):
    if not isinstance(value, list):
        fail("expected list")
    return value


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
        fail("invalid ID")
    return value


def ids(values):
    result = [ident(v) for v in array(values)]
    if len(set(result)) != len(result):
        fail("duplicate ID")
    return result


def money(value):
    if type(value) is not int or value < 0:
        fail("invalid money amount")


def shares(value, names):
    if value is None:
        return {name: Fraction(1, len(names)) for name in names}
    if not isinstance(value, dict) or set(value) != set(names):
        fail("invalid shares keys")
    result = {}
    for name, amount in value.items():
        if not isinstance(amount, str) or not (re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", amount) or re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*", amount)):
            fail("invalid share")
        try:
            fraction = Fraction(amount)
        except (ValueError, ZeroDivisionError, OverflowError):
            fail("invalid share")
        if not 0 < fraction <= 1:
            fail("invalid share")
        result[name] = fraction
    if sum(result.values(), Fraction()) != 1:
        fail("shares must sum to 1")
    return result


def validate(data):
    obj(data, ("people", "banks", "accounts", "stated"))
    people = set()
    for person in array(data["people"]):
        obj(person, ("id",))
        person_id = ident(person["id"])
        if person_id in people: fail("duplicate person")
        people.add(person_id)
    banks = {}
    for bank in array(data["banks"]):
        obj(bank, ("id", "charter_id"))
        bank_id, charter = ident(bank["id"]), ident(bank["charter_id"])
        if bank_id in banks: fail("duplicate bank")
        banks[bank_id] = charter
    account_ids = set()
    for account in array(data["accounts"]):
        obj(account, ("id", "bank", "category", "balance", "owners"), ("joint", "trust", "mortgagors"))
        account_id = ident(account["id"])
        if account_id in account_ids: fail("duplicate account")
        account_ids.add(account_id)
        if ident(account["bank"]) not in banks: fail("unknown bank")
        category = account["category"]
        if not isinstance(category, str) or category not in CATEGORIES: fail("invalid category")
        money(account["balance"])
        owners = ids(account["owners"])
        if not set(owners) <= people: fail("unknown owner")
        for field in ("joint", "trust", "mortgagors"):
            allowed = {"joint": "joint", "trust": "trust", "mortgagors": category if category in ("servicing_pi", "servicing_ti") else ""}[field]
            if allowed != category and account.get(field) is not None: fail("unexpected " + field)
        if category in ("single", "retirement") and len(owners) != 1: fail("one owner required")
        if category == "joint":
            if len(owners) < 2: fail("joint needs two owners")
            joint = account.get("joint")
            obj(joint, ("natural_persons", "each_signed_or_access", "equal_withdrawal", "is_cd"), ("shares",))
            for field in ("natural_persons", "each_signed_or_access", "equal_withdrawal", "is_cd"):
                if type(joint[field]) is not bool: fail("invalid boolean")
            shares(joint.get("shares"), owners)
        if category == "trust":
            if not owners: fail("trust needs owners")
            trust = account.get("trust")
            obj(trust, ("grantors", "beneficiaries"), ("grantor_shares", "subtype"))
            grantors = ids(trust["grantors"])
            if set(grantors) != set(owners): fail("grantors must match owners")
            shares(trust.get("grantor_shares"), grantors)
            if trust.get("subtype") not in (None, "pod", "revocable", "irrevocable"): fail("invalid trust subtype")
            seen = set()
            for beneficiary in array(trust["beneficiaries"]):
                obj(beneficiary, ("id", "kind", "contingent"))
                beneficiary_id = ident(beneficiary["id"])
                if beneficiary_id in seen: fail("duplicate beneficiary")
                seen.add(beneficiary_id)
                if beneficiary["kind"] not in ("person", "charity", "nonprofit", "other") or type(beneficiary["contingent"]) is not bool: fail("invalid beneficiary")
        if category in ("servicing_pi", "servicing_ti"):
            mortgagors = array(account.get("mortgagors"))
            if not mortgagors: fail("mortgagors required")
            seen = set()
            total = 0
            for mortgagor in mortgagors:
                obj(mortgagor, ("id", "amount"))
                person_id = ident(mortgagor["id"])
                if person_id in seen or person_id not in people: fail("invalid mortgagor")
                seen.add(person_id)
                money(mortgagor["amount"])
                total += mortgagor["amount"]
            if total != account["balance"]: fail("mortgagors do not sum to balance")
    stated = data["stated"]
    obj(stated, ("by_person_bank_category", "household_uninsured"))
    money(stated["household_uninsured"])
    seen = set()
    for row in array(stated["by_person_bank_category"]):
        obj(row, ("person", "charter_id", "category", "insured", "uninsured"))
        person, charter = ident(row["person"]), ident(row["charter_id"])
        category = row["category"]
        if person not in people or charter not in banks.values() or not isinstance(category, str) or category not in CATEGORIES: fail("invalid stated reference or category")
        key = (person, charter, category)
        if key in seen: fail("duplicate stated row")
        seen.add(key)
        money(row["insured"]); money(row["uninsured"])
    return data
