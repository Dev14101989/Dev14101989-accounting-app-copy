"""Trial Balance — GL-wise Debit/Credit balances as of a date, multi-entity."""
import json
import reflex as rx
from datetime import datetime
from functools import cmp_to_key
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


# ── Column definitions ──
TB_COL_KEYS = ["gl_name", "t1", "t2", "s1", "s2", "dr_val", "cr_val"]
TB_COL_LABELS = {
    "gl_name": "GL Name",
    "t1": "GL Type 1",
    "t2": "GL Type 2",
    "s1": "GL SubType 1",
    "s2": "GL SubType 2",
    "dr_val": "Debit (₹)",
    "cr_val": "Credit (₹)",
}


def _sort_value_tb(d: dict, col: str):
    """Return a comparable value for sorting."""
    if col in ("dr_val", "cr_val"):
        return d.get(col, 0.0)
    return str(d.get(col, "")).lower()


class TBState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    selected_entities: list[str] = []
    as_on_date: str = ""

    tb_rows: list[dict] = []
    total_dr: float = 0.0
    total_cr: float = 0.0
    show_entity_picker: bool = False
    message: str = ""

    # Per-column multi-select filters: col_key -> list of selected values
    applied_filters: dict = {}

    # Amount range filters
    amount_range_min: str = ""
    amount_range_max: str = ""

    # Sort: list of {col, dir} for multi-sort
    sort_keys: list[dict] = []

    # Filter modal state
    filter_modal_open: bool = False
    filter_modal_col: str = ""
    filter_modal_selected: list[str] = []
    filter_modal_search: str = ""
    filter_modal_range_from: str = ""
    filter_modal_range_to: str = ""

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name, gl_type_1, gl_type_2, gl_subtype_1, gl_subtype_2").order("name").execute()).data or []
        self.as_on_date = "30/06/2025"

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def entity_display(self) -> str:
        n = len(self.selected_entities)
        if n == 0: return "Select entities..."
        if n == len(self.entities): return "All Entities"
        return f"{n} entit{'ies' if n > 1 else 'y'} selected"
    @rx.var
    def can_view(self) -> bool: return bool(self.selected_entities and self.as_on_date)
    @rx.var
    def row_count(self) -> int: return len(self.tb_rows)
    @rx.var
    def total_dr_fmt(self) -> str: return fmt_inr(self.total_dr)
    @rx.var
    def total_cr_fmt(self) -> str: return fmt_inr(self.total_cr)
    @rx.var
    def is_balanced(self) -> bool: return abs(self.total_dr - self.total_cr) < 0.01
    @rx.var
    def diff_fmt(self) -> str: return fmt_inr(abs(self.total_dr - self.total_cr))

    def set_as_on_date(self, v: str): self.as_on_date = v

    def toggle_entity_picker(self): self.show_entity_picker = not self.show_entity_picker
    def close_entity_picker(self): self.show_entity_picker = False
    def toggle_entity(self, name: str):
        if name in self.selected_entities:
            self.selected_entities = [e for e in self.selected_entities if e != name]
        else:
            self.selected_entities = self.selected_entities + [name]
    def select_all_entities(self):
        if len(self.selected_entities) == len(self.entities):
            self.selected_entities = []
        else:
            self.selected_entities = [e["name"] for e in self.entities]

    def _parse_date(self, d: str):
        try:
            parts = d.split("/")
            return datetime(int(parts[2]), int(parts[1]), int(parts[0]))
        except: return None

    def _fmt_db_date(self, raw: str) -> str:
        if "-" in raw and len(raw) >= 10:
            p = raw[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return raw

    def load_tb(self):
        if not self.can_view: return
        client = get_client()
        if not client: return

        entity_ids = [e["id"] for e in self.entities if e["name"] in self.selected_entities]
        if not entity_ids: return

        as_on_d = self._parse_date(self.as_on_date)
        if not as_on_d: self.message = "Invalid date"; return

        res = client.table("transactions_data").select(
            "gl_id, debit, credit, date"
        ).in_("entity_id", entity_ids).order("date").execute()
        all_rows = res.data or []

        bal_map: dict = {}
        for r in all_rows:
            rd = self._parse_date(self._fmt_db_date(str(r.get("date", ""))))
            if not rd or rd > as_on_d: continue
            gl_id = r.get("gl_id")
            if not gl_id: continue
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            bal_map[gl_id] = bal_map.get(gl_id, 0) + dr - cr

        gl_map = {g["id"]: g for g in self.gl_accounts}
        rows = []
        for gl_id, bal in bal_map.items():
            if abs(bal) < 0.01: continue
            g = gl_map.get(gl_id, {})
            if not g: continue
            dr_val = bal if bal > 0 else 0
            cr_val = abs(bal) if bal < 0 else 0
            rows.append({
                "gl_name": g.get("name", ""),
                "t1": g.get("gl_type_1", "") or "",
                "t2": g.get("gl_type_2", "") or "",
                "s1": g.get("gl_subtype_1", "") or "",
                "s2": g.get("gl_subtype_2", "") or "",
                "dr_val": dr_val,
                "cr_val": cr_val,
                "dr_fmt": fmt_inr(dr_val) if dr_val > 0 else "",
                "cr_fmt": fmt_inr(cr_val) if cr_val > 0 else "",
                "has_dr": "yes" if dr_val > 0 else "no",
                "has_cr": "yes" if cr_val > 0 else "no",
            })
        rows.sort(key=lambda r: r["gl_name"])
        self.tb_rows = rows
        self.total_dr = sum(r["dr_val"] for r in rows)
        self.total_cr = sum(r["cr_val"] for r in rows)
        self.message = f"{len(rows)} GL accounts"

    def nav_gl_view(self, gl_name: str):
        return rx.redirect(f"/gl-view")

    # ── Filter modal ──
    def open_filter_modal(self, col: str):
        self.filter_modal_col = col
        self.filter_modal_selected = list(self.applied_filters.get(col, []))
        self.filter_modal_search = ""
        if col in ("dr_val", "cr_val"):
            self.filter_modal_range_from = self.amount_range_min
            self.filter_modal_range_to = self.amount_range_max
        else:
            self.filter_modal_range_from = ""
            self.filter_modal_range_to = ""
        self.filter_modal_open = True

    def close_filter_modal(self):
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def set_filter_modal_search(self, v: str):
        self.filter_modal_search = v

    def set_filter_modal_range_from(self, v: str):
        self.filter_modal_range_from = v

    def set_filter_modal_range_to(self, v: str):
        self.filter_modal_range_to = v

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
        if col in ("dr_val", "cr_val"):
            self.amount_range_min = self.filter_modal_range_from
            self.amount_range_max = self.filter_modal_range_to
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_column_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        new_filters = {**self.applied_filters}
        new_filters.pop(col, None)
        self.applied_filters = new_filters
        if col in ("dr_val", "cr_val"):
            self.amount_range_min = ""
            self.amount_range_max = ""
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_all_filters(self):
        self.applied_filters = {}
        self.amount_range_min = ""
        self.amount_range_max = ""
        self.sort_keys = []

    def _get_modal_items(self) -> list[dict]:
        col = self.filter_modal_col
        if not col:
            return []
        if col == "dr_val":
            pairs = sorted(set((r.get("dr_val", 0), r.get("dr_fmt", "")) for r in self.tb_rows))
            vals = [fmt for _, fmt in pairs if fmt]
        elif col == "cr_val":
            pairs = sorted(set((r.get("cr_val", 0), r.get("cr_fmt", "")) for r in self.tb_rows))
            vals = [fmt for _, fmt in pairs if fmt]
        else:
            vals = sorted(set(str(r.get(col, "")) for r in self.tb_rows if r.get(col, "") != ""))
        search = self.filter_modal_search.lower()
        if search:
            vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.filter_modal_selected else "no"} for v in vals]

    @rx.var
    def filter_modal_items(self) -> list[dict]:
        return self._get_modal_items()

    @rx.var
    def filter_modal_title(self) -> str:
        return f"Filter: {TB_COL_LABELS.get(self.filter_modal_col, self.filter_modal_col)}"

    @rx.var
    def show_range_inputs(self) -> bool:
        return self.filter_modal_col in ("dr_val", "cr_val")

    @rx.var
    def filter_modal_count(self) -> int:
        return len(self.filter_modal_selected)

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

    @rx.var
    def sort_indicators(self) -> list[str]:
        """Returns sort indicator string for each column in TB_COL_KEYS order."""
        result = []
        for col in TB_COL_KEYS:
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
        """Returns 'active' or '' for each column in TB_COL_KEYS order."""
        result = []
        for col in TB_COL_KEYS:
            has = bool(self.applied_filters.get(col))
            if col in ("dr_val", "cr_val"):
                has = has or bool(self.amount_range_min) or bool(self.amount_range_max)
            result.append("active" if has else "")
        return result

    @rx.var
    def filtered_rows(self) -> list[dict]:
        data = self.tb_rows

        # Per-column multi-select filters
        for col, selected in self.applied_filters.items():
            if not selected:
                continue
            if col == "dr_val":
                data = [r for r in data if r.get("dr_fmt", "") in selected]
            elif col == "cr_val":
                data = [r for r in data if r.get("cr_fmt", "") in selected]
            else:
                data = [r for r in data if str(r.get(col, "")) in selected]

        # Amount range filter (applies to both dr_val and cr_val)
        if self.amount_range_min:
            try:
                mn = float(self.amount_range_min)
                data = [r for r in data if r.get("dr_val", 0) >= mn or r.get("cr_val", 0) >= mn]
            except ValueError:
                pass
        if self.amount_range_max:
            try:
                mx = float(self.amount_range_max)
                data = [r for r in data if r.get("dr_val", 0) <= mx or r.get("cr_val", 0) <= mx]
            except ValueError:
                pass

        # Multi-column sort
        if self.sort_keys:
            def compare(a, b):
                for sk in self.sort_keys:
                    ka = _sort_value_tb(a, sk["col"])
                    kb = _sort_value_tb(b, sk["col"])
                    if ka < kb:
                        return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb:
                        return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare))

        return data


# ── Render ──

def _entity_check(name: str) -> rx.Component:
    is_sel = TBState.selected_entities.contains(name)
    return rx.hstack(
        rx.checkbox(checked=is_sel, on_change=lambda v: TBState.toggle_entity(name)),
        rx.text(name, font_size="12px"),
        spacing="2", padding="4px 12px", cursor="pointer",
        bg=rx.cond(is_sel, "#EEF2FF", "white"),
    )

def _tb_row(row: dict, index: int) -> rx.Component:
    has_dr = row["has_dr"] == "yes"
    has_cr = row["has_cr"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.link(row["gl_name"], on_click=TBState.nav_gl_view(row["gl_name"]), font_size="11px", font_weight="500", color="#4361EE", text_decoration="underline", cursor="pointer"), min_width="160px"),
        rx.table.cell(rx.text(row["t1"], font_size="11px", color="#5C6475"), min_width="90px"),
        rx.table.cell(rx.text(row["t2"], font_size="11px", color="#5C6475"), min_width="100px"),
        rx.table.cell(rx.text(row["s1"], font_size="11px", color="#5C6475"), min_width="90px"),
        rx.table.cell(rx.cond(row["s2"] != "", rx.text(row["s2"], font_size="11px", color="#5C6475"), rx.text("—", color="#CBD5E1")), min_width="100px"),
        rx.table.cell(rx.cond(has_dr, rx.text("₹ ", row["dr_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#4361EE"), rx.text("—", color="#CBD5E1")), text_align="right", min_width="110px", bg=rx.cond(has_dr, "#FAFBFF", "white")),
        rx.table.cell(rx.cond(has_cr, rx.text("₹ ", row["cr_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#059669"), rx.text("—", color="#CBD5E1")), text_align="right", min_width="110px", bg=rx.cond(has_cr, "#F0FFF4", "white")),
    )


def _filter_item_row_tb(item: dict) -> rx.Component:
    """Checkbox-like row for filter modal."""
    return rx.hstack(
        rx.cond(
            item["selected"] == "yes",
            rx.icon("square-check", size=14, color="#4361EE"),
            rx.icon("square", size=14, color="#CBD5E1"),
        ),
        rx.text(item["value"], font_size="13px"),
        on_click=TBState.toggle_filter_item(item["value"]),
        cursor="pointer",
        spacing="2",
        padding="4px 8px",
        _hover={"bg": "#F3F4F6"},
        border_radius="4px",
        width="100%",
    )


def _col_header_tb(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    """Column header with sort toggle and filter icon."""
    is_filtered = TBState.filter_active_flags[col_index] == "active"
    has_sort = TBState.sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#4361EE", "inherit"),
                ),
                rx.text(
                    TBState.sort_indicators[col_index],
                    font_size="10px", color="#4361EE", font_weight="700",
                ),
                spacing="1",
                on_click=TBState.toggle_sort(col_key),
                cursor="pointer",
                _hover={"color": "#4361EE"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=TBState.open_filter_modal(col_key),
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


def _filter_modal_tb() -> rx.Component:
    """Filter modal dialog — shared across all columns."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(TBState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    # Range inputs (dr_val/cr_val)
                    rx.cond(
                        TBState.show_range_inputs,
                        rx.box(
                            rx.text("RANGE", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                            rx.hstack(
                                rx.input(
                                    value=TBState.filter_modal_range_from,
                                    on_change=TBState.set_filter_modal_range_from,
                                    placeholder="From",
                                    size="2", flex="1",
                                ),
                                rx.text("to", font_size="12px", color="#94A3B8"),
                                rx.input(
                                    value=TBState.filter_modal_range_to,
                                    on_change=TBState.set_filter_modal_range_to,
                                    placeholder="To",
                                    size="2", flex="1",
                                ),
                                spacing="2", align="center",
                            ),
                            margin_bottom="12px",
                            padding_bottom="12px",
                            border_bottom="1px solid #E9ECF2",
                        ),
                        rx.fragment(),
                    ),
                    # Search within values
                    rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.input(
                        value=TBState.filter_modal_search,
                        on_change=TBState.set_filter_modal_search,
                        placeholder="Search values...",
                        size="2", margin_bottom="8px", width="100%",
                    ),
                    # Select All / Clear
                    rx.hstack(
                        rx.button("Select All", on_click=TBState.select_all_filter_items, variant="ghost", size="1", color_scheme="blue"),
                        rx.button("Clear", on_click=TBState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(TBState.filter_modal_count, " selected", font_size="11px", color="#94A3B8"),
                        spacing="2", margin_bottom="4px",
                    ),
                    # Checkbox list
                    rx.box(
                        rx.foreach(TBState.filter_modal_items, _filter_item_row_tb),
                        max_height="260px",
                        overflow_y="auto",
                        border="1px solid #E9ECF2",
                        border_radius="6px",
                        padding="4px",
                    ),
                ),
            ),
            # Actions
            rx.hstack(
                rx.button("Clear Filter", on_click=TBState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=TBState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=TBState.apply_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=TBState.close_filter_modal,
            max_width="480px",
        ),
        open=TBState.filter_modal_open,
        on_open_change=lambda v: TBState.close_filter_modal(),
    )


def trial_balance_page() -> rx.Component:
    return layout(rx.box(
        # Top bar
        rx.hstack(
            rx.hstack(rx.box(rx.text("TB", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4361EE, #059669)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Trial Balance", size="4"), rx.text("GL-wise Debit / Credit balances", font_size="11px", color="#94A3B8")), spacing="3"),
            rx.hstack(
                rx.cond(TBState.row_count > 0,
                    rx.cond(TBState.is_balanced,
                        rx.badge("✓ Balanced", color_scheme="green", size="2"),
                        rx.badge("Difference: ₹ ", TBState.diff_fmt, color_scheme="red", size="2"),
                    ), rx.fragment(),
                ),
                rx.cond(TBState.message != "", rx.badge(TBState.message, color_scheme="blue", size="2"), rx.fragment()),
                spacing="2",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            # Filters
            rx.box(
                rx.hstack(
                    rx.box(rx.text("Entity *", font_size="11px", font_weight="600", color="#5C6475"), rx.button(TBState.entity_display, on_click=TBState.toggle_entity_picker, variant="outline", size="2", margin_top="4px", width="100%"), flex="1.5"),
                    rx.box(rx.text("As On Date *", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=TBState.as_on_date, on_change=TBState.set_as_on_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("", font_size="11px"), rx.button("Generate", on_click=TBState.load_tb, size="2", color_scheme="blue", margin_top="18px", disabled=rx.cond(TBState.can_view, False, True)), flex="0.5"),
                    spacing="4", width="100%",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="16px",
            ),

            # Entity picker
            rx.alert_dialog.root(rx.alert_dialog.content(
                rx.alert_dialog.title("Select Entities"),
                rx.alert_dialog.description(rx.box(
                    rx.hstack(rx.button(rx.cond(TBState.selected_entities.length() == TBState.entity_name_list.length(), "Deselect All", "Select All"), on_click=TBState.select_all_entities, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text(TBState.selected_entities.length(), " selected", font_size="11px", color="#5C6475"), spacing="2", padding="8px 0", border_bottom="1px solid #E1E5EE", margin_bottom="8px"),
                    rx.vstack(rx.foreach(TBState.entity_name_list, lambda name: _entity_check(name)), spacing="1", max_height="300px", overflow_y="auto"),
                )),
                rx.hstack(rx.button("Done", on_click=TBState.close_entity_picker, size="2", color_scheme="blue"), justify="end", margin_top="16px"),
                max_width="480px",
            ), open=TBState.show_entity_picker, on_open_change=lambda v: TBState.close_entity_picker()),

            # Table
            rx.cond(TBState.row_count > 0,
                rx.box(
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                _col_header_tb("GL Name", 0, "gl_name", min_width="160px"),
                                _col_header_tb("GL Type 1", 1, "t1", min_width="90px"),
                                _col_header_tb("GL Type 2", 2, "t2", min_width="100px"),
                                _col_header_tb("GL SubType 1", 3, "s1", min_width="90px"),
                                _col_header_tb("GL SubType 2", 4, "s2", min_width="100px"),
                                _col_header_tb("Debit (₹)", 5, "dr_val", min_width="110px", text_align="right"),
                                _col_header_tb("Credit (₹)", 6, "cr_val", min_width="110px", text_align="right"),
                            )),
                            rx.table.body(rx.foreach(TBState.filtered_rows, lambda row, idx: _tb_row(row, idx))),
                            width="100%",
                        ),
                        overflow_x="auto",
                    ),
                    # Total footer
                    rx.hstack(
                        rx.spacer(),
                        rx.text("Total Dr: ", font_size="12px", font_weight="600"),
                        rx.text("₹ ", TBState.total_dr_fmt, font_size="14px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#4361EE"),
                        rx.text("Total Cr: ", font_size="12px", font_weight="600", margin_left="20px"),
                        rx.text("₹ ", TBState.total_cr_fmt, font_size="14px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#059669"),
                        rx.cond(TBState.is_balanced, rx.badge("✓ Balanced", color_scheme="green", size="2", margin_left="12px"), rx.badge("Diff: ₹ ", TBState.diff_fmt, color_scheme="red", size="2", margin_left="12px")),
                        padding="12px 20px", border_top="2px solid #0F1117",
                    ),
                    bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow="hidden",
                ),
                # Empty state
                rx.cond(TBState.can_view,
                    rx.box(rx.text("Click 'Generate' to load Trial Balance", font_size="13px", color="#94A3B8"), text_align="center", padding="40px", bg="white", border_radius="12px", border="1px solid #E1E5EE"),
                    rx.box(rx.text("Select Entities & Date", font_size="16px", font_weight="600", margin_bottom="6px"), rx.text("Choose entities and as-on date to generate Trial Balance.", font_size="13px", color="#94A3B8"), text_align="center", padding="60px 40px", bg="white", border_radius="12px", border="1px solid #E1E5EE"),
                ),
            ),
            max_width="1400px", margin="0 auto", padding="20px 24px 60px",
        ),
        _filter_modal_tb(),
        min_height="100vh", bg="#F4F6F9", on_mount=TBState.load_data,
    ))
