"""Create an admin account (admins cannot self-register).

Usage (from backend/):  python scripts/create_admin.py admin@example.com 'StrongPassword123'
"""
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.security import hash_password  # noqa: E402
from app.core.supabase import supabase  # noqa: E402


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: python scripts/create_admin.py <email> <password>")
    email, password = sys.argv[1].strip().lower(), sys.argv[2]
    if len(password) < 8:
        sys.exit("password must be at least 8 characters")
    supabase.table("users").insert(
        {
            "id": str(uuid.uuid4()),
            "email": email,
            "role": "admin",
            "verified": True,
            "password_hash": hash_password(password),
        }
    ).execute()
    print(f"Admin created: {email}")


if __name__ == "__main__":
    main()
