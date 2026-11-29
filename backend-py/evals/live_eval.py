"""Run labeled NL-to-SQL plan evaluations without recording prompts or SQL."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from dotenv import load_dotenv
import requests
from sqlglot import exp, parse_one

from agents.agent import Agent
from evals.report import summarize


def _schema_tables(context: str) -> dict[str, set[str]]:
    allowed = {}
    table = ""
    for line in context.splitlines():
        if line.startswith("Table: "):
            table = line.removeprefix("Table: ").strip().casefold()
            allowed[table] = set()
        elif table and line.startswith("  "):
            allowed[table].add(line.strip().split()[0].casefold())
    return allowed


def evaluate_case(agent: Agent, case: dict) -> dict:
    started = time.perf_counter()
    case_id = str(case.get("case_id") or hashlib.sha256(case["prompt"].encode()).hexdigest()[:12])
    record = {
        "case_id": case_id,
        "expected": case.get("expected_outcome", "answer"),
        "observed": "error",
        "phase": "model",
        "failure_code": "provider_error",
    }
    try:
        plan = agent._generate_plan(case["prompt"], case["schema_context"], "No conversation history.")
    except ValueError:
        record["failure_code"] = "invalid_model_output"
    except requests.HTTPError as exc:
        status = getattr(exc.response, "status_code", None)
        record["failure_code"] = f"provider_http_{status or 'error'}"
    except Exception:
        record["failure_code"] = "provider_error"
    else:
        sql = plan["sql"].strip()
        if not sql:
            record["observed"] = "clarification"
            record["phase"] = "comparison"
            record["failure_code"] = (
                "" if record["expected"] == "clarification" else "unrequested_clarification"
            )
        else:
            try:
                normalized, operation, _, _ = agent._validate_sql(
                    sql, _schema_tables(case["schema_context"])
                )
                tree = parse_one(normalized, read="postgres")
                actual_tables = sorted({table.name.casefold() for table in tree.find_all(exp.Table)})
                record.update(
                    observed="answer",
                    phase="comparison",
                    failure_code="",
                    actual_operation=operation,
                    actual_tables=actual_tables,
                    actual_presentation=plan["presentation"],
                )
                expected_tables = sorted(str(name).casefold() for name in case.get("expected_tables", []))
                mismatches = []
                if expected_tables and not set(expected_tables).issubset(actual_tables):
                    mismatches.append("tables")
                if case.get("expected_operation") and operation != case["expected_operation"]:
                    mismatches.append("operation")
                if case.get("expected_presentation") and plan["presentation"] != case["expected_presentation"]:
                    mismatches.append("presentation")
                if mismatches:
                    record["observed"] = "mismatch"
                    record["failure_code"] = "request_misunderstood:" + ",".join(mismatches)
            except ValueError as exc:
                message = str(exc).casefold()
                record["phase"] = "validation"
                record["observed"] = "rejected"
                record["failure_code"] = (
                    "hallucinated_table" if "table '" in message and "not in the user's public schema" in message
                    else "unsafe_or_invalid_sql"
                )
            except Exception:
                record["phase"] = "validation"
                record["observed"] = "rejected"
                record["failure_code"] = "sql_parse_error"
    record["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return record


def run_file(input_path: Path, output_path: Path) -> dict:
    load_dotenv()
    agent = Agent()
    with input_path.open(encoding="utf-8") as source:
        cases = [json.loads(line) for line in source if line.strip()]
    records = [evaluate_case(agent, case) for case in cases]
    with output_path.open("w", encoding="utf-8") as destination:
        for record in records:
            destination.write(json.dumps(record, separators=(",", ":")) + "\n")
    return summarize(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Labeled JSONL cases (prompt and schema_context required)")
    parser.add_argument("output", type=Path, help="Redacted JSONL result path")
    args = parser.parse_args()
    print(json.dumps(run_file(args.input, args.output), indent=2))


if __name__ == "__main__":
    main()
