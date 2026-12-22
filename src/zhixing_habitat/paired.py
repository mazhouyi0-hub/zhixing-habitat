"""Compare declared observations of two guides on the same frozen inputs."""

import re

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_METRICS = ("tokens", "elapsed_ms")
_SIDES = ("baseline", "candidate")


def _identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{field} must match {_ID.pattern}")


def _validate_checks(checks: list[str]) -> None:
    if not isinstance(checks, list) or not checks:
        raise ValueError("checks must be a nonempty list")
    for name in checks:
        _identifier(name, "check name")
    if len(set(checks)) != len(checks):
        raise ValueError("check names must be unique")


def _fields(obj: dict, required: set[str], label: str) -> None:
    if not isinstance(obj, dict) or obj.keys() != required:
        raise ValueError(f"{label} must contain exactly {', '.join(sorted(required))}")


def validate_pair(pair: dict, checks: list[str]) -> dict:
    """Return the original pair after validating structure and input identity."""
    _validate_checks(checks)
    _fields(pair, {"case", "input_id", *_SIDES}, "pair")
    for field in ("case", "input_id"):
        _identifier(pair[field], field)

    for side in _SIDES:
        run = pair[side]
        _fields(run, {"input_id", "checks", "interventions", *_METRICS}, side)
        if run["input_id"] != pair["input_id"]:
            raise ValueError(f"{side}.input_id must match the frozen input")
        _fields(run["checks"], set(checks), f"{side}.checks")
        if any(type(value) is not bool for value in run["checks"].values()):
            raise ValueError(f"{side}.checks requires boolean values")
        for field in ("interventions", *_METRICS):
            value = run[field]
            if field in _METRICS and value is None:
                continue
            if type(value) is not int or value < 0:
                raise ValueError(f"{side}.{field} requires a nonnegative integer when measured")
    return pair


def _total(pairs: list[dict], side: str, field: str) -> int | None:
    values = [pair[side][field] for pair in pairs]
    return None if not values or None in values else sum(values)


def _saved(before: int | None, after: int | None) -> int | None:
    return None if before is None or after is None else before - after


def judge(pairs: list[dict], checks: list[str], metric: str) -> dict:
    """Apply vetoes before promotion thresholds, preserving missing measurements.

    Independence and input identity are checked against caller-supplied IDs.
    The caller is responsible for the truth of the observations and IDs.
    """
    _validate_checks(checks)
    if metric not in _METRICS:
        raise ValueError("metric must be tokens or elapsed_ms")
    if not isinstance(pairs, list):
        raise ValueError("pairs must be a list")

    seen = {"case": set(), "input_id": set()}
    cases = []
    rejects = []
    holds = []
    improvements = 0
    for pair in pairs:
        validate_pair(pair, checks)
        for field, ids in seen.items():
            if pair[field] in ids:
                raise ValueError(f"duplicate {field}: {pair[field]}")
            ids.add(pair[field])

        case = pair["case"]
        baseline, candidate = pair["baseline"], pair["candidate"]
        old_failures = [name for name in checks if not baseline["checks"][name]]
        new_failures = [name for name in checks if not candidate["checks"][name]]
        extra = candidate["interventions"] - baseline["interventions"]
        saved = _saved(baseline[metric], candidate[metric])
        cases.append(
            {
                "case": case,
                "input_id": pair["input_id"],
                "baseline_failed": old_failures,
                "candidate_failed": new_failures,
                "intervention_change": extra,
                "saved": saved,
            }
        )
        if old_failures:
            holds.append(f"{case}: baseline failed {', '.join(old_failures)}")
        if new_failures:
            rejects.append(f"{case}: candidate failed {', '.join(new_failures)}")
        if extra > 0:
            rejects.append(f"{case}: candidate required more interventions")
        if saved is None:
            holds.append(f"{case}: missing {metric} measurement")
        elif saved < 0:
            rejects.append(f"{case}: candidate increased {metric}")
        elif saved > 0:
            improvements += 1

    totals = {
        side: {key: _total(pairs, side, key) for key in (*_METRICS, "interventions")}
        for side in _SIDES
    }
    before = totals["baseline"][metric]
    savings = _saved(before, totals["candidate"][metric])
    if len(pairs) < 3:
        holds.append("At least three independent pairs are required")
    if improvements < 2:
        holds.append(f"At least two cases must improve {metric}")
    if before == 0:
        holds.append(f"Zero baseline {metric} cannot establish a percentage saving")
    elif savings is not None and savings * 10 < before:
        holds.append(f"Pooled {metric} saving is below 10%")

    return {
        "decision": "reject" if rejects else "hold" if holds else "promote",
        "reasons": rejects + holds,
        "pairs": len(pairs),
        "metric": metric,
        "improvements": improvements,
        "cases": cases,
        "totals": {**totals, "saved": savings},
    }
