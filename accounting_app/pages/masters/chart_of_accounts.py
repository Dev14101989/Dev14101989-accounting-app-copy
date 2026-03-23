"""Master: Chart of Accounts — multi-column with add new + per-row edit."""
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
    editing_ids: list[int] = []
    gl_type_1_opts: list[str] = []
    gl_type_2_opts: list[str] = []
    gl_type_3_opts: list[str] = []
    gl_type_4_opts: list[str] = []
    gl_subtype_1_opts: list[str] = []
    gl_subtype_2_opts: list[str] = []
    gl_subtype_3_opts: list[str] = []
    gl_subtype_4_opts: list[str] = []

    # Per-column multi-select filters
    applied_filters: dict = {}

    # Sort: list of {col, dir} for multi-sort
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

    def start_edit(self, item_id: int):
        if item_id not in self.editing_ids:
            self.editing_ids = self.editing_ids + [item_id]

    def cancel_edit(self, item_id: int):
        self.editing_ids = [i for i in self.editing_ids if i != item_id]
        self.load_data()

    def update_field(self, item_id: int, field: str, val: str):
        self.items = [{**i, field: val} if i["id"] == item_id else i for i in self.items]

    def save_row(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item or not item.get("name", "").strip():
            return rx.window_alert("Account name cannot be empty.")
        client = get_client()
        if client:
            update_data = {"name": item["name"].strip()}
            for k in ["gl_type_1", "gl_type_2", "gl_type_3", "gl_type_4",
                      "gl_subtype_1", "gl_subtype_2", "gl_subtype_3", "gl_subtype_4"]:
                update_data[k] = item.get(k) or None
            client.table("gl").update(update_data).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def add_new(self):
        client = get_client()
        if client:
            import time
            placeholder = f"New Account {int(time.time()) % 100000}"
            res = client.table("gl").insert({"name": placeholder}).execute()
            if res.data:
                new_id = res.data[0]["id"]
                self.items = [res.data[0]] + self.items
                self.editing_ids = self.editing_ids + [new_id]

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
        self.items = [i for i in self.items if i["id"] != self.delete_confirm_id]
        self.editing_ids = [i for i in self.editing_ids if i != self.delete_confirm_id]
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

        # Per-column multi-select filters
        for col, selected in self.applied_filters.items():
            if not selected:
                continue
            data = [i for i in data if str(i.get(col, "")) in selected]

        # Multi-column sort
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
    def edit_count(self) -> int:
        return len(self.editing_ids)


def _make_cell_name(item: dict, is_editing):
    return rx.table.cell(rx.cond(
        is_editing,
        rx.input(value=item["name"], on_change=lambda v: ChartOfAccountsState.update_field(item["id"], "name", v), placeholder="Account name...", font_size="12px"),
        rx.text(item["name"], font_size="12px", font_weight="500"),
    ))


def _make_cell_select(item: dict, key: str, opts, is_editing):
    return rx.table.cell(rx.cond(
        is_editing,
        rx.select(opts, placeholder="—", value=item[key], on_change=lambda v: ChartOfAccountsState.update_field(item["id"], key, v), size="1"),
        rx.cond(item[key], rx.text(item[key], font_size="12px", color="#1A1D23"), rx.text("—", font_size="12px", color="#D1D5DB")),
    ))


def _filter_item_row_coa(item: dict) -> rx.Component:
    """Checkbox-like row for filter modal."""
    return rx.hstack(
        rx.cond(
            item["selected"] == "yes",
            rx.icon("square-check", size=14, color="#4F6EF7"),
            rx.icon("square", size=14, color="#D1D5DB"),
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
    """Column header with sort toggle and filter icon."""
    is_filtered = ChartOfAccountsState.filter_active_flags[col_index] == "active"
    has_sort = ChartOfAccountsState.sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#4F6EF7", "inherit"),
                ),
                rx.text(
                    ChartOfAccountsState.sort_indicators[col_index],
                    font_size="10px", color="#4F6EF7", font_weight="700",
                ),
                spacing="1",
                on_click=ChartOfAccountsState.toggle_sort(col_key),
                cursor="pointer",
                _hover={"color": "#4F6EF7"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=ChartOfAccountsState.open_filter_modal(col_key),
                    variant="ghost",
                    size="1",
                    color=rx.cond(is_filtered, "white", "#C4C9D4"),
                    bg=rx.cond(is_filtered, "#4F6EF7", "transparent"),
                    border_radius="4px",
                    padding="0",
                    min_width="20px",
                    height="20px",
                    _hover={"bg": rx.cond(is_filtered, "#3B5BDB", "#F3F4F6")},
                ),
                position="relative",
            ),
            spacing="1", align="center",
        ),
        bg=rx.cond(is_active, "#EEF1FE", "transparent"),
        border_bottom=rx.cond(is_active, "2px solid #4F6EF7", "none"),
        **kwargs,
    )


def _filter_modal_coa() -> rx.Component:
    """Filter modal dialog — shared across all columns."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ChartOfAccountsState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    # Search within values
                    rx.text("VALUES", font_size="10px", font_weight="700", color="#9CA3AF", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.input(
                        value=ChartOfAccountsState.filter_modal_search,
                        on_change=ChartOfAccountsState.set_filter_modal_search,
                        placeholder="Search values...",
                        size="2", margin_bottom="8px", width="100%",
                    ),
                    # Select All / Clear
                    rx.hstack(
                        rx.button("Select All", on_click=ChartOfAccountsState.select_all_filter_items, variant="ghost", size="1", color_scheme="blue"),
                        rx.button("Clear", on_click=ChartOfAccountsState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(ChartOfAccountsState.filter_modal_count, " selected", font_size="11px", color="#9CA3AF"),
                        spacing="2", margin_bottom="4px",
                    ),
                    # Checkbox list
                    rx.box(
                        rx.foreach(ChartOfAccountsState.filter_modal_items, _filter_item_row_coa),
                        max_height="260px",
                        overflow_y="auto",
                        border="1px solid #E5E7EB",
                        border_radius="6px",
                        padding="4px",
                    ),
                ),
            ),
            # Actions
            rx.hstack(
                rx.button("Clear Filter", on_click=ChartOfAccountsState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=ChartOfAccountsState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=ChartOfAccountsState.apply_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=ChartOfAccountsState.close_filter_modal,
        ),
        open=ChartOfAccountsState.filter_modal_open,
        on_open_change=lambda v: ChartOfAccountsState.close_filter_modal(),
    )


def _delete_confirm_dialog() -> rx.Component:
    """Confirmation dialog before deleting a GL account."""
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
        ),
        open=ChartOfAccountsState.show_delete_confirm,
        on_open_change=lambda v: ChartOfAccountsState.cancel_delete(),
    )


def coa_row(item: dict, index: int) -> rx.Component:
    is_editing = ChartOfAccountsState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        _make_cell_name(item, is_editing),
        _make_cell_select(item, "gl_type_1", ChartOfAccountsState.gl_type_1_opts, is_editing),
        _make_cell_select(item, "gl_type_2", ChartOfAccountsState.gl_type_2_opts, is_editing),
        _make_cell_select(item, "gl_type_3", ChartOfAccountsState.gl_type_3_opts, is_editing),
        _make_cell_select(item, "gl_subtype_1", ChartOfAccountsState.gl_subtype_1_opts, is_editing),
        _make_cell_select(item, "gl_subtype_2", ChartOfAccountsState.gl_subtype_2_opts, is_editing),
        _make_cell_select(item, "gl_subtype_3", ChartOfAccountsState.gl_subtype_3_opts, is_editing),
        _make_cell_select(item, "gl_subtype_4", ChartOfAccountsState.gl_subtype_4_opts, is_editing),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=ChartOfAccountsState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=ChartOfAccountsState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.hstack(
                rx.button("Edit", on_click=ChartOfAccountsState.start_edit(item["id"]), size="1", variant="outline"),
                rx.button("Delete", on_click=ChartOfAccountsState.delete_item(item["id"]), size="1", variant="outline", color_scheme="red"),
                spacing="2",
            ),
        ), text_align="center"),
    )


def chart_of_accounts_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("CoA", font_weight="700", font_size="9px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #6E56CF, #4F6EF7)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Chart of Accounts", size="4"), rx.text(ChartOfAccountsState.filtered_items.length(), " accounts", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(ChartOfAccountsState.edit_count > 0, rx.badge(ChartOfAccountsState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
                rx.cond(
                    ChartOfAccountsState.delete_message != "",
                    rx.badge(ChartOfAccountsState.delete_message, color_scheme="red"),
                    rx.fragment(),
                ),
                rx.button("+ Add New", on_click=ChartOfAccountsState.add_new, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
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
                        _col_header_coa("Subtype 1 *", 4, "gl_subtype_1"),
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
            bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
        ), max_width="1500px", margin="0 auto", padding="24px"),
        _filter_modal_coa(),
        _delete_confirm_dialog(),
        min_height="100vh", bg="#F7F8FA", on_mount=ChartOfAccountsState.load_data,
    ))
