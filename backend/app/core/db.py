from app.core.supabase import supabase


def get_one(table: str, value, column: str = "id"):
    """Return the first row where `column == value`, or None."""
    rows = (
        supabase.table(table).select("*").eq(column, str(value)).limit(1).execute().data
    )
    return rows[0] if rows else None


def is_conflict(exc: Exception) -> bool:
    """True if a DB error is a unique-constraint violation."""
    msg = str(exc).lower()
    return "23505" in msg or "duplicate" in msg or "unique" in msg
