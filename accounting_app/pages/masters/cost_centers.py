"""Master: Cost Centers — edit only, no add new."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class CostCentersState(rx.State):
    items: list[dict] = []
    editing_ids: list[int] = []
    filter_text: str = ""
    sort_asc: bool = True

    def load_data(self):
        client = get_client()
        if client:
            res = client.table("cost_center").select("id, name").order("name").execute()
            self.items = res.data or []

    def start_edit(self, item_id: int):
        if item_id not in self.editing_ids:
            self.editing_ids = self.editing_ids + [item_id]

    def cancel_edit(self, item_id: int):
        self.editing_ids = [i for i in self.editing_ids if i != item_id]
        self.load_data()

    def update_name(self, item_id: int, val: str):
        self.items = [{**i, "name": val} if i["id"] == item_id else i for i in self.items]

    def save_row(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item or not item["name"].strip():
            return rx.window_alert("Cost Centers name cannot be empty.")
        client = get_client()
        if client:
            client.table("cost_center").update({"name": item["name"].strip()}).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def set_filter(self, value: str):
        self.filter_text = value

    def toggle_sort(self):
        self.sort_asc = not self.sort_asc

    @rx.var
    def filtered_items(self) -> list[dict]:
        data = self.items
        if self.filter_text:
            ft = self.filter_text.lower()
            data = [i for i in data if ft in i["name"].lower()]
        return sorted(data, key=lambda i: i["name"].lower(), reverse=not self.sort_asc)

    @rx.var
    def edit_count(self) -> int:
        return len(self.editing_ids)


def _row_cost_centers_page(item: dict, index: int) -> rx.Component:
    is_editing = CostCentersState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.cond(
            is_editing,
            rx.input(value=item["name"], on_change=lambda val: CostCentersState.update_name(item["id"], val), placeholder="Cost center name...", font_weight="500", font_size="13px"),
            rx.text(item["name"], font_size="13px", font_weight="500"),
        )),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=CostCentersState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=CostCentersState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=CostCentersState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def cost_centers_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("CC", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #7C3AED, #4361EE)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Cost Centers", size="4"), rx.text(CostCentersState.filtered_items.length(), " items", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            rx.cond(CostCentersState.edit_count > 0, rx.badge(CostCentersState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter...", value=CostCentersState.filter_text, on_change=CostCentersState.set_filter, width="300px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=CostCentersState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("Action", width="120px", text_align="center"),
                )),
                rx.table.body(rx.foreach(CostCentersState.filtered_items, lambda item, idx: _row_cost_centers_page(item, idx))),
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
        ), max_width="700px", margin="0 auto", padding="24px"),
        min_height="100vh", bg="#F4F6F9", on_mount=CostCentersState.load_data,
    ))
