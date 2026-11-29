from evals.report import summarize


def test_batch_report_identifies_root_causes_in_1000_cases():
    records = []
    for index in range(1000):
        record = {
            "case_id": f"synthetic-{index:04}",
            "expected": "answer",
            "observed": "answer",
            "phase": "complete",
            "failure_code": "",
            "latency_ms": index % 100,
        }
        if 0 <= index < 50:
            record.update(observed="rejected", phase="validation", failure_code="hallucinated_table")
        elif index < 100:
            record.update(observed="error", phase="execution", failure_code="unknown_column")
        elif index < 150:
            record.update(observed="error", phase="planning", failure_code="invalid_model_output")
        elif index < 200:
            record.update(observed="clarification", phase="planning", failure_code="request_misunderstood")
        records.append(record)

    result = summarize(records)
    assert result["total"] == 1000
    assert result["passed"] == 800
    assert result["failed"] == 200
    assert result["failure_codes"]["hallucinated_table"]["count"] == 50
    assert result["failure_codes"]["unknown_column"]["count"] == 50
    assert result["failure_codes"]["invalid_model_output"]["count"] == 50
    assert result["failure_codes"]["request_misunderstood"]["count"] == 50
    assert set(result["failure_phases"]) == {"validation", "execution", "planning"}
    assert len(result["failure_codes"]["hallucinated_table"]["case_ids_sample"]) == 20
