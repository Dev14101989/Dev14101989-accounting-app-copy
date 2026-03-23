"""Master: Period Closed — set/clear the closed period per entity."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


# Generate period options: Apr-2020 through Mar-2028
def _gen_periods() -> list[str]:
    months = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
    result = []
    for y in range(2020, 2028):
        for m in months:
            result.append(f"{m}-{y if m not in ('Jan','Feb','Mar') else y+1}")
    return result


PERIOD_OPTIONS = _gen_periods()


class PeriodClosedState(rx.State):
    items: list[dict] = []
    editing_id: int = 0
    editing_period: str = ""
    message: str = ""

    def load_data(self):
        client = get_client()
        if not client:
            return
        entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        settings_res = client.table("entity_close_settings").select("entity_id, closed_period").execute()
        settings = {r["entity_id"]: r.get("closed_period") or "" for r in (settings_res.data or [])}
        self.items = [
            {
                "id": e["id"],
                "name": e["name"],
                "closed_period": settings.get(e["id"], ""),
            }
            for e in entities
        ]

    def start_edit(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if item:
            self.editing_period = item["closed_period"]
            self.editing_id = item_id
            self.message = ""

    def cancel_edit(self):
        self.editing_id = 0
        self.editing_period = ""

    def set_editing_period(self, v: str):
        self.editing_period = v

    def save_period(self, item_id: int):
        client = get_client()
        if not client:
            return
        period = self.editing_period.strip() or None
        try:
            client.table("entity_close_settings").upsert(
                {"entity_id": item_id, "closed_period": period},
                on_conflict="entity_id",
            ).execute()
            self.message = "Saved."
            self.editing_id = 0
            self.editing_period = ""
            self.load_data()
        except Exception as e:
            self.message = f"Error: {str(e)[:80]}"

    def clear_period(self, item_id: int):
        client = get_client()
        if not client:
            return
        try:
            client.table("entity_close_settings").upsert(
                {"entity_id": item_id, "closed_period": None},
                on_conflict="entity_id",
            ).execute()
            self.message = "Period cleared."
            self.editing_id = 0
            self.editing_period = ""
            self.load_data()
        except Exception as e:
            self.message = f"Error: {str(e)[:80]}"

    @rx.var
    def item_count(self) -> int:
        return len(self.items)

    @rx.var
    def period_options(self) -> list[str]:
        return PERIOD_OPTIONS


def _period_closed_row(item: dict, index: int) -> rx.Component:
    is_editing = PeriodClosedState.editing_id == item["id"]
    has_period = item["closed_period"] != ""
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
                rx.select(
                    PeriodClosedState.period_options,
                    value=PeriodClosedState.editing_period,
                    on_change=PeriodClosedState.set_editing_period,
                    placeholder="Select period...",
                    size="2",
                ),
                rx.cond(
                    has_period,
                    rx.badge(item["closed_period"], color_scheme="orange", size="2", variant="soft"),
                    rx.text("—", color="#9CA3AF", font_size="13px"),
                ),
            ),
        ),
        rx.table.cell(
            rx.cond(
                is_editing,
                rx.hstack(
                    rx.button("Save", on_click=PeriodClosedState.save_period(item["id"]), size="1", color_scheme="blue"),
                    rx.button("Clear Period", on_click=PeriodClosedState.clear_period(item["id"]), size="1", color_scheme="red", variant="outline"),
                    rx.button("Cancel", on_click=PeriodClosedState.cancel_edit, size="1", variant="outline"),
                    spacing="2",
                ),
                rx.button("Edit", on_click=PeriodClosedState.start_edit(item["id"]), size="1", variant="outline"),
            ),
            text_align="center",
        ),
        _hover={"bg": "#F7F8FA"},
    )


def period_closed_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(
                    rx.text("PC", font_weight="700", font_size="10px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg="linear-gradient(135deg, #F76B15, #F5A623)",
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.heading("Period Closed", size="4"),
                    rx.text(PeriodClosedState.item_count, " entities", font_size="11px", color="#9CA3AF"),
                ),
                spacing="3",
            ),
            rx.cond(
                PeriodClosedState.message != "",
                rx.badge(PeriodClosedState.message, color_scheme="green", size="2"),
                rx.fragment(),
            ),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(
                rx.text(
                    "Transactions in a period on or before the closed period for an entity will be locked.",
                    font_size="12px", color="#6B7280", margin_bottom="16px",
                ),
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell("#", width="50px", text_align="center"),
                        rx.table.column_header_cell("Entity"),
                        rx.table.column_header_cell("Closed Period"),
                        rx.table.column_header_cell("Action", text_align="center", width="240px"),
                    )),
                    rx.table.body(rx.foreach(PeriodClosedState.items, lambda item, idx: _period_closed_row(item, idx))),
                    width="100%",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB",
                padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
            ),
            max_width="800px", margin="0 auto", padding="24px",
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=PeriodClosedState.load_data,
    ))
