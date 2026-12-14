"""Lazily-created Supabase client.

Importing this module never touches the network or requires credentials, which
keeps imports (and tests) side-effect free. The real client is built on first use.
"""
from supabase import create_client

from app.core import config


class _LazySupabase:
    def __init__(self):
        self._client = None

    def _get(self):
        if self._client is None:
            if not config.SUPABASE_URL or not config.SUPABASE_SERVICE_ROLE_KEY:
                raise RuntimeError(
                    "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set "
                    "(copy backend/.env.example to backend/.env)."
                )
            self._client = create_client(
                config.SUPABASE_URL, config.SUPABASE_SERVICE_ROLE_KEY
            )
        return self._client

    def table(self, name: str):
        return self._get().table(name)


supabase = _LazySupabase()
