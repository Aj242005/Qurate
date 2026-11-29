"""Summarize redacted Qurate evaluation JSONL records by failure category."""

from collections import Counter, defaultdict
from math import ceil
from statistics import median
from typing import Iterable


def summarize(records: Iterable[dict]) -> dict:
    total = passed = 0
    failures: dict[str, list[str]] = defaultdict(list)
    phases: Counter[str] = Counter()
    latencies: list[float] = []

    for record in records:
        total += 1
        expected = record.get("expected")
        observed = record.get("observed")
        if expected == observed:
            passed += 1
        else:
            code = str(record.get("failure_code") or "outcome_mismatch")
            case_id = str(record.get("case_id") or f"case-{total}")
            failures[code].append(case_id)
            phases[str(record.get("phase") or "unknown")] += 1
        latency = record.get("latency_ms")
        if isinstance(latency, (int, float)) and latency >= 0:
            latencies.append(float(latency))

    count = len(latencies)
    ordered = sorted(latencies)
    p95 = ordered[max(0, ceil(count * 0.95) - 1)] if count else None
    failed = total - passed
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": passed / total if total else 0.0,
        "failure_codes": {
            code: {"count": len(ids), "case_ids_sample": ids[:20]}
            for code, ids in sorted(failures.items(), key=lambda item: (-len(item[1]), item[0]))
        },
        "failure_phases": dict(sorted(phases.items())),
        "latency_ms": {
            "count": count,
            "median": median(latencies) if count else None,
            "p95": p95,
        },
    }
