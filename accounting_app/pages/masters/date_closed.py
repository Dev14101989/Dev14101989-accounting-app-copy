"""Master: Date Closed — set/clear the closed date per entity."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class DateClosedState(rx.State):
    items: list[dict] = []
    editing_id: int = 0
    editing_date: str = ""
    message: str = ""

    def load_data(self):
        client = get_client()
        if not client:
            return
        entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        settings_res = client.table("entity_close_settings").select("entity_id, closed_date").execute()
        settings = {r["entity_id"]: r.get("closed_date") or "" for r in (settings_res.data or [])}
        self.items = [
            {
                "id": e["id"],
                "name": e["name"],
                "closed_date": settings.get(e["id"], ""),
            }
            for e in entities
        ]

    def start_edit(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if item:
            raw = item["closed_date"]
            # Convert YYYY-MM-DD to DD/MM/YYYY for display
            if raw and "-" in raw and len(raw) == 10:
                p = raw.split("-")
                raw = f"{p[2]}/{p[1]}/{p[0]}"
            self.editing_date = raw
            self.editing_id = item_id
            self.message = ""

    def cancel_edit(self):
        self.editing_id = 0
        self.editing_date = ""

    def set_editing_date(self, v: str):
        self.editing_date = v

    def save_date(self, item_id: int):
        client = get_client()
        if not client:
            return
        raw = self.editing_date.strip()
        # Convert DD/MM/YYYY → YYYY-MM-DD for storage, or empty/None to clear
        db_date = None
        if raw:
            if "/" in raw and len(raw) == 10:
                p = raw.split("/")
                db_date = f"{p[2]}-{p[1]}-{p[0]}"
            elif "-" in raw and len(raw) == 10:
                db_date = raw
            else:
                self.message = "Invalid date format. Use DD/MM/YYYY."
                return
        try:
            client.table("entity_close_settings").upsert(
                {"entity_id": item_id, "closed_date": db_date},
                on_conflict="entity_id",
            ).execute()
            self.message = "Saved."
            self.editing_id = 0
            self.editing_date = ""
            self.load_data()
        except Exception as e:
            self.message = f"Error: {str(e)[:80]}"

    def clear_date(self, item_id: int):
        client = get_client()
        if not client:
            return
        try:
            client.table("entity_close_settings").upsert(
                {"entity_id": item_id, "closed_date": None},
                on_conflict="entity_id",
            ).execute()
            self.message = "Date cleared."
            self.editing_id = 0
            self.editing_date = ""
            self.load_data()
        except Exception as e:
            self.message = f"Error: {str(e)[:80]}"

    @rx.var
    def item_count(self) -> int:
        return len(self.items)


def _date_closed_row(item: dict, index: int) -> rx.Component:
    is_editing = DateClosedState.editing_id == item["id"]
    has_date = item["closed_date"] != ""
    return rx.table.row(
        rx.table.cell(
            rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"),
            text_align="center",
        ),
        rx.table.cell(
            rx.text(item["name"], font_size="13px", font_weight="500"),
        ),
        rx.table.cell(
            rx.cond(
                is_editing,
                rx.input(
                    value=DateClosedState.editing_date,
                    on_change=DateClosedState.set_editing_date,
                    placeholder="DD/MM/YYYY",
                    size="2",
                    width="160px",
                    font_family="'JetBrains Mono', monospace",
                ),
                rx.cond(
                    has_date,
                    rx.badge(item["closed_date"], color_scheme="red", size="2", variant="soft"),
                    rx.text("—", color="#9CA3AF", font_size="13px"),
                ),
            ),
        ),
        rx.table.cell(
            rx.cond(
                is_editing,
                rx.hstack(
                    rx.button("Save", on_click=DateClosedState.save_date(item["id"]), size="1", color_scheme="blue"),
                    rx.button("Clear Date", on_click=DateClosedState.clear_date(item["id"]), size="1", color_scheme="red", variant="outline"),
                    rx.button("Cancel", on_click=DateClosedState.cancel_edit, size="1", variant="outline"),
                    spacing="2",
                ),
                rx.button("Edit", on_click=DateClosedState.start_edit(item["id"]), size="1", variant="outline"),
            ),
            text_align="center",
        ),
        _hover={"bg": "#F7F8FA"},
    )


def date_closed_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(
                    rx.text("DC", font_weight="700", font_size="10px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg="linear-gradient(135deg, #E5484D, #F76B15)",
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.heading("Date Closed", size="4"),
                    rx.text(DateClosedState.item_count, " entities", font_size="11px", color="#9CA3AF"),
                ),
                spacing="3",
            ),
            rx.cond(
                DateClosedState.message != "",
                rx.badge(DateClosedState.message, color_scheme="green", size="2"),
                rx.fragment(),
            ),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(
                rx.text(
                    "Transactions dated on or before the closed date for an entity will be locked.",
                    font_size="12px", color="#6B7280", margin_bottom="16px",
                ),
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell("#", width="50px", text_align="center"),
                        rx.table.column_header_cell("Entity"),
                        rx.table.column_header_cell("Closed Date"),
                        rx.table.column_header_cell("Action", text_align="center", width="220px"),
                    )),
                    rx.table.body(rx.foreach(DateClosedState.items, lambda item, idx: _date_closed_row(item, idx))),
                    width="100%",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB",
                padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
            ),
            max_width="800px", margin="0 auto", padding="24px",
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=DateClosedState.load_data,
    ))
