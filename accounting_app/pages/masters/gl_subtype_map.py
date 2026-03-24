"""Master: GL SubType Display Name Map — maps GL SubType 1-4 to display names."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class GLSubTypeMapState(rx.State):
    items: list[dict] = []
    editing_ids: list[int] = []

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("gl_subtype_display_name_map").select("id, name").order("id").execute()
        existing = res.data or []
        existing_ids = [r["id"] for r in existing]
        for i in range(1, 5):
            if i not in existing_ids:
                client.table("gl_subtype_display_name_map").insert({"id": i, "name": f"GL SubType {i}"}).execute()
        res = client.table("gl_subtype_display_name_map").select("id, name").order("id").limit(4).execute()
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
            return rx.window_alert("Display name cannot be empty.")
        client = get_client()
        if client:
            client.table("gl_subtype_display_name_map").update({"name": item["name"].strip()}).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]


def _map_row(item: dict, index: int) -> rx.Component:
    is_editing = GLSubTypeMapState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(
            rx.badge(rx.text("SubType ", item["id"]), color_scheme="green", size="1"),
            text_align="center",
        ),
        rx.table.cell(rx.cond(
            is_editing,
            rx.input(value=item["name"], on_change=lambda val: GLSubTypeMapState.update_name(item["id"], val), placeholder="Display name...", font_weight="500", font_size="13px"),
            rx.text(item["name"], font_size="13px", font_weight="500"),
        )),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=GLSubTypeMapState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=GLSubTypeMapState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=GLSubTypeMapState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def gl_subtype_map_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("GSM", font_weight="700", font_size="9px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #059669, #4361EE)", display="flex", align_items="center", justify_content="center"),
                rx.box(
                    rx.heading("GL SubType Display Name Map", size="4"),
                    rx.text("Set display names for GL SubType 1–4 columns", font_size="11px", color="#94A3B8"),
                ),
                spacing="3",
            ),
            padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.text("Each row defines the display label for the corresponding GL SubType column in Chart of Accounts and other pages.", font_size="13px", color="#5C6475", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("Column", width="120px", text_align="center"),
                    rx.table.column_header_cell("Display Name"),
                    rx.table.column_header_cell("Action", width="120px", text_align="center"),
                )),
                rx.table.body(rx.foreach(GLSubTypeMapState.items, lambda item, idx: _map_row(item, idx))),
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
        ), max_width="700px", margin="0 auto", padding="24px"),
        min_height="100vh", bg="#F4F6F9", on_mount=GLSubTypeMapState.load_data,
    ))
