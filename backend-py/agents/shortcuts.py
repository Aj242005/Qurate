"""Exact, inexpensive intents. SQL plans always pass through the normal validator."""
import re


def normalized(text: str) -> str:
    return " ".join(text.lower().strip(" \n\t.?!").split()).removeprefix("please ")


def greeting(text: str) -> str | None:
    if re.fullmatch(r"(?:hi|hello|hey)(?: there)?(?:,? how are you)?", normalized(text)):
        return "Hi! I can show your tables, answer questions about your data or help you set up a tracker."
    return None


def simple_request(text: str, names: list[str], selected: str | None):
    """Return either a typed answer or a candidate plan. Never guess an identifier."""
    text = normalized(text)
    if re.fullmatch(r"(?:(?:show|list)(?: me)?(?: all)?(?: my| the)? tables(?: in (?:my|the) database)?|what tables do i have|what tables are (?:there|in my database))", text):
        if not names:
            return {"type": "text", "response": "You have no tables here yet. Import a spreadsheet or ask me to create a table."}
        return {"type": "table", "starter": "Here are the tables and views you can access.",
                "response": {"columns": ["table_name"], "rows": [[name] for name in names]}}
    if re.fullmatch(r"(?:(?:help me |start )?track(?:ing)? (?:my )?(?:to[ -]?dos?|tasks)|(?:create|make|build)(?: a)? (?:tasks?|todo) (?:table|tracker)(?: with an id, task description, completion status, due date, and priority)?)", text):
        existing = [n for n in names if n in ("tasks", "todos", "todo", "task")]
        if not existing and not selected:
            target = "todos" if "todo" in text else "tasks"
            return {"sql": f"CREATE TABLE {target} (id SERIAL PRIMARY KEY, title TEXT NOT NULL, "
                           "description TEXT, completed BOOLEAN DEFAULT FALSE, due_date DATE, "
                           "priority TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
                    "presentation": "text", "response_starter": "Review your task tracker."}
        if len(existing) == 1 and ("track " in text or "tracking " in text) and selected in (None, existing[0]):
            text = "show all rows in " + existing[0]
    match = re.fullmatch(r"(count rows|how many rows(?: are there| are)?|show(?: me)?(?: all)? rows|preview|show all|show me all my|show my)(?: (?:in|from))?(?: the)?(?: table)?(?: ([a-z_][a-z_0-9]*))?", text)
    if not match:
        return None
    action, name = match.groups()
    if not name or name in ("this", "it"):
        name = selected
    if name not in names or not re.fullmatch(r"[a-z_][a-z_0-9]*", name) or (selected and name != selected):
        return None
    count = action.startswith(("count", "how many"))
    return {"sql": f'SELECT COUNT(*) AS row_count FROM "{name}"' if count else f'SELECT * FROM "{name}" LIMIT 100',
            "presentation": "table",
            "response_starter": f"Row count for {name}." if count else f"Up to 100 rows from {name}."}
