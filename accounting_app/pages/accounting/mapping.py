"""Transaction Mapping page — placeholder."""
import reflex as rx
from accounting_app.components.sidebar import layout


def transaction_mapping_page() -> rx.Component:
    return layout(
        rx.box(
            rx.hstack(
                rx.heading("Transaction Mapping", size="4"),
                padding="12px 32px",
                bg="white",
                border_bottom="1px solid #E1E5EE",
            ),
            rx.center(
                rx.vstack(
                    rx.icon("construction", size=48, color="#94A3B8"),
                    rx.heading("Transaction Mapping", size="5"),
                    rx.text("This page will be built next.", color="#94A3B8"),
                    spacing="4",
                    align="center",
                    padding="80px",
                ),
            ),
            min_height="100vh",
            bg="#F4F6F9",
        )
    )
