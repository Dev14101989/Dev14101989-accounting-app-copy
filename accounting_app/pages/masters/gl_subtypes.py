"""Master: GL SubTypes — drill-down page with modal CRUD and delete validation.
SubTypes are independent (no parent-child hierarchy between levels).
"""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class GLSubTypesState(rx.State):
    selected: int = 0
    display_names: list[str] = ["", "GL SubType 1", "GL SubType 2", "GL SubType 3", "GL SubType 4"]
    items: list[dict] = []
    filter_text: str = ""
    sort_asc: bool = True

    # Modal state
    show_modal: bool = False
    editing_id: int = 0
    form_name: str = ""
    modal_message: str = ""

    # Delete state
    show_delete_confirm: bool = False
    delete_id: int = 0
    delete_name: str = ""
    show_delete_blocked: bool = False
    delete_blocked_message: str = ""

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("gl_subtype_display_name_map").select("id, name").order("id").execute()
        names = [""]
        for i in range(1, 5):
            row = next((r for r in (res.data or []) if r["id"] == i), None)
            names.append(row["name"] if row else f"GL SubType {i}")
        self.display_names = names

    def select_type(self, type_num: int):
        self.selected = type_num
        self.filter_text = ""
        self._load_values()

    def go_back(self):
        self.selected = 0
        self.items = []

    def _load_values(self):
        client = get_client()
        if client and self.selected > 0:
            table = f"gl_subtype_{self.selected}"
            res = client.table(table).select("id, name").order("name").execute()
            self.items = res.data or []

    # ── Modal methods ──
    def open_add_modal(self):
        self.editing_id = 0
        self.form_name = ""
        self.modal_message = ""
        self.show_modal = True

    def open_edit_modal(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item:
            return
        self.editing_id = item_id
        self.form_name = item["name"]
        self.modal_message = ""
        self.show_modal = True

    def close_modal(self):
        self.show_modal = False
        self.modal_message = ""

    def set_form_name(self, v: str):
        self.form_name = v

    def save_type(self):
        name = self.form_name.strip()
        if not name:
            self.modal_message = "Name is required."
            return

        client = get_client()
        if not client:
            self.modal_message = "No database connection."
            return

        table = f"gl_subtype_{self.selected}"
        try:
            if self.editing_id == 0:
                client.table(table).insert({"name": name}).execute()
            else:
                old_item = next((i for i in self.items if i["id"] == self.editing_id), None)
                client.table(table).update({"name": name}).eq("id", self.editing_id).execute()
                # Propagate name rename to gl table
                if old_item and old_item["name"] != name:
                    col = f"gl_subtype_{self.selected}"
                    client.table("gl").update({col: name}).eq(col, old_item["name"]).execute()
            self.show_modal = False
            self.modal_message = ""
            self._load_values()
        except Exception as e:
            self.modal_message = f"Error: {str(e)[:100]}"

    # ── Delete methods ──
    def delete_type(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item:
            return

        client = get_client()
        if not client:
            return

        col = f"gl_subtype_{self.selected}"
        res = client.table("gl").select("id, name").eq(col, item["name"]).limit(5).execute()
        if res.data:
            names = ", ".join(r["name"] for r in res.data[:5])
            suffix = "..." if len(res.data) >= 5 else ""
            self.delete_blocked_message = (
                f"Cannot delete '{item['name']}'. It is used by GL account(s): {names}{suffix}. "
                f"Please update or remove these GL accounts first."
            )
            self.show_delete_blocked = True
            return

        self.delete_id = item_id
        self.delete_name = item["name"]
        self.show_delete_confirm = True

    def confirm_delete(self):
        client = get_client()
        if client and self.delete_id:
            table = f"gl_subtype_{self.selected}"
            client.table(table).delete().eq("id", self.delete_id).execute()
        self.show_delete_confirm = False
        self.delete_id = 0
        self.delete_name = ""
        self._load_values()

    def cancel_delete(self):
        self.show_delete_confirm = False
        self.delete_id = 0
        self.delete_name = ""

    def close_delete_blocked(self):
        self.show_delete_blocked = False
        self.delete_blocked_message = ""

    # ── Filter / sort ──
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
    def selected_title(self) -> str:
        if 0 < self.selected < len(self.display_names):
            return self.display_names[self.selected]
        return ""

    @rx.var
    def is_landing(self) -> bool:
        return self.selected == 0

    @rx.var
    def modal_title(self) -> str:
        action = "Edit" if self.editing_id > 0 else "Add New"
        if 0 < self.selected < len(self.display_names):
            return f"{action} {self.display_names[self.selected]}"
        return action


# ── UI Components ──

def _subtype_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(item["name"], font_size="13px", font_weight="500")),
        rx.table.cell(
            rx.hstack(
                rx.button("Edit", on_click=GLSubTypesState.open_edit_modal(item["id"]), size="1", variant="outline"),
                rx.button("Delete", on_click=GLSubTypesState.delete_type(item["id"]), size="1", variant="outline", color_scheme="red"),
                spacing="2",
            ),
            text_align="center",
        ),
    )


def _landing_card(num: int, label: str) -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.box(
                rx.text(str(num), font_weight="700", font_size="16px", color="white"),
                width="44px", height="44px", border_radius="12px",
                bg="linear-gradient(135deg, #059669, #4361EE)",
                display="flex", align_items="center", justify_content="center",
            ),
            rx.box(
                rx.text(f"GL SubType {num}", font_size="11px", color="#94A3B8", font_weight="600", text_transform="uppercase", letter_spacing="0.05em"),
                rx.text(label, font_size="15px", font_weight="600", color="#0F1117"),
            ),
            rx.icon("chevron-right", size=20, color="#94A3B8", margin_left="auto"),
            spacing="3", align="center", width="100%",
        ),
        padding="16px 20px", bg="white", border_radius="12px", border="1px solid #E1E5EE",
        box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", cursor="pointer",
        _hover={"border_color": "#059669", "box_shadow": "0 2px 8px rgba(48,164,108,0.15)"},
        on_click=GLSubTypesState.select_type(num),
    )


def _subtype_modal() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(GLSubTypesState.modal_title),
            rx.alert_dialog.description(rx.box(
                rx.cond(GLSubTypesState.modal_message != "", rx.box(rx.text(GLSubTypesState.modal_message, color="#DC2626", font_size="12px"), margin_bottom="12px"), rx.fragment()),
                rx.vstack(
                    rx.box(
                        rx.hstack(rx.text("Name", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"),
                        rx.input(value=GLSubTypesState.form_name, on_change=GLSubTypesState.set_form_name, placeholder="Subtype name...", size="2", margin_top="4px", width="100%"),
                    ),
                    spacing="3", width="100%",
                ),
            )),
            rx.hstack(
                rx.button("Cancel", on_click=GLSubTypesState.close_modal, variant="outline", size="2"),
                rx.button("Save", on_click=GLSubTypesState.save_type, size="2", color_scheme="blue"),
                spacing="3", justify="end", margin_top="16px",
            ),
            on_escape_key_down=GLSubTypesState.close_modal,
            max_width="420px",
        ),
        open=GLSubTypesState.show_modal,
        on_open_change=lambda v: GLSubTypesState.close_modal(),
    )


def _delete_confirm_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Delete Confirmation"),
            rx.alert_dialog.description(
                rx.text("Are you sure you want to delete '", rx.text(GLSubTypesState.delete_name, font_weight="600", as_="span"), "'? This action cannot be undone."),
            ),
            rx.hstack(
                rx.button("Cancel", on_click=GLSubTypesState.cancel_delete, variant="outline", size="2"),
                rx.button("Delete", on_click=GLSubTypesState.confirm_delete, size="2", color_scheme="red"),
                spacing="3", justify="end", margin_top="16px",
            ),
            on_escape_key_down=GLSubTypesState.cancel_delete,
            max_width="420px",
        ),
        open=GLSubTypesState.show_delete_confirm,
        on_open_change=lambda v: GLSubTypesState.cancel_delete(),
    )


def _delete_blocked_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Cannot Delete"),
            rx.alert_dialog.description(
                rx.text(GLSubTypesState.delete_blocked_message, font_size="13px", color="#5C6475"),
            ),
            rx.hstack(
                rx.button("OK", on_click=GLSubTypesState.close_delete_blocked, size="2", color_scheme="blue"),
                spacing="3", justify="end", margin_top="16px",
            ),
            on_escape_key_down=GLSubTypesState.close_delete_blocked,
            max_width="480px",
        ),
        open=GLSubTypesState.show_delete_blocked,
        on_open_change=lambda v: GLSubTypesState.close_delete_blocked(),
    )


def _detail_view() -> rx.Component:
    return rx.box(
        rx.hstack(
            rx.hstack(
                rx.button(rx.icon("arrow-left", size=16), on_click=GLSubTypesState.go_back, variant="ghost", size="1"),
                rx.box(rx.heading(GLSubTypesState.selected_title, size="4"), rx.text(GLSubTypesState.filtered_items.length(), " values", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            rx.button("+ Add New", on_click=GLSubTypesState.open_add_modal, size="2", color_scheme="green"),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter...", value=GLSubTypesState.filter_text, on_change=GLSubTypesState.set_filter, width="300px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=GLSubTypesState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("Action", width="160px", text_align="center"),
                )),
                rx.table.body(rx.foreach(GLSubTypesState.filtered_items, lambda item, idx: _subtype_row(item, idx))),
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
        ), max_width="700px", margin="0 auto", padding="24px"),
    )


def gl_subtypes_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("GS", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #059669, #4361EE)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("GL SubTypes", size="4"), rx.text("Select a subtype category", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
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
        _subtype_modal(),
        _delete_confirm_dialog(),
        _delete_blocked_dialog(),
        min_height="100vh", bg="#F4F6F9", on_mount=GLSubTypesState.load_data,
    ))
