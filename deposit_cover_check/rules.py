from __future__ import annotations

import datetime
import json
import re
from pathlib import Path


def load_rules():
    with Path(__file__).with_name("rules.json").open(encoding="utf-8") as source:
        rules = json.load(source)
    validate_rules(rules)
    return rules


def validate_rules(rules):
    if not isinstance(rules, dict) or set(rules) != {"smdia", "trust_beneficiary_cap", "retirement_limit", "as_of", "citations"}:
        raise ValueError("invalid rules")
    for key in ("smdia", "trust_beneficiary_cap", "retirement_limit"):
        if type(rules[key]) is not int or rules[key] <= 0:
            raise ValueError("invalid rule: " + key)
    date = rules["as_of"]
    if not isinstance(date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
        raise ValueError("invalid rules date")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        raise ValueError("invalid rules date") from None
    citations = rules["citations"]
    if not isinstance(citations, dict) or set(citations) != {"smdia", "trust_beneficiary_cap", "retirement_limit"} or any(not isinstance(v, str) or not v for v in citations.values()):
        raise ValueError("invalid rule citations")
