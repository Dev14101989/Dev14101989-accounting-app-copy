"""Mark Void page — placeholder."""
import reflex as rx
from accounting_app.components.sidebar import layout


def mark_void_page() -> rx.Component:
    return layout(
        rx.box(
            rx.hstack(
                rx.heading("Mark Void", size="4"),
                padding="12px 32px",
                bg="white",
                border_bottom="1px solid #E2E5EB",
            ),
            rx.center(
                rx.vstack(
                    rx.icon("construction", size=48, color="#9CA3AF"),
                    rx.heading("Mark Void", size="5"),
                    rx.text("This page will be built next.", color="#9CA3AF"),
                    spacing="4",
                    align="center",
                    padding="80px",
                ),
            ),
            min_height="100vh",
            bg="#F7F8FA",
        )
    )
