from agents.agent import Agent
from evals.live_eval import evaluate_case


SCHEMA = "Table: sales\n  quarter text NOT NULL\n  revenue integer NULL\n\nTable: customers\n  name text NULL\n"


def test_live_eval_marks_hallucinated_table_and_redacts_sql_prompt():
    agent = Agent(api_key="test", model="test")
    agent._generate_plan = lambda *_args: {
        "sql": "SELECT * FROM phantom", "presentation": "table", "response_starter": "Here"
    }
    record = evaluate_case(agent, {
        "case_id": "hallucination-1", "prompt": "show phantom", "schema_context": SCHEMA,
        "expected_tables": ["sales"], "expected_presentation": "table",
    })
    assert record["failure_code"] == "hallucinated_table"
    assert "prompt" not in record and "sql" not in record


def test_live_eval_marks_valid_but_wrong_request_interpretation():
    agent = Agent(api_key="test", model="test")
    agent._generate_plan = lambda *_args: {
        "sql": "SELECT name FROM customers", "presentation": "table", "response_starter": "Here"
    }
    record = evaluate_case(agent, {
        "case_id": "misunderstood-1", "prompt": "revenue by quarter", "schema_context": SCHEMA,
        "expected_tables": ["sales"], "expected_presentation": "table",
    })
    assert record["observed"] == "mismatch"
    assert record["failure_code"] == "request_misunderstood:tables"


def test_live_eval_distinguishes_invalid_model_output_and_expected_clarification():
    agent = Agent(api_key="test", model="test")
    agent._generate_plan = lambda *_args: (_ for _ in ()).throw(ValueError("bad model JSON"))
    invalid = evaluate_case(agent, {"case_id": "bad-json", "prompt": "x", "schema_context": SCHEMA})
    assert invalid["failure_code"] == "invalid_model_output"

    agent._generate_plan = lambda *_args: {
        "sql": "", "presentation": "text", "response_starter": "Which quarter?"
    }
    expected_clarification = evaluate_case(agent, {
        "case_id": "clarify", "prompt": "unclear", "schema_context": SCHEMA,
        "expected_outcome": "clarification",
    })
    assert expected_clarification["observed"] == "clarification"
    assert expected_clarification["failure_code"] == ""
