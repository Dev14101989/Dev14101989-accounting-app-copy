import reflex as rx
import os

config = rx.Config(
    app_name="accounting_app",
    tailwind={},
    api_url=os.environ.get(
        "API_URL",
        "https://accounting-app-681772008301.asia-south1.run.app"
    ),
)
