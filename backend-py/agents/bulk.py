"""Compile explicit sample-data rules to one reviewable INSERT without an inference per row."""
from datetime import date, datetime, timedelta
import hashlib
import random
import re

from psycopg import sql as pgsql
import sqlglot
from sqlglot import exp

# Product limit shared with the INSERT validator.
MAX_ROWS = 100
_COUNT = re.compile(
    r"^\s*(?:please\s+)?(?:insert|add|populate|seed)\s+(?:exactly\s+)?(\d{1,8})\s+"
    r"(?:[\w-]+\s+){0,7}(?:rows?|records?|entries|students|customers|employees)\b", re.I
)
_FIELD = re.compile(r"(?im)^\s*[-*]?\s*([a-z][a-z0-9_]*)\s*:\s*([^\n]+)")
_DATE = r"(?:\d{1,2} [a-z]+ \d{4}|\d{4}-\d\d-\d\d)"
_BAND = re.compile(
    r"(\d{1,5})\s+\w+\s+(?:scoring|with \w+)\s+(?:between (\d+) and (\d+)|below (\d+))", re.I
)


class SampleError(ValueError):
    """A recognized rule is inconsistent. Do not improvise a replacement batch."""


def insert_count(text: str) -> int | None:
    match = _COUNT.match(text)
    return int(match[1]) if match else None


def _day(value: str) -> date:
    for fmt in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise SampleError("Please check the start and end dates.")


def _names(count: int, rng: random.Random) -> list[str]:
    first = [
        "Aarav Kabir Dev Ishaan Aditya Rohan Arjun Nikhil Vihaan Pranav Aryan Kunal Yash Sahil Ayaan Ravi Varun Siddharth Dhruv Veer Mohit Raj Anirudh Aman Karthik",
        "Aditi Siya Meera Ananya Kavya Neha Diya Riya Sneha Isha Nandini Tanvi Pooja Anika Zoya Tara Shreya Priya Nisha Avni Anjali Simran Aisha Swati Kriti",
    ]
    surnames = "Sharma Patel Nair Rao Gupta Singh Das Verma Kapoor Reddy Mehta Joshi Shah Iyer Khan Roy Menon Jain Desai Pillai Sen Naidu Thomas Ali Bose".split()
    names = []
    for i, group in enumerate(first):
        pool = [f"{name} {surname}" for name in group.split() for surname in surnames]
        names.extend(rng.sample(pool, (count + i) // 2))
    rng.shuffle(names)
    return names


def _numbers(low: int, high: int, count: int, bands, rng: random.Random):
    ranges = []
    for n, a, b, below in bands:
        start, end = (low, int(below) - 1) if below else (int(a), int(b))
        if not low <= start <= end <= high or any(start <= y and end >= x for _, x, y in ranges):
            raise SampleError("Use non-overlapping score ranges within the requested limits.")
        ranges.append((int(n), start, end))
    if not ranges:
        ranges = [(count, low, high)]
    if low > high or sum(n for n, _, _ in ranges) != count:
        raise SampleError(f"Please check the numeric ranges and make their counts add up to {count}.")
    values = [rng.randint(a, b) for n, a, b in ranges for _ in range(n)]
    rng.shuffle(values)
    return values


def sample_plan(text: str, tables: dict[str, list[str]], selected: str | None) -> dict | None:
    """Only handle explicit fictitious inserts with a rule for every column of one named table."""
    count = insert_count(text)
    if count is None or not re.search(r"\b(fictional|synthetic|sample|dummy|mock)\b", text, re.I):
        return None
    if not 1 <= count <= MAX_ROWS:
        raise SampleError(f"Choose between 1 and {MAX_ROWS} rows per insert.")
    fields = _FIELD.findall(text)
    if not fields:
        return None
    rules = {key.lower(): value.strip().rstrip(".") for key, value in fields}
    if len(fields) != len(rules):
        raise SampleError("Give one rule per column.")
    target = re.search(r"\binto\s+(?:(?:the|my|existing|table)\s+)*[\"'\x60]?([a-z][a-z0-9_]*)", text, re.I)
    name = target[1].lower() if target else selected
    if not name or not re.fullmatch("[a-z][a-z0-9_]{0,62}", name) or name not in tables:
        return None
    if selected and name != selected:
        raise SampleError("The requested table and the selected table differ. Select the intended table first.")
    types = {line.split()[0]: line.split()[1].lower() for line in tables[name]}
    if rules.keys() != types.keys():
        return None
    # Local, repeatable data makes an interrupted review safe to reconstruct.
    rng = random.Random(hashlib.sha256(text.encode()).digest())
    bands = _BAND.findall(text)
    generated, unique = {}, []
    for field, rule in rules.items():
        kind = types[field]
        sequence = re.fullmatch(r"(?:unique )?sequential (?:integers|ids|numbers) from (\d{1,10}) to (\d{1,10})", rule, re.I)
        period = re.search(fr"\bbetween ({_DATE}) and ({_DATE})$", rule, re.I)
        choices = re.search(r"\bequally across (.+?)(?:,\s*with (\d+) \w+ per \w+)?$", rule, re.I)
        numeric = re.fullmatch(r"random integers between (\d{1,10}) and (\d{1,10})", rule, re.I)
        if sequence and kind in ("integer", "smallint", "bigint"):
            start, end = map(int, sequence.groups())
            if end - start + 1 != count:
                raise SampleError(f"The sequential ID range must contain exactly {count} values.")
            values = list(range(start, end + 1))
            unique.append(field)
        elif period and kind in ("timestamp", "date"):
            start, end = map(_day, period.groups())
            days = (end - start).days + 1
            slots = 600 if kind == "timestamp" else 1
            if days * slots < count:
                raise SampleError("Widen the date range to fit the requested unique dates or times.")
            values = []
            for index in rng.sample(range(days * slots), count):
                day = start + timedelta(days=index // slots)
                values.append(day.isoformat() if slots == 1 else f"{day} {8 + index % slots // 60:02}:{index % 60:02}:00")
        elif numeric and kind in ("integer", "smallint", "bigint", "numeric"):
            values = _numbers(int(numeric[1]), int(numeric[2]), count, bands, rng)
            bands = []
        elif choices and kind in ("text", "character"):
            labels = [s.strip() for s in re.split(r",\s*(?:and\s+)?|\s+and\s+", choices[1])]
            if any(not re.fullmatch(r"[\w -]{1,60}", s) for s in labels):
                return None
            if len(set(labels)) != len(labels) or count % len(labels) or (choices[2] and int(choices[2]) * len(labels) != count):
                raise SampleError("Check that the distinct categories and per-category counts match the total.")
            values = labels * (count // len(labels))
            rng.shuffle(values)
        elif re.search(r"\bindian (?:full )?names\b", rule, re.I) and kind in ("text", "character"):
            values = _names(count, rng)
            unique.append(field)
        else:
            return None
        generated[field] = values
    if bands:
        return None
    rows = [exp.Tuple(expressions=[exp.convert(value) for value in row]) for row in zip(*generated.values())]
    statement = exp.Insert(
        this=exp.Schema(this=exp.to_table(name), expressions=[exp.to_identifier(k) for k in generated]),
        expression=exp.Values(expressions=rows),
    )
    return {"sql": statement.sql(dialect="postgres"), "presentation": "text",
            "response_starter": "Review the sample data.", "unique_columns": unique}


def check_conflicts(cursor, schema: str, table: str, sql: str, unique: list[str]) -> None:
    """Check the exact reviewed values under the workspace lock with current role permissions."""
    statement = sqlglot.parse_one(sql, read="postgres")
    columns = [c.name for c in statement.this.expressions]
    for field in unique:
        index = columns.index(field)
        values = [row.expressions[index].this for row in statement.expression.expressions]
        cursor.execute(pgsql.SQL("SELECT EXISTS (SELECT FROM {} WHERE {}::text = ANY(%s::text[]))").format(
            pgsql.Identifier(schema, table), pgsql.Identifier(field)), (values,))
        if cursor.fetchone()[0]:
            raise SampleError(f"Some {field} values already exist in {table}. Choose a new range or different values.")
