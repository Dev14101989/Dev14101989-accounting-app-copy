"""Master: GL Types — drill-down page.
Landing: shows 4 cards (GL Type 1-4) with display names from map table.
Click a card: shows values from that gl_type_N table with edit + add new.
"""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class GLTypesState(rx.State):
    # Which sub-table is selected (0 = landing, 1-4 = specific table)
    selected: int = 0

    # Display names from gl_type_display_name_map (index 0=unused, 1=type1, 2=type2...)
    display_names: list[str] = ["", "GL Type 1", "GL Type 2", "GL Type 3", "GL Type 4"]

    # Values for the currently selected table
    items: list[dict] = []
    editing_ids: list[int] = []
    filter_text: str = ""
    sort_asc: bool = True

    def load_data(self):
        """Load display names on mount."""
        client = get_client()
        if not client:
            return
        # Load display name map
        res = client.table("gl_type_display_name_map").select("id, name").order("id").execute()
        names = [""]  # index 0 unused
        for i in range(1, 5):
            row = next((r for r in (res.data or []) if r["id"] == i), None)
            if row:
                names.append(row["name"])
            else:
                names.append(f"GL Type {i}")
        self.display_names = names

    def select_type(self, type_num: int):
        """Drill into a specific GL Type table."""
        self.selected = type_num
        self.filter_text = ""
        self.editing_ids = []
        self._load_type_values()

    def go_back(self):
        self.selected = 0
        self.items = []
        self.editing_ids = []

    def _load_type_values(self):
        client = get_client()
        if client and self.selected > 0:
            table = f"gl_type_{self.selected}"
            res = client.table(table).select("id, name").order("name").execute()
            self.items = res.data or []

    def start_edit(self, item_id: int):
        if item_id not in self.editing_ids:
            self.editing_ids = self.editing_ids + [item_id]

    def cancel_edit(self, item_id: int):
        self.editing_ids = [i for i in self.editing_ids if i != item_id]
        self._load_type_values()

    def update_name(self, item_id: int, val: str):
        self.items = [{**i, "name": val} if i["id"] == item_id else i for i in self.items]

    def save_row(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item or not item["name"].strip():
            return rx.window_alert("Name cannot be empty.")
        client = get_client()
        if client:
            table = f"gl_type_{self.selected}"
            client.table(table).update({"name": item["name"].strip()}).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def add_new(self):
        client = get_client()
        if client and self.selected > 0:
            table = f"gl_type_{self.selected}"
            import time; res = client.table(table).insert({"name": f"New {int(time.time()) % 100000}"}).execute()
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

    @rx.var
    def selected_title(self) -> str:
        if self.selected > 0 and self.selected < len(self.display_names):
            return self.display_names[self.selected]
        return ""

    @rx.var
    def is_landing(self) -> bool:
        return self.selected == 0


def _type_row(item: dict, index: int) -> rx.Component:
    is_editing = GLTypesState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.cond(
            is_editing,
            rx.input(value=item["name"], on_change=lambda val: GLTypesState.update_name(item["id"], val), placeholder="Type name...", font_weight="500", font_size="13px"),
            rx.text(item["name"], font_size="13px", font_weight="500"),
        )),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=GLTypesState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=GLTypesState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=GLTypesState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def _landing_card(num: int, label: str) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.text(str(num), font_weight="700", font_size="16px", color="white"),
                width="44px", height="44px", border_radius="10px",
                bg="linear-gradient(135deg, #4F6EF7, #6E56CF)",
                display="flex", align_items="center", justify_content="center",
            ),
            rx.box(
                rx.text(f"GL Type {num}", font_size="11px", color="#9CA3AF", font_weight="600", text_transform="uppercase", letter_spacing="0.05em"),
                rx.text(label, font_size="15px", font_weight="600", color="#1A1D23"),
            ),
            rx.icon("chevron-right", size=20, color="#9CA3AF", margin_left="auto"),
            spacing="3",
            align="center",
            width="100%",
        ),
        padding="16px 20px",
        bg="white",
        border_radius="10px",
        border="1px solid #E2E5EB",
        box_shadow="0 1px 2px rgba(0,0,0,0.05)",
        cursor="pointer",
        _hover={"border_color": "#4F6EF7", "box_shadow": "0 2px 8px rgba(79,110,247,0.15)"},
        on_click=GLTypesState.select_type(num),
    )


def _detail_view() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.hstack(
                rx.button(rx.icon("arrow-left", size=16), on_click=GLTypesState.go_back, variant="ghost", size="1"),
                rx.box(rx.heading(GLTypesState.selected_title, size="4"), rx.text(GLTypesState.filtered_items.length(), " values", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(GLTypesState.edit_count > 0, rx.badge(GLTypesState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
                rx.button("+ Add New", on_click=GLTypesState.add_new, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter...", value=GLTypesState.filter_text, on_change=GLTypesState.set_filter, width="300px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=GLTypesState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("Action", width="120px", text_align="center"),
                )),
                rx.table.body(rx.foreach(GLTypesState.filtered_items, lambda item, idx: _type_row(item, idx))),
            ),
            bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
        ), max_width="700px", margin="0 auto", padding="24px"),
    )


def gl_types_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("GT", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #6E56CF, #4F6EF7)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("GL Types", size="4"), rx.text("Select a type category", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.cond(
            GLTypesState.is_landing,
            # Landing — 4 cards
            rx.box(
                rx.vstack(
                    _landing_card(1, GLTypesState.display_names[1]),
                    _landing_card(2, GLTypesState.display_names[2]),
                    _landing_card(3, GLTypesState.display_names[3]),
                    _landing_card(4, GLTypesState.display_names[4]),
                    spacing="3",
                    width="100%",
                ),
                max_width="600px", margin="0 auto", padding="24px",
            ),
            # Detail — table of values
            _detail_view(),
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=GLTypesState.load_data,
    ))
