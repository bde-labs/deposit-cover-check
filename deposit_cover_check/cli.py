from __future__ import annotations

import argparse
import json
import sys

from .checker import check_household
from .rules import load_rules
from .schema import InputError, parse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="deposit-cover-check")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args(argv)
    rules = load_rules()
    results = []
    invalid = False
    for filename in args.files:
        try:
            with open(filename, encoding="utf-8") as source:
                data = parse(source.read())
            result = check_household(data, filename, rules)
            results.append(result)
            if not args.json:
                for finding in result["findings"]:
                    print(f"{filename}: {finding['check_id']} {finding['severity']}: {finding['message']}")
        except (OSError, UnicodeError, InputError) as exc:
            print(f"{filename}: {exc}", file=sys.stderr)
            invalid = True
    if invalid:
        return 2
    if args.json:
        print(json.dumps({"rules_as_of": rules["as_of"], "files": results}))
    return 1 if any(result["status"] == "error" for result in results) else 0


def main_cli() -> int:
    return main(sys.argv[1:])
