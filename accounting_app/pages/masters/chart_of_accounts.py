"""Master: Chart of Accounts — modal add/edit with cascading GL Types."""
import reflex as rx
from functools import cmp_to_key
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


# ── Column definitions ──
COA_COL_KEYS = [
    "name", "gl_type_1", "gl_type_2", "gl_type_3",
    "gl_subtype_1", "gl_subtype_2", "gl_subtype_3", "gl_subtype_4",
]
COA_COL_LABELS = {
    "name": "Name",
    "gl_type_1": "Type 1",
    "gl_type_2": "Type 2",
    "gl_type_3": "Type 3",
    "gl_subtype_1": "Subtype 1",
    "gl_subtype_2": "Subtype 2",
    "gl_subtype_3": "Subtype 3",
    "gl_subtype_4": "Subtype 4",
}


def _sort_value_coa(d: dict, col: str) -> str:
    return str(d.get(col, "")).lower()


class ChartOfAccountsState(rx.State):
    items: list[dict] = []
    gl_type_1_opts: list[str] = []
    gl_type_2_opts: list[str] = []
    gl_type_3_opts: list[str] = []
    gl_type_4_opts: list[str] = []
    gl_subtype_1_opts: list[str] = []
    gl_subtype_2_opts: list[str] = []
    gl_subtype_3_opts: list[str] = []
    gl_subtype_4_opts: list[str] = []

    # Type hierarchy data (for cascading)
    gl_type_2_all: list[dict] = []  # [{name, parent_name}, ...]
    gl_type_3_all: list[dict] = []
    gl_type_4_all: list[dict] = []

    # Per-column multi-select filters
    applied_filters: dict = {}
    sort_keys: list[dict] = []

    # Filter modal state
    filter_modal_open: bool = False
    filter_modal_col: str = ""
    filter_modal_selected: list[str] = []
    filter_modal_search: str = ""
    filter_modal_range_from: str = ""
    filter_modal_range_to: str = ""

    # Delete state
    delete_confirm_id: int = 0
    delete_confirm_name: str = ""
    show_delete_confirm: bool = False
    delete_message: str = ""

    # ── Add/Edit Modal state ──
    show_modal: bool = False
    editing_id: int = 0  # 0 = new
    form_name: str = ""
    form_type_1: str = ""
    form_type_2: str = ""
    form_type_3: str = ""
    form_type_4: str = ""
    form_subtype_1: str = ""
    form_subtype_2: str = ""
    form_subtype_3: str = ""
    form_subtype_4: str = ""
    modal_message: str = ""

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("gl").select(
            "id, name, gl_type_1, gl_type_2, gl_type_3, gl_type_4, gl_subtype_1, gl_subtype_2, gl_subtype_3, gl_subtype_4"
        ).order("name").execute()
        self.items = res.data or []
        for attr, table in [
            ("gl_type_1_opts", "gl_type_1"), ("gl_type_2_opts", "gl_type_2"),
            ("gl_type_3_opts", "gl_type_3"), ("gl_type_4_opts", "gl_type_4"),
            ("gl_subtype_1_opts", "gl_subtype_1"), ("gl_subtype_2_opts", "gl_subtype_2"),
            ("gl_subtype_3_opts", "gl_subtype_3"), ("gl_subtype_4_opts", "gl_subtype_4"),
        ]:
            try:
                r = client.table(table).select("name").order("name").execute()
                setattr(self, attr, [row["name"] for row in (r.data or [])])
            except Exception:
                setattr(self, attr, [])
        # Load hierarchy data for cascading
        for attr, table in [("gl_type_2_all", "gl_type_2"), ("gl_type_3_all", "gl_type_3"), ("gl_type_4_all", "gl_type_4")]:
            try:
                r = client.table(table).select("name, parent_name").order("name").execute()
                setattr(self, attr, r.data or [])
            except Exception:
                setattr(self, attr, [])

    # ── Add/Edit Modal ──
    def open_add_modal(self):
        self.editing_id = 0
        self.form_name = ""
        self.form_type_1 = ""
        self.form_type_2 = ""
        self.form_type_3 = ""
        self.form_type_4 = ""
        self.form_subtype_1 = ""
        self.form_subtype_2 = ""
        self.form_subtype_3 = ""
        self.form_subtype_4 = ""
        self.modal_message = ""
        self.show_modal = True

    def open_edit_modal(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item:
            return
        self.editing_id = item_id
        self.form_name = item.get("name") or ""
        self.form_type_1 = item.get("gl_type_1") or ""
        self.form_type_2 = item.get("gl_type_2") or ""
        self.form_type_3 = item.get("gl_type_3") or ""
        self.form_type_4 = item.get("gl_type_4") or ""
        self.form_subtype_1 = item.get("gl_subtype_1") or ""
        self.form_subtype_2 = item.get("gl_subtype_2") or ""
        self.form_subtype_3 = item.get("gl_subtype_3") or ""
        self.form_subtype_4 = item.get("gl_subtype_4") or ""
        self.modal_message = ""
        self.show_modal = True

    def close_modal(self):
        self.show_modal = False
        self.modal_message = ""

    def set_form_name(self, v: str): self.form_name = v
    def set_form_subtype_1(self, v: str): self.form_subtype_1 = v
    def set_form_subtype_2(self, v: str): self.form_subtype_2 = v
    def set_form_subtype_3(self, v: str): self.form_subtype_3 = v
    def set_form_subtype_4(self, v: str): self.form_subtype_4 = v
    def clear_form_subtype_1(self): self.form_subtype_1 = ""
    def clear_form_subtype_2(self): self.form_subtype_2 = ""
    def clear_form_subtype_3(self): self.form_subtype_3 = ""
    def clear_form_subtype_4(self): self.form_subtype_4 = ""

    # Clear methods for GL Types (cascading down)
    def clear_form_type_1(self):
        self.form_type_1 = ""
        self.form_type_2 = ""
        self.form_type_3 = ""
        self.form_type_4 = ""

    def clear_form_type_2(self):
        self.form_type_2 = ""
        self.form_type_3 = ""
        self.form_type_4 = ""

    def clear_form_type_3(self):
        self.form_type_3 = ""
        self.form_type_4 = ""

    def clear_form_type_4(self):
        self.form_type_4 = ""

    # Cascading setters for GL Types
    def set_form_type_1(self, v: str):
        """Top-down: selecting type 1 clears type 2/3/4."""
        self.form_type_1 = v
        self.form_type_2 = ""
        self.form_type_3 = ""
        self.form_type_4 = ""

    def set_form_type_2(self, v: str):
        """Selecting type 2: auto-fill type 1 from parent, clear type 3/4."""
        self.form_type_2 = v
        parent = next((t.get("parent_name") or "" for t in self.gl_type_2_all if t["name"] == v), "")
        if parent:
            self.form_type_1 = parent
        self.form_type_3 = ""
        self.form_type_4 = ""

    def set_form_type_3(self, v: str):
        """Selecting type 3: auto-fill type 2 and type 1, clear type 4."""
        self.form_type_3 = v
        parent_2 = next((t.get("parent_name") or "" for t in self.gl_type_3_all if t["name"] == v), "")
        if parent_2:
            self.form_type_2 = parent_2
            parent_1 = next((t.get("parent_name") or "" for t in self.gl_type_2_all if t["name"] == parent_2), "")
            if parent_1:
                self.form_type_1 = parent_1
        self.form_type_4 = ""

    def set_form_type_4(self, v: str):
        """Selecting type 4: auto-fill type 3, 2, 1."""
        self.form_type_4 = v
        parent_3 = next((t.get("parent_name") or "" for t in self.gl_type_4_all if t["name"] == v), "")
        if parent_3:
            self.form_type_3 = parent_3
            parent_2 = next((t.get("parent_name") or "" for t in self.gl_type_3_all if t["name"] == parent_3), "")
            if parent_2:
                self.form_type_2 = parent_2
                parent_1 = next((t.get("parent_name") or "" for t in self.gl_type_2_all if t["name"] == parent_2), "")
                if parent_1:
                    self.form_type_1 = parent_1

    def save_gl(self):
        name = self.form_name.strip()
        if not name:
            self.modal_message = "Account name is required."
            return
        if not self.form_type_1.strip():
            self.modal_message = "GL Type 1 is required."
            return

        data = {
            "name": name,
            "gl_type_1": self.form_type_1.strip() or None,
            "gl_type_2": self.form_type_2.strip() or None,
            "gl_type_3": self.form_type_3.strip() or None,
            "gl_type_4": self.form_type_4.strip() or None,
            "gl_subtype_1": self.form_subtype_1.strip() or None,
            "gl_subtype_2": self.form_subtype_2.strip() or None,
            "gl_subtype_3": self.form_subtype_3.strip() or None,
            "gl_subtype_4": self.form_subtype_4.strip() or None,
        }

        client = get_client()
        if not client:
            self.modal_message = "No database connection."
            return

        try:
            if self.editing_id == 0:
                client.table("gl").insert(data).execute()
            else:
                client.table("gl").update(data).eq("id", self.editing_id).execute()
            self.show_modal = False
            self.modal_message = ""
            self.load_data()
        except Exception as e:
            self.modal_message = f"Error: {str(e)[:100]}"

    # ── Delete ──
    def delete_item(self, item_id: int):
        self.delete_message = ""
        client = get_client()
        if not client:
            return
        res = client.table("transactions_data").select("id").eq("gl_id", item_id).limit(1).execute()
        if res.data:
            self.delete_message = "Cannot delete: GL is used in transactions"
            return
        item = next((i for i in self.items if i["id"] == item_id), None)
        self.delete_confirm_id = item_id
        self.delete_confirm_name = item["name"] if item else ""
        self.show_delete_confirm = True

    def confirm_delete(self):
        client = get_client()
        if client and self.delete_confirm_id:
            client.table("gl").delete().eq("id", self.delete_confirm_id).execute()
        self.delete_confirm_id = 0
        self.delete_confirm_name = ""
        self.show_delete_confirm = False
        self.load_data()

    def cancel_delete(self):
        self.delete_confirm_id = 0
        self.delete_confirm_name = ""
        self.show_delete_confirm = False

    # ── Filter modal ──
    def open_filter_modal(self, col: str):
        self.filter_modal_col = col
        self.filter_modal_selected = list(self.applied_filters.get(col, []))
        self.filter_modal_search = ""
        self.filter_modal_range_from = ""
        self.filter_modal_range_to = ""
        self.filter_modal_open = True

    def close_filter_modal(self):
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def set_filter_modal_search(self, v: str):
        self.filter_modal_search = v

    def toggle_filter_item(self, val: str):
        if val in self.filter_modal_selected:
            self.filter_modal_selected = [v for v in self.filter_modal_selected if v != val]
        else:
            self.filter_modal_selected = self.filter_modal_selected + [val]

    def select_all_filter_items(self):
        items = self._get_modal_items()
        all_vals = [item["value"] for item in items]
        self.filter_modal_selected = all_vals

    def clear_all_filter_items(self):
        self.filter_modal_selected = []

    def apply_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        self.applied_filters = {
            **self.applied_filters,
            col: list(self.filter_modal_selected),
        }
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_column_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        new_filters = {**self.applied_filters}
        new_filters.pop(col, None)
        self.applied_filters = new_filters
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_all_filters(self):
        self.applied_filters = {}
        self.sort_keys = []

    def _get_modal_items(self) -> list[dict]:
        col = self.filter_modal_col
        if not col:
            return []
        vals = sorted(set(str(i.get(col, "")) for i in self.items if i.get(col, "") != ""))
        search = self.filter_modal_search.lower()
        if search:
            vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.filter_modal_selected else "no"} for v in vals]

    # ── Sort ──
    def toggle_sort(self, col: str):
        existing_idx = None
        for i, sk in enumerate(self.sort_keys):
            if sk["col"] == col:
                existing_idx = i
                break
        if existing_idx is not None:
            if self.sort_keys[existing_idx]["dir"] == "asc":
                self.sort_keys = [
                    {**sk, "dir": "desc"} if i == existing_idx else sk
                    for i, sk in enumerate(self.sort_keys)
                ]
            else:
                self.sort_keys = [sk for i, sk in enumerate(self.sort_keys) if i != existing_idx]
        else:
            self.sort_keys = self.sort_keys + [{"col": col, "dir": "asc"}]

    # ── Computed vars ──
    @rx.var
    def filter_modal_items(self) -> list[dict]:
        return self._get_modal_items()

    @rx.var
    def filter_modal_title(self) -> str:
        return f"Filter: {COA_COL_LABELS.get(self.filter_modal_col, self.filter_modal_col)}"

    @rx.var
    def filter_modal_count(self) -> int:
        return len(self.filter_modal_selected)

    @rx.var
    def show_range_inputs(self) -> bool:
        return False

    @rx.var
    def sort_indicators(self) -> list[str]:
        result = []
        for col in COA_COL_KEYS:
            indicator = ""
            for i, sk in enumerate(self.sort_keys):
                if sk["col"] == col:
                    arrow = "\u2191" if sk["dir"] == "asc" else "\u2193"
                    indicator = f"{arrow}{i+1}" if len(self.sort_keys) > 1 else arrow
                    break
            result.append(indicator)
        return result

    @rx.var
    def filter_active_flags(self) -> list[str]:
        result = []
        for col in COA_COL_KEYS:
            has = bool(self.applied_filters.get(col))
            result.append("active" if has else "")
        return result

    @rx.var
    def filtered_items(self) -> list[dict]:
        data = self.items
        for col, selected in self.applied_filters.items():
            if not selected:
                continue
            data = [i for i in data if str(i.get(col, "")) in selected]
        if self.sort_keys:
            def compare(a, b):
                for sk in self.sort_keys:
                    ka = _sort_value_coa(a, sk["col"])
                    kb = _sort_value_coa(b, sk["col"])
                    if ka < kb:
                        return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb:
                        return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare))
        else:
            data = sorted(data, key=lambda i: str(i.get("name", "")).lower())
        return data

    @rx.var
    def coa_modal_title(self) -> str:
        return "Edit GL Account" if self.editing_id > 0 else "Add New GL Account"

    @rx.var
    def filtered_type_2_opts(self) -> list[str]:
        if not self.form_type_1:
            return self.gl_type_2_opts
        return [t["name"] for t in self.gl_type_2_all if (t.get("parent_name") or "") == self.form_type_1]

    @rx.var
    def filtered_type_3_opts(self) -> list[str]:
        if not self.form_type_2:
            return self.gl_type_3_opts
        return [t["name"] for t in self.gl_type_3_all if (t.get("parent_name") or "") == self.form_type_2]

    @rx.var
    def filtered_type_4_opts(self) -> list[str]:
        if not self.form_type_3:
            return self.gl_type_4_opts
        return [t["name"] for t in self.gl_type_4_all if (t.get("parent_name") or "") == self.form_type_3]

    @rx.var
    def type_1_is_auto(self) -> bool:
        """Type 1 is auto-filled (read-only) when type 2+ is set."""
        return bool(self.form_type_2)


# ── UI Helper functions ──

def _display_cell(item: dict, key: str) -> rx.Component:
    return rx.table.cell(
        rx.cond(item[key], rx.text(item[key], font_size="12px", color="#0F1117"), rx.text("—", font_size="12px", color="#CBD5E1")),
    )


def _filter_item_row_coa(item: dict) -> rx.Component:
    return rx.hstack(
        rx.cond(
            item["selected"] == "yes",
            rx.icon("square-check", size=14, color="#4361EE"),
            rx.icon("square", size=14, color="#CBD5E1"),
        ),
        rx.text(item["value"], font_size="13px"),
        on_click=ChartOfAccountsState.toggle_filter_item(item["value"]),
        cursor="pointer",
        spacing="2",
        padding="4px 8px",
        _hover={"bg": "#F3F4F6"},
        border_radius="4px",
        width="100%",
    )


def _col_header_coa(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    is_filtered = ChartOfAccountsState.filter_active_flags[col_index] == "active"
    has_sort = ChartOfAccountsState.sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#4361EE", "inherit"),
                ),
                rx.text(
                    ChartOfAccountsState.sort_indicators[col_index],
                    font_size="10px", color="#4361EE", font_weight="700",
                ),
                spacing="1",
                on_click=ChartOfAccountsState.toggle_sort(col_key),
                cursor="pointer",
                _hover={"color": "#4361EE"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=ChartOfAccountsState.open_filter_modal(col_key),
                    variant="ghost",
                    size="1",
                    color=rx.cond(is_filtered, "white", "#C4C9D4"),
                    bg=rx.cond(is_filtered, "#4361EE", "transparent"),
                    border_radius="4px",
                    padding="0",
                    min_width="20px",
                    height="20px",
                    _hover={"bg": rx.cond(is_filtered, "#2D50D6", "#F3F4F6")},
                ),
                position="relative",
            ),
            spacing="1", align="center",
        ),
        bg=rx.cond(is_active, "#EEF2FF", "transparent"),
        border_bottom=rx.cond(is_active, "2px solid #4361EE", "none"),
        **kwargs,
    )


def _filter_modal_coa() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ChartOfAccountsState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.input(
                        value=ChartOfAccountsState.filter_modal_search,
                        on_change=ChartOfAccountsState.set_filter_modal_search,
                        placeholder="Search values...",
                        size="2", margin_bottom="8px", width="100%",
                    ),
                    rx.hstack(
                        rx.button("Select All", on_click=ChartOfAccountsState.select_all_filter_items, variant="ghost", size="1", color_scheme="blue"),
                        rx.button("Clear", on_click=ChartOfAccountsState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(ChartOfAccountsState.filter_modal_count, " selected", font_size="11px", color="#94A3B8"),
                        spacing="2", margin_bottom="4px",
                    ),
                    rx.box(
                        rx.foreach(ChartOfAccountsState.filter_modal_items, _filter_item_row_coa),
                        max_height="260px",
                        overflow_y="auto",
                        border="1px solid #E9ECF2",
                        border_radius="6px",
                        padding="4px",
                    ),
                ),
            ),
            rx.hstack(
                rx.button("Clear Filter", on_click=ChartOfAccountsState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=ChartOfAccountsState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=ChartOfAccountsState.apply_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=ChartOfAccountsState.close_filter_modal,
            max_width="480px",
        ),
        open=ChartOfAccountsState.filter_modal_open,
        on_open_change=lambda v: ChartOfAccountsState.close_filter_modal(),
    )


def _delete_confirm_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Delete Account"),
            rx.alert_dialog.description(
                rx.text(
                    "Delete '", ChartOfAccountsState.delete_confirm_name, "'? This cannot be undone.",
                    font_size="14px",
                ),
            ),
            rx.hstack(
                rx.spacer(),
                rx.button("Cancel", on_click=ChartOfAccountsState.cancel_delete, variant="outline", size="2"),
                rx.button("Delete", on_click=ChartOfAccountsState.confirm_delete, color_scheme="red", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            max_width="480px",
        ),
        open=ChartOfAccountsState.show_delete_confirm,
        on_open_change=lambda v: ChartOfAccountsState.cancel_delete(),
    )


def _coa_modal() -> rx.Component:
    """Add/Edit GL Account modal with cascading GL Type dropdowns."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ChartOfAccountsState.coa_modal_title),
            rx.alert_dialog.description(rx.box(
                rx.cond(ChartOfAccountsState.modal_message != "", rx.box(rx.text(ChartOfAccountsState.modal_message, color="#DC2626", font_size="12px"), margin_bottom="12px"), rx.fragment()),
                rx.vstack(
                    # Name
                    rx.box(
                        rx.hstack(rx.text("Account Name", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"),
                        rx.input(value=ChartOfAccountsState.form_name, on_change=ChartOfAccountsState.set_form_name, placeholder="e.g. Cash in Hand", size="2", margin_top="4px", width="100%"),
                    ),
                    # GL Types row 1: Type 1 + Type 2
                    rx.hstack(
                        rx.box(
                            rx.hstack(rx.text("Type 1", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"),
                            rx.cond(
                                ChartOfAccountsState.type_1_is_auto,
                                rx.hstack(
                                    rx.box(
                                        rx.text(ChartOfAccountsState.form_type_1, font_size="13px", color="#4361EE", font_weight="500", font_style="italic"),
                                        padding="6px 10px", border="1px solid #E1E5EE", border_radius="6px", bg="#F7F8FA", flex="1",
                                    ),
                                    spacing="1", margin_top="4px", width="100%",
                                ),
                                rx.hstack(
                                    rx.select(ChartOfAccountsState.gl_type_1_opts, value=ChartOfAccountsState.form_type_1, on_change=ChartOfAccountsState.set_form_type_1, placeholder="Select...", size="2", flex="1"),
                                    rx.cond(ChartOfAccountsState.form_type_1 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_type_1, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                    spacing="1", margin_top="4px", width="100%",
                                ),
                            ),
                            flex="1",
                        ),
                        rx.box(
                            rx.text("Type 2", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.filtered_type_2_opts, value=ChartOfAccountsState.form_type_2, on_change=ChartOfAccountsState.set_form_type_2, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_type_2 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_type_2, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        spacing="4", width="100%",
                    ),
                    # GL Types row 2: Type 3 + Type 4
                    rx.hstack(
                        rx.box(
                            rx.text("Type 3", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.filtered_type_3_opts, value=ChartOfAccountsState.form_type_3, on_change=ChartOfAccountsState.set_form_type_3, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_type_3 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_type_3, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        rx.box(
                            rx.text("Type 4", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.filtered_type_4_opts, value=ChartOfAccountsState.form_type_4, on_change=ChartOfAccountsState.set_form_type_4, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_type_4 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_type_4, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        spacing="4", width="100%",
                    ),
                    # SubTypes row 1: Subtype 1 + Subtype 2
                    rx.hstack(
                        rx.box(
                            rx.text("Subtype 1", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.gl_subtype_1_opts, value=ChartOfAccountsState.form_subtype_1, on_change=ChartOfAccountsState.set_form_subtype_1, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_subtype_1 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_subtype_1, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        rx.box(
                            rx.text("Subtype 2", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.gl_subtype_2_opts, value=ChartOfAccountsState.form_subtype_2, on_change=ChartOfAccountsState.set_form_subtype_2, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_subtype_2 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_subtype_2, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        spacing="4", width="100%",
                    ),
                    # SubTypes row 2: Subtype 3 + Subtype 4
                    rx.hstack(
                        rx.box(
                            rx.text("Subtype 3", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.gl_subtype_3_opts, value=ChartOfAccountsState.form_subtype_3, on_change=ChartOfAccountsState.set_form_subtype_3, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_subtype_3 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_subtype_3, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        rx.box(
                            rx.text("Subtype 4", font_size="11px", font_weight="600", color="#5C6475"),
                            rx.hstack(
                                rx.select(ChartOfAccountsState.gl_subtype_4_opts, value=ChartOfAccountsState.form_subtype_4, on_change=ChartOfAccountsState.set_form_subtype_4, placeholder="Select...", size="2", flex="1"),
                                rx.cond(ChartOfAccountsState.form_subtype_4 != "", rx.icon_button(rx.icon("x", size=12), on_click=ChartOfAccountsState.clear_form_subtype_4, variant="ghost", size="1", color_scheme="red"), rx.fragment()),
                                spacing="1", margin_top="4px", width="100%",
                            ),
                            flex="1",
                        ),
                        spacing="4", width="100%",
                    ),
                    spacing="3", width="100%",
                ),
            )),
            rx.hstack(
                rx.button("Cancel", on_click=ChartOfAccountsState.close_modal, variant="outline", size="2"),
                rx.button("Save", on_click=ChartOfAccountsState.save_gl, size="2", color_scheme="blue"),
                spacing="3", justify="end", margin_top="16px",
            ),
            on_escape_key_down=ChartOfAccountsState.close_modal,
            max_width="600px",
        ),
        open=ChartOfAccountsState.show_modal,
        on_open_change=lambda v: ChartOfAccountsState.close_modal(),
    )


def coa_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(item["name"], font_size="12px", font_weight="500")),
        _display_cell(item, "gl_type_1"),
        _display_cell(item, "gl_type_2"),
        _display_cell(item, "gl_type_3"),
        _display_cell(item, "gl_subtype_1"),
        _display_cell(item, "gl_subtype_2"),
        _display_cell(item, "gl_subtype_3"),
        _display_cell(item, "gl_subtype_4"),
        rx.table.cell(
            rx.hstack(
                rx.button("Edit", on_click=ChartOfAccountsState.open_edit_modal(item["id"]), size="1", variant="outline"),
                rx.button("Delete", on_click=ChartOfAccountsState.delete_item(item["id"]), size="1", variant="outline", color_scheme="red"),
                spacing="2",
            ),
            text_align="center",
        ),
    )


def chart_of_accounts_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("CoA", font_weight="700", font_size="9px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #7C3AED, #4361EE)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Chart of Accounts", size="4"), rx.text(ChartOfAccountsState.filtered_items.length(), " accounts", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(
                    ChartOfAccountsState.delete_message != "",
                    rx.badge(ChartOfAccountsState.delete_message, color_scheme="red"),
                    rx.fragment(),
                ),
                rx.button("+ Add New", on_click=ChartOfAccountsState.open_add_modal, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.box(
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell("#", width="40px", text_align="center"),
                        _col_header_coa("Name *", 0, "name"),
                        _col_header_coa("Type 1 *", 1, "gl_type_1"),
                        _col_header_coa("Type 2", 2, "gl_type_2"),
                        _col_header_coa("Type 3", 3, "gl_type_3"),
                        _col_header_coa("Subtype 1", 4, "gl_subtype_1"),
                        _col_header_coa("Subtype 2", 5, "gl_subtype_2"),
                        _col_header_coa("Subtype 3", 6, "gl_subtype_3"),
                        _col_header_coa("Subtype 4", 7, "gl_subtype_4"),
                        rx.table.column_header_cell("Action", width="150px", text_align="center"),
                    )),
                    rx.table.body(rx.foreach(ChartOfAccountsState.filtered_items, lambda item, idx: coa_row(item, idx))),
                    width="100%",
                ),
                overflow_x="auto",
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
        ), max_width="1500px", margin="0 auto", padding="24px"),
        _filter_modal_coa(),
        _delete_confirm_dialog(),
        _coa_modal(),
        min_height="100vh", bg="#F4F6F9", on_mount=ChartOfAccountsState.load_data,
    ))
