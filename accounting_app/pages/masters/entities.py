"""Master: Entities — edit + add new."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class EntitiesState(rx.State):
    items: list[dict] = []
    editing_ids: list[int] = []
    filter_text: str = ""
    sort_asc: bool = True

    def load_data(self):
        client = get_client()
        if client:
            res = client.table("entity").select("id, name").order("name").execute()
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
            return rx.window_alert("Entity name cannot be empty.")
        client = get_client()
        if client:
            client.table("entity").update({"name": item["name"].strip()}).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def add_new(self):
        client = get_client()
        if client:
            import time; res = client.table("entity").insert({"name": f"New Entity {int(time.time()) % 100000}"}).execute()
            if res.data:
                new_id = res.data[0]["id"]
                self.items = [res.data[0]] + self.items
                self.editing_ids = self.editing_ids + [new_id]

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


def _entity_row(item: dict, index: int) -> rx.Component:
    is_editing = EntitiesState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.cond(
            is_editing,
            rx.input(value=item["name"], on_change=lambda val: EntitiesState.update_name(item["id"], val), placeholder="Entity name...", font_weight="500", font_size="13px"),
            rx.text(item["name"], font_size="13px", font_weight="500"),
        )),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=EntitiesState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=EntitiesState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=EntitiesState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def entities_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("EN", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #6E56CF, #4F6EF7)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Entities", size="4"), rx.text(EntitiesState.filtered_items.length(), " entities", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(EntitiesState.edit_count > 0, rx.badge(EntitiesState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
                rx.button("+ Add New", on_click=EntitiesState.add_new, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter...", value=EntitiesState.filter_text, on_change=EntitiesState.set_filter, width="300px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=EntitiesState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("Action", width="120px", text_align="center"),
                )),
                rx.table.body(rx.foreach(EntitiesState.filtered_items, lambda item, idx: _entity_row(item, idx))),
            ),
            bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
        ), max_width="700px", margin="0 auto", padding="24px"),
        min_height="100vh", bg="#F7F8FA", on_mount=EntitiesState.load_data,
    ))
