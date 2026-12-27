from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest

from agents.agent import Agent


PROMPT = (Path(__file__).parent / "fixtures" / "student_marks.txt").read_text(encoding="utf-8")
SCHEMA = """Table: students_marks
  student_id integer NOT NULL
  student_name text NULL
  subject character varying NULL
  marks integer NULL
  marked_at timestamp without time zone NULL
"""


def agent():
    planner = Agent(api_key="test", model="test")
    planner._get_schema_context = lambda *args: SCHEMA
    planner._generate_plan = lambda *args, **kwargs: pytest.fail("Unnecessary provider request")
    return planner


def ask(planner, prompt=PROMPT, **kwargs):
    return planner.execute_agent_query(prompt, object(), "test", **kwargs)


@pytest.mark.parametrize("scope", ["public", "assigned_view"])
def test_full_student_prompt(scope):
    response = ask(agent(), schema_name=scope,
                   chat_history=lambda: pytest.fail("Unexpected conversation lookup"))
    assert response.status == 200
    plan = response.anotherValid
    assert plan["type"] == "confirmation"
    assert plan["response"]["action"] == "insert_rows"
    assert plan["response"]["message"] == "Add 50 rows to table 'students_marks'?"
    assert plan["_unique_columns"] == ["student_id", "student_name"]
    preview = plan["response"]["preview"]
    rows = preview["rows"]
    assert [int(row[0]) for row in rows] == list(range(1, 51))
    assert len(set(row[1] for row in rows)) == 50
    assert Counter(row[2].strip("'") for row in rows) == dict.fromkeys(
        ["Mathematics", "Physics", "Chemistry", "English", "Computer Science"], 10)
    dates = [datetime.fromisoformat(row[4].strip("'")) for row in rows]
    assert len(set(dates)) == 50 and min(dates) >= datetime(2026,11,1) and max(dates) < datetime(2026,12,26)
    scores = [int(row[3]) for row in rows]
    assert [sum(low <= v <= high for v in scores) for low, high in
            [(90,100), (75,89), (60,74), (40,59), (15,39)]] == [5,10,15,12,8]
    assert ask(agent(), selected_table="students_marks").anotherValid["_pending_sql"] == plan["_pending_sql"]
    assert Agent._validate_sql(plan["_pending_sql"], {"students_marks": set(preview["columns"])}, scope)[1] == "insert_rows"


@pytest.mark.parametrize("old,new", [
    ("1 to 50", "1 to 49"), ("10 students per", "9 students per"),
    ("8 students scoring", "10 students scoring"), ("40 and 59", "40 and 60"),
    ("Insert 50", "Insert 101"), ("1 November", "31 November"), ("25 December", "25 October"),
])
def test_invalid_requirements_never_become_an_insert(old,new):
    response = ask(agent(), PROMPT.replace(old,new))
    assert response.status == 422 and "_pending_sql" not in response.anotherValid


def test_sample_generation_works_on_other_tables():
    planner = agent()
    planner._get_schema_context = lambda *_: "Table: readings\n  id integer NOT NULL\n  value numeric NULL"
    response = ask(planner, """Add 4 synthetic records into readings.
- id: sequential integers from 3 to 6
- value: random integers between 1 and 100""")
    assert len(response.anotherValid["response"]["preview"]["rows"]) == 4


def test_unsupported_column_does_not_fabricate_permission():
    planner = agent()
    planner._get_schema_context = lambda *_: "Table: students_marks\n  student_id integer NOT NULL"
    planner._generate_plan = lambda *args, **kwargs: {"sql": "", "response_starter":"Which visible columns?"}
    assert ask(planner).anotherValid["response"] == "Which visible columns?"


def test_no_sql_promise_retried_once_and_fails_clearly():
    calls = []
    def incomplete(*args, **kwargs):
        calls.append(kwargs)
        return {"sql": "", "response_starter": "I will verify the schema and insert the records."}
    planner = agent()
    planner._generate_plan = incomplete
    response = ask(planner, "Insert 4 records into students_marks")
    assert len(calls) == 2 and calls[-1]["correction"]
    assert response.status == 422 and "Nothing was changed" in response.anotherValid["response"]


def test_missing_plan_can_be_repaired_but_still_needs_approval():
    planner = agent()
    planner._generate_plan = lambda *args, **kwargs: {
        "sql":"INSERT INTO students_marks (student_id) VALUES (1),(2)" if kwargs.get("correction") else "",
        "response_starter":"I will do that."
    }
    result = ask(planner, "Insert 2 records into students_marks")
    assert result.anotherValid["type"] == "confirmation"


@pytest.mark.parametrize("sql", ["DELETE FROM students_marks", "SELECT * FROM students_marks",
                                  "INSERT INTO students_marks (student_id) VALUES (1)"])
def test_wrong_statement_or_partial_batch_not_offered(sql):
    planner = agent()
    planner._generate_plan = lambda *args, **kwargs: {"sql": sql, "response_starter": "Here you go."}
    response = ask(planner, "Insert 50 records into students_marks")
    assert response.status == 422 and "_pending_sql" not in response.anotherValid
