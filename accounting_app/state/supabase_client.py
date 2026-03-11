"""
Supabase client — single connection used across the entire app.
Reads SUPABASE_URL and SUPABASE_ANON_KEY from .env file.
"""
import os
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")

if not SUPABASE_URL or not SUPABASE_KEY:
    print("WARNING: Supabase credentials not set. Check your .env file.")
    supabase: Client = None  # type: ignore
else:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


def get_client() -> Client:
    """Return the Supabase client instance."""
    return supabase
