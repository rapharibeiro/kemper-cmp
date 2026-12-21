"""Fresh comparison of an edit journal against the selected Player."""

from .reader import _numeric, _verify_name


def compare(query, record, phase):
    if phase not in ("before", "after"):
        raise ValueError("Expected before or after")
    _verify_name(query, record["rig"])
    for slot, kind in record["types"].items():
        if _numeric(query, f"{slot}.type") != kind:
            raise RuntimeError(f"Cannot compare changed effect in {slot}")
    expected = {**record["guards"], **{
        key: pair[phase] for key, pair in record["changes"].items()
    }}
    observed = {key: _numeric(query, key) for key in expected}
    for slot, kind in record["types"].items():
        if _numeric(query, f"{slot}.type") != kind:
            raise RuntimeError(f"Effect changed during verification in {slot}")
    _verify_name(query, record["rig"])
    mismatches = {key: {"expected": value, "actual": observed[key]}
                  for key, value in expected.items() if observed[key] != value}
    return {"phase": phase, "verified": not mismatches, "checked": len(expected),
            "observed": observed, "mismatches": mismatches}


def require_match(query, record, phase):
    result = compare(query, record, phase)
    if not result["verified"]:
        raise RuntimeError(f"Verification failed: {result['mismatches']}")
    return result
