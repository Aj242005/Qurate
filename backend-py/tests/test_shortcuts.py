import pytest

from agents.agent import Agent
from agents.shortcuts import simple_request, greeting


def no_planner(*_args, **_kwargs):
    pytest.fail("Unexpected provider or history call")


def local_agent(schema):
    agent = Agent(api_key="testing", model="testing")
    agent._get_schema_context = lambda *_: schema
    agent._generate_plan = no_planner
    agent._embed_texts = no_planner
    agent._execute_and_get_columns = lambda *args: ([(3,)], ["row_count"])
    return agent


@pytest.mark.parametrize("prompt", ["hi how are you ?", "Hello!", "hey there"])
def test_greetings(prompt):
    assert greeting(prompt)


@pytest.mark.parametrize("prompt", [
    "hello, what are my sales?", "preview sales where id = 1", "help me track my todos due tomorrow",
    "show my tables and delete one", "count rows in secret", "show all sales; select 1", "preview",
])
def test_no_partial_or_ambiguous_match(prompt):
    assert not greeting(prompt)
    assert simple_request(prompt, ["sales"], None) is None


@pytest.mark.parametrize("prompt", [
    "help me track my todos", "make a task tracker",
    "Create a tasks table with an id, task description, completion status, due date, and priority",
])
def test_tracker_always_requires_review(prompt):
    agent = local_agent("No tables found in this database.")
    result = agent.execute_agent_query(prompt, object(), "db", chat_history=no_planner)
    assert result.status == 200 and result.anotherValid["type"] == "confirmation"
    assert result.anotherValid["response"]["action"] == "create_table"
    sql = result.anotherValid["_pending_sql"]
    assert agent._validate_sql(sql, {})[1] == "create_table"
    assert agent.execute_agent_query(prompt, object(), "db", schema_name="member").status == 403


@pytest.mark.parametrize("prompt", ["preview", "how many rows", "count rows in sales", "show all rows in sales"])
def test_selected_table_bypasses_planner(prompt):
    agent = local_agent("Table: sales\n  total numeric NULL")
    result = agent.execute_agent_query(prompt, object(), "db", chat_history=no_planner, selected_table="sales")
    assert result.status == 200 and result.anotherValid["type"] == "table"
    assert "sales" in result.anotherValid["_validated_sql"]


def test_deleted_table_never_uses_stale_selection():
    result = local_agent("No tables found.").execute_agent_query("show all", object(), "db", selected_table="gone")
    assert result.status == 400


def test_schema_listing_needs_no_embeddings_or_chat():
    agent = local_agent("Table: sales\n  total numeric NULL\nTable: tasks\n  task text NULL")
    result = agent.execute_agent_query("what tables do i have?", object(), "db", chat_history=no_planner)
    assert result.anotherValid["response"]["rows"] == [["sales"], ["tasks"]]
