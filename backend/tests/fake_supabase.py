"""A tiny in-memory stand-in for the supabase-py query builder.

It supports exactly the calls FeedChain makes (select / insert / update / eq /
neq / gt / in_ / order / limit / execute, plus the `food_posts(*)` join) and
enforces the same unique constraints as schema.sql, so tests can verify
race-condition behaviour without a network or a real database.
"""
import copy
import uuid
from datetime import datetime, timezone


class FakeResponse:
    def __init__(self, data):
        self.data = data


def _norm(v):
    """Compare timestamps as datetimes when possible."""
    if isinstance(v, str):
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return v
    return v


class FakeDB:
    def __init__(self):
        self.tables = {n: [] for n in ("users", "food_posts", "claims", "pickup_verification")}

    def table(self, name):
        return FakeQuery(self, name)


class FakeQuery:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.op = "select"
        self.payload = None
        self.filters = []
        self._order = None
        self._limit = None
        self._join = False

    # ---- builders
    def select(self, cols="*"):
        self.op = "select"
        self._join = "food_posts(" in cols
        return self

    def insert(self, row):
        self.op, self.payload = "insert", row
        return self

    def update(self, values):
        self.op, self.payload = "update", values
        return self

    def eq(self, col, val):
        self.filters.append(lambda r: r.get(col) == val)
        return self

    def neq(self, col, val):
        self.filters.append(lambda r: r.get(col) != val)
        return self

    def gt(self, col, val):
        self.filters.append(lambda r: _norm(r.get(col)) > _norm(val))
        return self

    def in_(self, col, vals):
        self.filters.append(lambda r: r.get(col) in vals)
        return self

    def order(self, col, desc=False):
        self._order = (col, desc)
        return self

    def limit(self, n):
        self._limit = n
        return self

    # ---- execution
    def _rows(self):
        return self.db.tables[self.name]

    def _matches(self):
        return [r for r in self._rows() if all(f(r) for f in self.filters)]

    def execute(self):
        if self.op == "insert":
            return FakeResponse([self._do_insert()])
        if self.op == "update":
            rows = self._matches()
            for r in rows:
                r.update(copy.deepcopy(self.payload))
            return FakeResponse(copy.deepcopy(rows))

        rows = copy.deepcopy(self._matches())
        if self._order:
            col, desc = self._order
            rows.sort(key=lambda r: (r.get(col) is None, str(r.get(col))), reverse=desc)
        if self._limit is not None:
            rows = rows[: self._limit]
        if self._join:
            posts = {p["id"]: p for p in self.db.tables["food_posts"]}
            for r in rows:
                r["food_posts"] = copy.deepcopy(posts.get(r["food_post_id"]))
        return FakeResponse(rows)

    def _do_insert(self):
        row = copy.deepcopy(self.payload)
        row.setdefault("id", str(uuid.uuid4()))
        row.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        rows = self._rows()
        dup = Exception('duplicate key value violates unique constraint (code 23505)')
        if self.name == "users" and row.get("email"):
            if any(r.get("email") == row["email"] for r in rows):
                raise dup
        if self.name == "claims":
            # partial unique index: one non-cancelled claim per food post
            if any(
                r["food_post_id"] == row["food_post_id"] and r["status"] != "CANCELLED"
                for r in rows
            ):
                raise dup
        rows.append(row)
        return copy.deepcopy(row)
