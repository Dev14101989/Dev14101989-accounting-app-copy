"""Transaction Mapping — link/unlink transactions across types, bidirectional."""
import json
from functools import cmp_to_key
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr

TYPE_MAP = {
    "Bill": "Expense Bill",
    "Invoice": "Invoice",
    "JE": "Journal Entry",
    "ICJE": "Inter-Company JE",
    "Bank Payment": "Bank Payment",
    "Bank Receipt": "Bank Receipt",
}
TYPE_LABELS = list(TYPE_MAP.keys())

LINKABLE_MAP = {
    "Bill": ["Bank Payment", "JE", "ICJE"],
    "Invoice": ["Bank Receipt", "JE", "ICJE"],
    "JE": ["Invoice", "Bill", "JE", "ICJE", "Bank Payment", "Bank Receipt"],
    "ICJE": ["Invoice", "Bill", "JE", "ICJE", "Bank Payment", "Bank Receipt"],
    "Bank Payment": ["Bill", "JE", "ICJE"],
    "Bank Receipt": ["Invoice", "JE", "ICJE"],
}

# ── Column definitions (same for both panels) ──
MAP_COL_KEYS = ["date", "sr_number", "amount", "name", "narration"]
MAP_COL_LABELS = {
    "date": "Date",
    "sr_number": "Txn No.",
    "amount": "Amount",
    "name": "Name",
    "narration": "Narration",
}


def _sort_value_map(d: dict, col: str):
    """Return a comparable value for sorting mapping panel rows."""
    if col == "amount":
        return d.get("amount", 0.0)
    if col == "date":
        v = d.get("date", "")
        if "/" in v and len(v) == 10:
            p = v.split("/")
            return f"{p[2]}{p[1]}{p[0]}"
        return v
    return str(d.get(col, "")).lower()


def _date_to_sortable_map(d: str) -> str:
    """Convert DD/MM/YYYY to YYYYMMDD for comparison."""
    if "/" in d and len(d) == 10:
        p = d.split("/")
        return f"{p[2]}{p[1]}{p[0]}"
    return d


class MappingState(rx.State):
    entities: list[dict] = []
    entity_name: str = ""
    left_type: str = ""
    right_type_filter: str = ""

    left_txns: list[dict] = []
    right_txns: list[dict] = []
    left_sel: list[str] = []
    right_sel: list[str] = []

    message: str = ""

    # Per-panel filter/sort state
    left_applied_filters: dict = {}
    left_sort_keys: list[dict] = []
    right_applied_filters: dict = {}
    right_sort_keys: list[dict] = []

    # Shared filter modal state
    filter_panel: str = ""          # "left" or "right"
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

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]

    def set_entity_name(self, v: str):
        self.entity_name = v
        self.left_type = ""
        self.left_txns = []; self.right_txns = []
        self.left_sel = []; self.right_sel = []
        self.message = ""

    def set_left_type(self, v: str):
        self.left_type = v
        self.left_sel = []; self.right_sel = []
        self.right_type_filter = ""
        self.message = ""
        self.left_applied_filters = {}
        self.left_sort_keys = []
        self.right_applied_filters = {}
        self.right_sort_keys = []
        if v and self.entity_name:
            self._load_panels()

    def set_right_type_filter(self, v: str):
        self.right_type_filter = v

    def _fmt_date(self, raw) -> str:
        if not raw: return ""
        s = str(raw)
        if "-" in s and len(s) >= 10:
            p = s[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return s

    def _load_txns(self, db_type: str, entity_id: int, type_label: str = "") -> list[dict]:
        client = get_client()
        if not client: return []
        res = client.table("transactions_data").select(
            "sr_number, date, name, narration, debit, credit, linked_transaction_number"
        ).eq("transaction_type", db_type).eq("entity_id", entity_id).order("sr_number", desc=True).execute()
        groups: dict = {}
        for r in (res.data or []):
            sr = r["sr_number"]
            if sr not in groups:
                linked = r.get("linked_transaction_number") or []
                if isinstance(linked, str):
                    try: linked = json.loads(linked)
                    except: linked = []
                groups[sr] = {
                    "sr_number": sr, "date": self._fmt_date(r.get("date")),
                    "name": r.get("name", "") or "", "narration": r.get("narration", "") or "",
                    "total_dr": 0.0, "total_cr": 0.0, "linked_json": json.dumps(linked),
                    "linked_count": str(len(linked)),
                    "has_links": "yes" if linked else "no",
                    "txn_type": type_label,
                }
            groups[sr]["total_dr"] += float(r.get("debit", 0) or 0)
            groups[sr]["total_cr"] += float(r.get("credit", 0) or 0)
        for g in groups.values():
            amt = g["total_dr"] if g["total_dr"] >= g["total_cr"] else g["total_cr"]
            g["amount"] = amt
            g["amount_fmt"] = fmt_inr(amt)
            g["is_positive"] = "yes"
            g["amount_str"] = str(round(amt, 2))
        return list(groups.values())

    def _load_panels(self):
        if not self.entity_name or not self.left_type: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if not entity_id: return
        db_type = TYPE_MAP.get(self.left_type, "")
        self.left_txns = self._load_txns(db_type, entity_id, self.left_type)
        right_labels = LINKABLE_MAP.get(self.left_type, [])
        all_right = []
        for rl in right_labels:
            db_rt = TYPE_MAP.get(rl, "")
            txns = self._load_txns(db_rt, entity_id, rl)
            all_right.extend(txns)
        self.right_txns = all_right

    def toggle_left(self, sr: str):
        if sr in self.left_sel:
            self.left_sel = [s for s in self.left_sel if s != sr]
        else:
            self.left_sel = self.left_sel + [sr]

    def toggle_right(self, sr: str):
        if sr in self.right_sel:
            self.right_sel = [s for s in self.right_sel if s != sr]
        else:
            self.right_sel = self.right_sel + [sr]

    # ── Filter modal methods ──

    def open_filter_modal(self, panel: str, col: str):
        self.filter_panel = panel
        self.filter_modal_col = col
        if panel == "left":
            self.filter_modal_selected = list(self.left_applied_filters.get(col, []))
        else:
            self.filter_modal_selected = list(self.right_applied_filters.get(col, []))
        self.filter_modal_search = ""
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
        if self.filter_panel == "left":
            self.left_applied_filters = {
                **self.left_applied_filters,
                col: list(self.filter_modal_selected),
            }
        else:
            self.right_applied_filters = {
                **self.right_applied_filters,
                col: list(self.filter_modal_selected),
            }
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_column_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        if self.filter_panel == "left":
            new_filters = {**self.left_applied_filters}
            new_filters.pop(col, None)
            self.left_applied_filters = new_filters
        else:
            new_filters = {**self.right_applied_filters}
            new_filters.pop(col, None)
            self.right_applied_filters = new_filters
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def _get_modal_items(self) -> list[dict]:
        col = self.filter_modal_col
        if not col:
            return []
        source = self.left_txns if self.filter_panel == "left" else self.right_txns
        if col == "amount":
            pairs = sorted(set((d.get("amount", 0), d.get("amount_fmt", "")) for d in source))
            vals = [fmt for _, fmt in pairs if fmt]
        else:
            vals = sorted(set(str(d.get(col, "")) for d in source if d.get(col, "") != ""))
        search = self.filter_modal_search.lower()
        if search:
            vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.filter_modal_selected else "no"} for v in vals]

    @rx.var
    def filter_modal_items(self) -> list[dict]:
        return self._get_modal_items()

    @rx.var
    def filter_modal_title(self) -> str:
        panel_label = "Left" if self.filter_panel == "left" else "Right"
        return f"Filter ({panel_label}): {MAP_COL_LABELS.get(self.filter_modal_col, self.filter_modal_col)}"

    @rx.var
    def show_range_inputs(self) -> bool:
        return self.filter_modal_col == "amount"

    @rx.var
    def filter_modal_count(self) -> int:
        return len(self.filter_modal_selected)

    # ── Sort ──

    def toggle_sort(self, panel: str, col: str):
        if panel == "left":
            sort_keys = self.left_sort_keys
            existing_idx = None
            for i, sk in enumerate(sort_keys):
                if sk["col"] == col:
                    existing_idx = i
                    break
            if existing_idx is not None:
                if sort_keys[existing_idx]["dir"] == "asc":
                    self.left_sort_keys = [
                        {**sk, "dir": "desc"} if i == existing_idx else sk
                        for i, sk in enumerate(sort_keys)
                    ]
                else:
                    self.left_sort_keys = [sk for i, sk in enumerate(sort_keys) if i != existing_idx]
            else:
                self.left_sort_keys = sort_keys + [{"col": col, "dir": "asc"}]
        else:
            sort_keys = self.right_sort_keys
            existing_idx = None
            for i, sk in enumerate(sort_keys):
                if sk["col"] == col:
                    existing_idx = i
                    break
            if existing_idx is not None:
                if sort_keys[existing_idx]["dir"] == "asc":
                    self.right_sort_keys = [
                        {**sk, "dir": "desc"} if i == existing_idx else sk
                        for i, sk in enumerate(sort_keys)
                    ]
                else:
                    self.right_sort_keys = [sk for i, sk in enumerate(sort_keys) if i != existing_idx]
            else:
                self.right_sort_keys = sort_keys + [{"col": col, "dir": "asc"}]

    # ── Sort / filter indicator vars ──

    @rx.var
    def left_sort_indicators(self) -> list[str]:
        result = []
        for col in MAP_COL_KEYS:
            indicator = ""
            for i, sk in enumerate(self.left_sort_keys):
                if sk["col"] == col:
                    arrow = "\u2191" if sk["dir"] == "asc" else "\u2193"
                    indicator = f"{arrow}{i+1}" if len(self.left_sort_keys) > 1 else arrow
                    break
            result.append(indicator)
        return result

    @rx.var
    def right_sort_indicators(self) -> list[str]:
        result = []
        for col in MAP_COL_KEYS:
            indicator = ""
            for i, sk in enumerate(self.right_sort_keys):
                if sk["col"] == col:
                    arrow = "\u2191" if sk["dir"] == "asc" else "\u2193"
                    indicator = f"{arrow}{i+1}" if len(self.right_sort_keys) > 1 else arrow
                    break
            result.append(indicator)
        return result

    @rx.var
    def left_filter_flags(self) -> list[str]:
        result = []
        for col in MAP_COL_KEYS:
            has = bool(self.left_applied_filters.get(col))
            result.append("active" if has else "")
        return result

    @rx.var
    def right_filter_flags(self) -> list[str]:
        result = []
        for col in MAP_COL_KEYS:
            has = bool(self.right_applied_filters.get(col))
            result.append("active" if has else "")
        return result

    # ── Filtered + sorted panel vars ──

    @rx.var
    def left_filtered_txns(self) -> list[dict]:
        data = self.left_txns
        for col, selected in self.left_applied_filters.items():
            if not selected:
                continue
            if col == "amount":
                data = [d for d in data if d.get("amount_fmt", "") in selected]
            else:
                data = [d for d in data if str(d.get(col, "")) in selected]
        if self.left_sort_keys:
            sort_keys = self.left_sort_keys
            def compare_left(a, b):
                for sk in sort_keys:
                    ka = _sort_value_map(a, sk["col"])
                    kb = _sort_value_map(b, sk["col"])
                    if ka < kb:
                        return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb:
                        return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare_left))
        return data

    @rx.var
    def filtered_right_txns(self) -> list[dict]:
        # First apply the type pill filter
        data = self.right_txns
        if self.right_type_filter:
            data = [t for t in data if t.get("txn_type") == self.right_type_filter]
        # Then apply column filters
        for col, selected in self.right_applied_filters.items():
            if not selected:
                continue
            if col == "amount":
                data = [d for d in data if d.get("amount_fmt", "") in selected]
            else:
                data = [d for d in data if str(d.get(col, "")) in selected]
        if self.right_sort_keys:
            sort_keys = self.right_sort_keys
            def compare_right(a, b):
                for sk in sort_keys:
                    ka = _sort_value_map(a, sk["col"])
                    kb = _sort_value_map(b, sk["col"])
                    if ka < kb:
                        return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb:
                        return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare_right))
        return data

    @rx.var
    def right_labels(self) -> list[str]: return LINKABLE_MAP.get(self.left_type, [])

    @rx.var
    def left_count(self) -> int: return len(self.left_filtered_txns)

    @rx.var
    def right_count(self) -> int: return len(self.filtered_right_txns)

    @rx.var
    def left_linked_count(self) -> int: return len([t for t in self.left_filtered_txns if t["has_links"] == "yes"])

    @rx.var
    def left_unlinked_count(self) -> int: return len([t for t in self.left_filtered_txns if t["has_links"] == "no"])

    @rx.var
    def left_sel_count(self) -> int: return len(self.left_sel)

    @rx.var
    def right_sel_count(self) -> int: return len(self.right_sel)

    @rx.var
    def left_sel_amt(self) -> float:
        return sum(float(t["amount_str"]) for t in self.left_txns if t["sr_number"] in self.left_sel)

    @rx.var
    def right_sel_amt(self) -> float:
        return sum(float(t["amount_str"]) for t in self.right_txns if t["sr_number"] in self.right_sel)

    @rx.var
    def left_sel_amt_fmt(self) -> str: return fmt_inr(self.left_sel_amt)

    @rx.var
    def right_sel_amt_fmt(self) -> str: return fmt_inr(self.right_sel_amt)

    @rx.var
    def total_sel_amt(self) -> float: return self.left_sel_amt + self.right_sel_amt

    @rx.var
    def total_sel_amt_fmt(self) -> str: return fmt_inr(self.total_sel_amt)

    @rx.var
    def can_link(self) -> bool: return len(self.left_sel) > 0 and len(self.right_sel) > 0

    @rx.var
    def has_selection(self) -> bool: return len(self.left_sel) > 0 or len(self.right_sel) > 0

    @rx.var
    def has_panels(self) -> bool: return bool(self.entity_name and self.left_type)

    def handle_link(self):
        if not self.left_sel or not self.right_sel: return
        client = get_client()
        if not client: return
        l_srs = list(self.left_sel); r_srs = list(self.right_sel)
        for sr in l_srs:
            res = client.table("transactions_data").select("id, linked_transaction_number").eq("sr_number", sr).limit(1).execute()
            if not res.data: continue
            existing = res.data[0].get("linked_transaction_number") or []
            if isinstance(existing, str):
                try: existing = json.loads(existing)
                except: existing = []
            updated = list(set(existing + r_srs))
            client.table("transactions_data").update({"linked_transaction_number": updated}).eq("sr_number", sr).execute()
        for sr in r_srs:
            res = client.table("transactions_data").select("id, linked_transaction_number").eq("sr_number", sr).limit(1).execute()
            if not res.data: continue
            existing = res.data[0].get("linked_transaction_number") or []
            if isinstance(existing, str):
                try: existing = json.loads(existing)
                except: existing = []
            updated = list(set(existing + l_srs))
            client.table("transactions_data").update({"linked_transaction_number": updated}).eq("sr_number", sr).execute()
        self.message = f"Linked {len(l_srs)} left x {len(r_srs)} right"
        self.left_sel = []; self.right_sel = []
        self._load_panels()

    def clear_selection(self):
        self.left_sel = []; self.right_sel = []


# ── UI helpers ──

def _filter_item_row_map(item: dict) -> rx.Component:
    """Checkbox-like row for filter modal."""
    return rx.hstack(
        rx.cond(
            item["selected"] == "yes",
            rx.icon("square-check", size=14, color="#4361EE"),
            rx.icon("square", size=14, color="#CBD5E1"),
        ),
        rx.text(item["value"], font_size="13px"),
        on_click=MappingState.toggle_filter_item(item["value"]),
        cursor="pointer",
        spacing="2",
        padding="4px 8px",
        _hover={"bg": "#F3F4F6"},
        border_radius="4px",
        width="100%",
    )


def _col_header_left(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    """Column header for left panel with sort + filter."""
    is_filtered = MappingState.left_filter_flags[col_index] == "active"
    has_sort = MappingState.left_sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#4361EE", "inherit"),
                ),
                rx.text(
                    MappingState.left_sort_indicators[col_index],
                    font_size="10px", color="#4361EE", font_weight="700",
                ),
                spacing="1",
                on_click=MappingState.toggle_sort("left", col_key),
                cursor="pointer",
                _hover={"color": "#4361EE"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=MappingState.open_filter_modal("left", col_key),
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


def _col_header_right(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    """Column header for right panel with sort + filter."""
    is_filtered = MappingState.right_filter_flags[col_index] == "active"
    has_sort = MappingState.right_sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#4361EE", "inherit"),
                ),
                rx.text(
                    MappingState.right_sort_indicators[col_index],
                    font_size="10px", color="#4361EE", font_weight="700",
                ),
                spacing="1",
                on_click=MappingState.toggle_sort("right", col_key),
                cursor="pointer",
                _hover={"color": "#4361EE"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=MappingState.open_filter_modal("right", col_key),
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


def _filter_modal_map() -> rx.Component:
    """Shared filter modal for both left and right mapping panels."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(MappingState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    # Range inputs (amount only)
                    rx.cond(
                        MappingState.show_range_inputs,
                        rx.box(
                            rx.text("RANGE", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                            rx.hstack(
                                rx.input(
                                    value=MappingState.filter_modal_range_from,
                                    on_change=MappingState.set_filter_modal_range_from,
                                    placeholder="Min",
                                    size="2", flex="1",
                                ),
                                rx.text("to", font_size="12px", color="#94A3B8"),
                                rx.input(
                                    value=MappingState.filter_modal_range_to,
                                    on_change=MappingState.set_filter_modal_range_to,
                                    placeholder="Max",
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
                        value=MappingState.filter_modal_search,
                        on_change=MappingState.set_filter_modal_search,
                        placeholder="Search values...",
                        size="2", margin_bottom="8px", width="100%",
                    ),
                    # Select All / Clear
                    rx.hstack(
                        rx.button("Select All", on_click=MappingState.select_all_filter_items, variant="ghost", size="1", color_scheme="blue"),
                        rx.button("Clear", on_click=MappingState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(MappingState.filter_modal_count, " selected", font_size="11px", color="#94A3B8"),
                        spacing="2", margin_bottom="4px",
                    ),
                    # Checkbox list
                    rx.box(
                        rx.foreach(MappingState.filter_modal_items, _filter_item_row_map),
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
                rx.button("Clear Filter", on_click=MappingState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=MappingState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=MappingState.apply_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=MappingState.close_filter_modal,
            max_width="480px",
        ),
        open=MappingState.filter_modal_open,
        on_open_change=lambda v: MappingState.close_filter_modal(),
    )


def _left_row(t: dict, index: int) -> rx.Component:
    is_sel = MappingState.left_sel.contains(t["sr_number"])
    has_links = t["has_links"] == "yes"
    is_pos = t["is_positive"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=is_sel, on_change=lambda v: MappingState.toggle_left(t["sr_number"])), width="30px", text_align="center"),
        rx.table.cell(rx.text(t["date"], font_size="11px"), min_width="70px"),
        rx.table.cell(rx.vstack(rx.hstack(rx.text(t["sr_number"], font_size="10px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.cond(has_links, rx.badge("Linked", color_scheme="yellow", size="1", variant="soft"), rx.fragment()), spacing="2"), rx.cond(has_links, rx.text(t["linked_count"], " linked", font_size="9px", color="#92400E"), rx.fragment()), spacing="1"), min_width="130px"),
        rx.table.cell(rx.text("₹ ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color=rx.cond(is_pos, "#059669", "#DC2626")), text_align="right", min_width="90px"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#5C6475", max_width="100px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="100px"),
        rx.table.cell(rx.text(t["narration"], font_size="11px", color="#5C6475", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="120px"),
        bg=rx.cond(is_sel, "#EEF2FF", "white"), _hover={"bg": rx.cond(is_sel, "#EEF2FF", "#F8FAFC")},
    )

def _right_row(t: dict, index: int) -> rx.Component:
    is_sel = MappingState.right_sel.contains(t["sr_number"])
    has_links = t["has_links"] == "yes"
    is_pos = t["is_positive"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=is_sel, on_change=lambda v: MappingState.toggle_right(t["sr_number"])), width="30px", text_align="center"),
        rx.table.cell(rx.text(t["date"], font_size="11px"), min_width="70px"),
        rx.table.cell(rx.vstack(rx.hstack(rx.text(t["sr_number"], font_size="10px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.badge(t["txn_type"], color_scheme="green", size="1", variant="soft"), rx.cond(has_links, rx.badge("Linked", color_scheme="yellow", size="1", variant="soft"), rx.fragment()), spacing="2"), spacing="1"), min_width="140px"),
        rx.table.cell(rx.text("₹ ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color=rx.cond(is_pos, "#059669", "#DC2626")), text_align="right", min_width="90px"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#5C6475", max_width="100px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="100px"),
        rx.table.cell(rx.text(t["narration"], font_size="11px", color="#5C6475", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="120px"),
        bg=rx.cond(is_sel, "#E9F9EF", "white"), _hover={"bg": rx.cond(is_sel, "#E9F9EF", "#F8FAFC")},
    )

def _type_pill(label: str) -> rx.Component:
    is_active = MappingState.right_type_filter == label
    return rx.button(label, on_click=MappingState.set_right_type_filter(label), size="1", variant=rx.cond(is_active, "solid", "outline"), color_scheme=rx.cond(is_active, "blue", "gray"))


def mapping_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(rx.hstack(rx.box(rx.text("TM", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4361EE, #059669)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Transaction Mapping", size="4"), rx.text("Link related transactions", font_size="11px", color="#94A3B8")), spacing="3"), rx.cond(MappingState.message != "", rx.badge(MappingState.message, color_scheme="green", size="2"), rx.fragment()), justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100"),
        rx.box(
            # Header controls
            rx.box(rx.hstack(rx.box(rx.text("Entity *", font_size="11px", font_weight="600", color="#5C6475"), rx.select(MappingState.entity_name_list, value=MappingState.entity_name, placeholder="Select entity...", on_change=MappingState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.text("Left Side Type *", font_size="11px", font_weight="600", color="#5C6475"), rx.select(TYPE_LABELS, value=MappingState.left_type, placeholder="Select type...", on_change=MappingState.set_left_type, size="2", margin_top="4px", width="100%"), flex="1"), rx.cond(MappingState.has_panels, rx.box(rx.text("Right side linkable:", font_size="11px", color="#5C6475"), rx.text(MappingState.right_labels.join(", "), font_size="12px", font_weight="600", color="#059669", margin_top="4px"), flex="2"), rx.box(flex="2")), spacing="4", width="100%"), bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="16px"),
            # Empty state
            rx.cond(MappingState.has_panels, rx.fragment(), rx.box(rx.text("Select Entity & Transaction Type", font_size="16px", font_weight="600", margin_bottom="6px"), rx.text("Choose an entity, then a transaction type for the left panel.", font_size="13px", color="#94A3B8"), text_align="center", padding="60px 40px", bg="white", border_radius="12px", border="1px solid #E1E5EE")),
            # Action bar + panels
            rx.cond(MappingState.has_panels, rx.vstack(
                rx.cond(MappingState.has_selection,
                    rx.hstack(
                        rx.text(MappingState.left_sel_count, " left, ", MappingState.right_sel_count, " right selected", font_size="12px", color="#5C6475"),
                        rx.spacer(),
                        rx.button("Clear", on_click=MappingState.clear_selection, variant="outline", size="2"),
                        rx.button("Link Selected", on_click=MappingState.handle_link, color_scheme="green", size="2", disabled=rx.cond(MappingState.can_link, False, True)),
                        spacing="3", padding="10px 16px", bg="#F0F2F6", border_radius="8px", border="1px solid #E1E5EE", margin_bottom="12px",
                    ),
                    rx.fragment()
                ),
                rx.hstack(
                    # LEFT
                    rx.box(rx.hstack(rx.text(MappingState.left_type, font_size="13px", font_weight="700", color="#4361EE"), rx.spacer(), rx.text(MappingState.left_count, " total", font_size="10px", color="#5C6475"), rx.badge(MappingState.left_linked_count, " linked", color_scheme="yellow", size="1"), rx.badge(MappingState.left_unlinked_count, " unlinked", color_scheme="gray", size="1"), spacing="2", padding="10px 14px", border_bottom="2px solid #4361EE"), rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("", width="30px"), _col_header_left("Date", 0, "date", min_width="70px"), _col_header_left("Txn No.", 1, "sr_number", min_width="130px"), _col_header_left("Amount", 2, "amount", min_width="90px", text_align="right"), _col_header_left("Name", 3, "name", min_width="100px"), _col_header_left("Narration", 4, "narration", min_width="120px"))), rx.table.body(rx.foreach(MappingState.left_filtered_txns, lambda t, idx: _left_row(t, idx))), width="100%"), overflow_x="auto", max_height="60vh", overflow_y="auto"), bg="white", border_radius="12px", border="1px solid #D4DAFA", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow="hidden", flex="1"),
                    # CENTER
                    rx.box(rx.box(width="2px", flex="1", bg="#E1E5EE", border_radius="2px"), rx.box(rx.text("🔗", font_size="14px"), width="32px", height="32px", border_radius="50%", bg=rx.cond(MappingState.can_link, "#059669", "#F0F2F6"), display="flex", align_items="center", justify_content="center"), rx.box(width="2px", flex="1", bg="#E1E5EE", border_radius="2px"), display="flex", flex_direction="column", align_items="center", justify_content="center", padding="0 6px", min_width="40px"),
                    # RIGHT
                    rx.box(rx.hstack(rx.text("Linkable", font_size="13px", font_weight="700", color="#059669"), rx.spacer(), rx.text(MappingState.right_count, " shown", font_size="10px", color="#5C6475"), spacing="2", padding="10px 14px", border_bottom="2px solid #059669"), rx.hstack(rx.button("All", on_click=MappingState.set_right_type_filter(""), size="1", variant=rx.cond(MappingState.right_type_filter == "", "solid", "outline"), color_scheme=rx.cond(MappingState.right_type_filter == "", "green", "gray")), rx.foreach(MappingState.right_labels, lambda label: _type_pill(label)), spacing="2", padding="8px 14px", flex_wrap="wrap"), rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("", width="30px"), _col_header_right("Date", 0, "date", min_width="70px"), _col_header_right("Txn No.", 1, "sr_number", min_width="140px"), _col_header_right("Amount", 2, "amount", min_width="90px", text_align="right"), _col_header_right("Name", 3, "name", min_width="100px"), _col_header_right("Narration", 4, "narration", min_width="120px"))), rx.table.body(rx.foreach(MappingState.filtered_right_txns, lambda t, idx: _right_row(t, idx))), width="100%"), overflow_x="auto", max_height="60vh", overflow_y="auto"), bg="white", border_radius="12px", border="1px solid #A7F3D0", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow="hidden", flex="1"),
                    spacing="0", width="100%",
                ),
                spacing="0", width="100%",
            ), rx.fragment()),
            padding="24px 28px 60px",
        ),
        _filter_modal_map(),
        min_height="100vh", bg="#F4F6F9", on_mount=MappingState.load_data,
    ))
