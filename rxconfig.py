import reflex as rx
import os

config = rx.Config(
    app_name="accounting_app",
    tailwind={},
    # API_URL must be set to Cloud Run service URL for production
    api_url=os.environ.get("API_URL", "http://localhost:8000"),
)
