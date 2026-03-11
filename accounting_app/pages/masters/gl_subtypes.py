"""Master: GL SubTypes — drill-down page. Same pattern as GL Types."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class GLSubTypesState(rx.State):
    selected: int = 0
    display_names: list[str] = ["", "GL SubType 1", "GL SubType 2", "GL SubType 3", "GL SubType 4"]
    items: list[dict] = []
    editing_ids: list[int] = []
    filter_text: str = ""
    sort_asc: bool = True

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("gl_subtype_display_name_map").select("id, name").order("id").execute()
        names = [""]
        for i in range(1, 5):
            row = next((r for r in (res.data or []) if r["id"] == i), None)
            if row:
                names.append(row["name"])
            else:
                names.append(f"GL SubType {i}")
        self.display_names = names

    def select_type(self, type_num: int):
        self.selected = type_num
        self.filter_text = ""
        self.editing_ids = []
        self._load_values()

    def go_back(self):
        self.selected = 0
        self.items = []
        self.editing_ids = []

    def _load_values(self):
        client = get_client()
        if client and self.selected > 0:
            table = f"gl_subtype_{self.selected}"
            res = client.table(table).select("id, name").order("name").execute()
            self.items = res.data or []

    def start_edit(self, item_id: int):
        if item_id not in self.editing_ids:
            self.editing_ids = self.editing_ids + [item_id]

    def cancel_edit(self, item_id: int):
        self.editing_ids = [i for i in self.editing_ids if i != item_id]
        self._load_values()

    def update_name(self, item_id: int, val: str):
        self.items = [{**i, "name": val} if i["id"] == item_id else i for i in self.items]

    def save_row(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item or not item["name"].strip():
            return rx.window_alert("Name cannot be empty.")
        client = get_client()
        if client:
            table = f"gl_subtype_{self.selected}"
            client.table(table).update({"name": item["name"].strip()}).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def add_new(self):
        client = get_client()
        if client and self.selected > 0:
            table = f"gl_subtype_{self.selected}"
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


def _subtype_row(item: dict, index: int) -> rx.Component:
    is_editing = GLSubTypesState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.cond(
            is_editing,
            rx.input(value=item["name"], on_change=lambda val: GLSubTypesState.update_name(item["id"], val), placeholder="Subtype name...", font_weight="500", font_size="13px"),
            rx.text(item["name"], font_size="13px", font_weight="500"),
        )),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=GLSubTypesState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=GLSubTypesState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=GLSubTypesState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def _landing_card(num: int, label: str) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.text(str(num), font_weight="700", font_size="16px", color="white"),
                width="44px", height="44px", border_radius="10px",
                bg="linear-gradient(135deg, #30A46C, #4F6EF7)",
                display="flex", align_items="center", justify_content="center",
            ),
            rx.box(
                rx.text(f"GL SubType {num}", font_size="11px", color="#9CA3AF", font_weight="600", text_transform="uppercase", letter_spacing="0.05em"),
                rx.text(label, font_size="15px", font_weight="600", color="#1A1D23"),
            ),
            rx.icon("chevron-right", size=20, color="#9CA3AF", margin_left="auto"),
            spacing="3", align="center", width="100%",
        ),
        padding="16px 20px", bg="white", border_radius="10px", border="1px solid #E2E5EB",
        box_shadow="0 1px 2px rgba(0,0,0,0.05)", cursor="pointer",
        _hover={"border_color": "#30A46C", "box_shadow": "0 2px 8px rgba(48,164,108,0.15)"},
        on_click=GLSubTypesState.select_type(num),
    )


def _detail_view() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.hstack(
                rx.button(rx.icon("arrow-left", size=16), on_click=GLSubTypesState.go_back, variant="ghost", size="1"),
                rx.box(rx.heading(GLSubTypesState.selected_title, size="4"), rx.text(GLSubTypesState.filtered_items.length(), " values", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(GLSubTypesState.edit_count > 0, rx.badge(GLSubTypesState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
                rx.button("+ Add New", on_click=GLSubTypesState.add_new, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter...", value=GLSubTypesState.filter_text, on_change=GLSubTypesState.set_filter, width="300px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=GLSubTypesState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("Action", width="120px", text_align="center"),
                )),
                rx.table.body(rx.foreach(GLSubTypesState.filtered_items, lambda item, idx: _subtype_row(item, idx))),
            ),
            bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
        ), max_width="700px", margin="0 auto", padding="24px"),
    )


def gl_subtypes_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("GS", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #30A46C, #4F6EF7)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("GL SubTypes", size="4"), rx.text("Select a subtype category", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.cond(
            GLSubTypesState.is_landing,
            rx.box(
                rx.vstack(
                    _landing_card(1, GLSubTypesState.display_names[1]),
                    _landing_card(2, GLSubTypesState.display_names[2]),
                    _landing_card(3, GLSubTypesState.display_names[3]),
                    _landing_card(4, GLSubTypesState.display_names[4]),
                    spacing="3", width="100%",
                ),
                max_width="600px", margin="0 auto", padding="24px",
            ),
            _detail_view(),
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=GLSubTypesState.load_data,
    ))
