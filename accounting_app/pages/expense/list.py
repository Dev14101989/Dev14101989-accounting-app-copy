"""Expense Bill List — column filters, multi-sort, linked count, flex layout."""
import json
import reflex as rx
from functools import cmp_to_key
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr
from accounting_app.state.close_utils import get_all_close_settings, is_date_locked, is_period_locked


# ── Column definitions ──
COL_KEYS = [
    "date", "sr_number", "entity_name", "document_number", "vendor_name",
    "narration", "period", "ded", "terms", "gross", "cgst", "sgst", "igst",
    "tds", "net", "is_draft", "is_void", "void_date", "linked_count", "first_gl_name",
]
COL_LABELS = {
    "date": "Date", "sr_number": "Expense #", "entity_name": "Entity",
    "document_number": "Doc No.", "vendor_name": "Name", "narration": "Narration",
    "period": "Period", "ded": "Other Ded.", "terms": "Terms",
    "gross": "Gross", "cgst": "CGST", "sgst": "SGST", "igst": "IGST",
    "tds": "TDS", "net": "Net Amt",
    "is_draft": "Draft?", "is_void": "Void?", "void_date": "Void Date",
    "linked_count": "Linked", "first_gl_name": "GL",
}


def _sort_value(b: dict, col: str):
    if col in ("gross", "cgst", "sgst", "igst", "tds", "net", "ded"):
        return b.get(col, 0.0)
    if col in ("date", "void_date"):
        d = b.get(col, "")
        if "/" in d and len(d) == 10:
            p = d.split("/")
            return f"{p[2]}{p[1]}{p[0]}"
        return d
    return str(b.get(col, "")).lower()


def _date_to_sortable(d: str) -> str:
    if "/" in d and len(d) == 10:
        p = d.split("/")
        return f"{p[2]}{p[1]}{p[0]}"
    return d


class ExpListState(rx.State):
    bill_list: list[dict] = []
    view_lines: list[dict] = []
    viewing_sr: str = ""

    # Global search
    filter_search: str = ""

    # Per-column multi-select filters
    applied_filters: dict = {}

    # Range filters
    date_range_from: str = ""
    date_range_to: str = ""
    gross_range_min: str = ""
    gross_range_max: str = ""
    net_range_min: str = ""
    net_range_max: str = ""
    void_date_range_from: str = ""
    void_date_range_to: str = ""

    # Sort
    sort_keys: list[dict] = []

    # Filter modal state
    filter_modal_open: bool = False
    filter_modal_col: str = ""
    filter_modal_selected: list[str] = []
    filter_modal_search: str = ""
    filter_modal_range_from: str = ""
    filter_modal_range_to: str = ""

    # Toast
    toast_message: str = ""

    def _fmt_date(self, raw: str) -> str:
        if "-" in raw and len(raw) == 10:
            dp = raw.split("-")
            return f"{dp[2]}/{dp[1]}/{dp[0]}"
        return raw

    def load_data(self):
        client = get_client()
        if not client:
            return
        params = self.router.page.params
        saved = params.get("saved", "")
        if saved:
            self.toast_message = f"{saved} saved successfully"
        self._load_list()

    def _load_list(self):
        client = get_client()
        if not client:
            return
        res = client.table("transactions_data").select(
            "sr_number, date, entity_id, period, narration, document_number, document_link, is_draft, is_void, void_date, name, gl_id, debit, credit, basic_amount_inr, linked_transaction_number, entity:entity_id(name), gl:gl_id(name)"
        ).eq("transaction_type", "Expense Bill").order("sr_number", desc=True).execute()
        close_settings = get_all_close_settings(client)
        groups: dict = {}
        for r in (res.data or []):
            sr = r["sr_number"]
            if sr not in groups:
                ent = r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else ""
                vd = r.get("void_date")
                vds = self._fmt_date(str(vd)) if vd else ""
                linked = r.get("linked_transaction_number") or []
                if isinstance(linked, str):
                    try:
                        linked = json.loads(linked)
                    except Exception:
                        linked = []
                lc = len(linked) if linked else 0
                groups[sr] = {
                    "sr_number": sr,
                    "date": self._fmt_date(str(r.get("date", ""))),
                    "entity_name": ent,
                    "entity_id": r.get("entity_id"),
                    "document_number": r.get("document_number", "") or "",
                    "vendor_name": r.get("name", "") or "",
                    "narration": r.get("narration", "") or "",
                    "period": r.get("period", ""),
                    "document_link": r.get("document_link", "") or "",
                    "is_draft": "Yes" if r.get("is_draft") else "No",
                    "is_void": "Yes" if r.get("is_void") else "No",
                    "void_date": vds,
                    "terms": "",
                    "gross": 0.0, "cgst": 0.0, "sgst": 0.0, "igst": 0.0,
                    "tds": 0.0, "ded": 0.0, "net": 0.0, "basic": 0.0,
                    "gl_set": set(),
                    "linked_count": str(lc) if lc > 0 else "",
                    "has_links": "yes" if lc > 0 else "no",
                }
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            groups[sr]["gl_set"].add(gl_name)
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            name = r.get("name", "") or ""
            if name == "GST Input CGST":
                groups[sr]["cgst"] += dr
            elif name == "GST Input SGST":
                groups[sr]["sgst"] += dr
            elif name == "GST Input IGST":
                groups[sr]["igst"] += dr
            elif name == "TDS Payable":
                groups[sr]["tds"] += cr
            elif dr > 0 and float(r.get("basic_amount_inr", 0) or 0) > 0:
                groups[sr]["basic"] += dr
            elif cr > 0 and gl_name == name:
                groups[sr]["net"] += cr

        gl_terms: dict = {}
        gl_res = client.table("gl").select("name, terms").execute()
        for g in (gl_res.data or []):
            if g.get("terms"):
                gl_terms[g["name"]] = g["terms"]

        for g in groups.values():
            g["gross"] = g["basic"] + g["cgst"] + g["sgst"] + g["igst"]
            if g["net"] > 0 and g["gross"] > 0:
                g["ded"] = g["gross"] - g["tds"] - g["net"]
            else:
                g["ded"] = 0.0

        for g in groups.values():
            g["gross_fmt"] = fmt_inr(g["gross"])
            g["cgst_fmt"] = fmt_inr(g["cgst"])
            g["sgst_fmt"] = fmt_inr(g["sgst"])
            g["igst_fmt"] = fmt_inr(g["igst"])
            g["tds_fmt"] = fmt_inr(g["tds"])
            g["ded_fmt"] = fmt_inr(g["ded"])
            g["net_fmt"] = fmt_inr(g["net"])
            gl_names = sorted(n for n in g["gl_set"] if n)
            g["first_gl_name"] = gl_names[0] if gl_names else ""
            g["all_gl_names"] = ", ".join(gl_names)
            g["terms"] = gl_terms.get(g["vendor_name"], "")
            del g["gl_set"]
        for g in groups.values():
            eid = g.get("entity_id")
            cs = close_settings.get(eid, {}) if eid else {}
            dl = is_date_locked(g["date"], cs.get("closed_date", ""))
            pl = is_period_locked(g["period"], cs.get("closed_period", ""))
            g["is_locked"] = "yes" if (dl and pl) else "no"
        self.bill_list = list(groups.values())

    # ── Filter modal ──
    def open_filter_modal(self, col: str):
        self.filter_modal_col = col
        self.filter_modal_selected = list(self.applied_filters.get(col, []))
        self.filter_modal_search = ""
        if col == "date":
            self.filter_modal_range_from = self.date_range_from
            self.filter_modal_range_to = self.date_range_to
        elif col == "gross":
            self.filter_modal_range_from = self.gross_range_min
            self.filter_modal_range_to = self.gross_range_max
        elif col == "net":
            self.filter_modal_range_from = self.net_range_min
            self.filter_modal_range_to = self.net_range_max
        elif col == "void_date":
            self.filter_modal_range_from = self.void_date_range_from
            self.filter_modal_range_to = self.void_date_range_to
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
        self.filter_modal_selected = [item["value"] for item in items]

    def clear_all_filter_items(self):
        self.filter_modal_selected = []

    def apply_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        self.applied_filters = {**self.applied_filters, col: list(self.filter_modal_selected)}
        if col == "date":
            self.date_range_from = self.filter_modal_range_from
            self.date_range_to = self.filter_modal_range_to
        elif col == "gross":
            self.gross_range_min = self.filter_modal_range_from
            self.gross_range_max = self.filter_modal_range_to
        elif col == "net":
            self.net_range_min = self.filter_modal_range_from
            self.net_range_max = self.filter_modal_range_to
        elif col == "void_date":
            self.void_date_range_from = self.filter_modal_range_from
            self.void_date_range_to = self.filter_modal_range_to
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_column_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        new_filters = {**self.applied_filters}
        new_filters.pop(col, None)
        self.applied_filters = new_filters
        if col == "date":
            self.date_range_from = ""
            self.date_range_to = ""
        elif col == "gross":
            self.gross_range_min = ""
            self.gross_range_max = ""
        elif col == "net":
            self.net_range_min = ""
            self.net_range_max = ""
        elif col == "void_date":
            self.void_date_range_from = ""
            self.void_date_range_to = ""
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def _get_modal_items(self) -> list[dict]:
        col = self.filter_modal_col
        if not col:
            return []
        if col in ("gross", "cgst", "sgst", "igst", "tds", "net", "ded"):
            fmt_key = f"{col}_fmt"
            pairs = sorted(set((b.get(col, 0), b.get(fmt_key, "")) for b in self.bill_list))
            vals = [fmt for _, fmt in pairs if fmt]
        elif col == "first_gl_name":
            gl_set = set()
            for b in self.bill_list:
                for gl in b.get("all_gl_names", "").split(", "):
                    if gl: gl_set.add(gl)
            vals = sorted(gl_set)
        else:
            vals = sorted(set(str(b.get(col, "")) for b in self.bill_list if b.get(col, "") != ""))
        search = self.filter_modal_search.lower()
        if search:
            vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.filter_modal_selected else "no"} for v in vals]

    @rx.var
    def filter_modal_items(self) -> list[dict]:
        return self._get_modal_items()

    @rx.var
    def filter_modal_title(self) -> str:
        return f"Filter: {COL_LABELS.get(self.filter_modal_col, self.filter_modal_col)}"

    @rx.var
    def show_range_inputs(self) -> bool:
        return self.filter_modal_col in ("date", "gross", "net", "void_date")

    @rx.var
    def range_label_from(self) -> str:
        if self.filter_modal_col in ("date", "void_date"):
            return "From (DD/MM/YYYY)"
        return "Min"

    @rx.var
    def range_label_to(self) -> str:
        if self.filter_modal_col in ("date", "void_date"):
            return "To (DD/MM/YYYY)"
        return "Max"

    @rx.var
    def filter_modal_count(self) -> int:
        return len(self.filter_modal_selected)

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

    def clear_all_filters(self):
        self.applied_filters = {}
        self.date_range_from = ""
        self.date_range_to = ""
        self.gross_range_min = ""
        self.gross_range_max = ""
        self.net_range_min = ""
        self.net_range_max = ""
        self.void_date_range_from = ""
        self.void_date_range_to = ""
        self.filter_search = ""
        self.sort_keys = []

    def set_filter_search(self, v: str):
        self.filter_search = v

    def dismiss_toast(self):
        self.toast_message = ""

    @rx.var
    def has_toast(self) -> bool:
        return self.toast_message != ""

    @rx.var
    def sort_indicators(self) -> list[str]:
        result = []
        for col in COL_KEYS:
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
        for col in COL_KEYS:
            has = bool(self.applied_filters.get(col))
            if col == "date":
                has = has or bool(self.date_range_from) or bool(self.date_range_to)
            elif col == "gross":
                has = has or bool(self.gross_range_min) or bool(self.gross_range_max)
            elif col == "net":
                has = has or bool(self.net_range_min) or bool(self.net_range_max)
            elif col == "void_date":
                has = has or bool(self.void_date_range_from) or bool(self.void_date_range_to)
            result.append("active" if has else "")
        return result

    @rx.var
    def has_active_filters(self) -> bool:
        if any(self.applied_filters.get(col) for col in self.applied_filters):
            return True
        return bool(
            self.date_range_from or self.date_range_to
            or self.gross_range_min or self.gross_range_max
            or self.net_range_min or self.net_range_max
            or self.void_date_range_from or self.void_date_range_to
            or self.filter_search or self.sort_keys
        )

    # ── Inline view ──
    def view_bill(self, sr_number: str):
        if self.viewing_sr == sr_number:
            self.viewing_sr = ""
            self.view_lines = []
            return
        self.viewing_sr = sr_number
        client = get_client()
        if not client:
            return
        res = client.table("transactions_data").select(
            "gl_id, name, debit, credit, amount_base_currency, basic_amount_inr, cgst_rate, sgst_rate, igst_rate, gl:gl_id(name)"
        ).eq("sr_number", sr_number).eq("transaction_type", "Expense Bill").execute()
        lines = []
        for r in (res.data or []):
            dr = float(r.get("debit", 0) or 0)
            ba = float(r.get("basic_amount_inr", 0) or 0)
            # Only show expense line items (debit > 0 and basic_amount_inr > 0)
            if dr <= 0 or ba <= 0:
                continue
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            cgst_rate = float(r.get("cgst_rate", 0) or 0)
            sgst_rate = float(r.get("sgst_rate", 0) or 0)
            igst_rate = float(r.get("igst_rate", 0) or 0)
            cgst_amt = ba * cgst_rate / 100 if cgst_rate else 0.0
            sgst_amt = ba * sgst_rate / 100 if sgst_rate else 0.0
            igst_amt = ba * igst_rate / 100 if igst_rate else 0.0
            gst_pct = cgst_rate + sgst_rate + igst_rate
            gross = ba + ba * gst_pct / 100
            lines.append({
                "gl_name": gl_name,
                "name": r.get("name", "") or "",
                "base_fmt": fmt_inr(float(r.get("amount_base_currency", 0) or 0)),
                "basic_fmt": fmt_inr(ba),
                "cgst_fmt": fmt_inr(cgst_amt),
                "sgst_fmt": fmt_inr(sgst_amt),
                "igst_fmt": fmt_inr(igst_amt),
                "gross_fmt": fmt_inr(gross),
            })
        self.view_lines = lines

    def close_view(self):
        self.viewing_sr = ""
        self.view_lines = []

    def edit_bill(self, sr: str):
        return rx.redirect(f"/expense/edit?sr={sr}")

    def view_bill_page(self, sr: str):
        return rx.redirect(f"/expense/view?sr={sr}")

    def copy_bill(self, sr: str):
        return rx.redirect(f"/expense/add?copy={sr}")

    # ── Filtered & sorted list ──
    @rx.var
    def filtered_list(self) -> list[dict]:
        data = self.bill_list

        # Global search
        if self.filter_search:
            s = self.filter_search.lower()
            data = [b for b in data if
                    s in b["sr_number"].lower() or
                    s in b["narration"].lower() or
                    s in b["vendor_name"].lower() or
                    s in b["document_number"].lower() or
                    s in b["entity_name"].lower() or
                    s in b["period"].lower()]

        # Per-column multi-select filters
        for col, selected in self.applied_filters.items():
            if not selected:
                continue
            if col in ("gross", "cgst", "sgst", "igst", "tds", "net", "ded"):
                fmt_key = f"{col}_fmt"
                data = [b for b in data if b.get(fmt_key, "") in selected]
            elif col == "first_gl_name":
                data = [b for b in data if any(gl in selected for gl in b.get("all_gl_names", "").split(", ") if gl)]
            else:
                data = [b for b in data if str(b.get(col, "")) in selected]

        # Date range
        if self.date_range_from:
            from_s = _date_to_sortable(self.date_range_from)
            data = [b for b in data if _date_to_sortable(b.get("date", "")) >= from_s]
        if self.date_range_to:
            to_s = _date_to_sortable(self.date_range_to)
            data = [b for b in data if _date_to_sortable(b.get("date", "")) <= to_s]

        # Gross range
        if self.gross_range_min:
            try:
                mn = float(self.gross_range_min)
                data = [b for b in data if b.get("gross", 0) >= mn]
            except ValueError:
                pass
        if self.gross_range_max:
            try:
                mx = float(self.gross_range_max)
                data = [b for b in data if b.get("gross", 0) <= mx]
            except ValueError:
                pass

        # Net range
        if self.net_range_min:
            try:
                mn = float(self.net_range_min)
                data = [b for b in data if b.get("net", 0) >= mn]
            except ValueError:
                pass
        if self.net_range_max:
            try:
                mx = float(self.net_range_max)
                data = [b for b in data if b.get("net", 0) <= mx]
            except ValueError:
                pass

        # Void date range
        if self.void_date_range_from:
            from_s = _date_to_sortable(self.void_date_range_from)
            data = [b for b in data if b.get("void_date") and _date_to_sortable(b["void_date"]) >= from_s]
        if self.void_date_range_to:
            to_s = _date_to_sortable(self.void_date_range_to)
            data = [b for b in data if b.get("void_date") and _date_to_sortable(b["void_date"]) <= to_s]

        # Multi-column sort
        if self.sort_keys:
            def compare(a, b):
                for sk in self.sort_keys:
                    ka = _sort_value(a, sk["col"])
                    kb = _sort_value(b, sk["col"])
                    if ka < kb:
                        return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb:
                        return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare))

        return data

    @rx.var
    def result_count(self) -> int:
        return len(self.filtered_list)

    @rx.var
    def has_view(self) -> bool:
        return self.viewing_sr != ""


# ── Render helpers ──

def _filter_item_row(item: dict) -> rx.Component:
    return rx.hstack(
        rx.cond(
            item["selected"] == "yes",
            rx.icon("square-check", size=14, color="#4361EE"),
            rx.icon("square", size=14, color="#CBD5E1"),
        ),
        rx.text(item["value"], font_size="13px"),
        on_click=ExpListState.toggle_filter_item(item["value"]),
        cursor="pointer",
        spacing="2",
        padding="4px 8px",
        _hover={"bg": "#F3F4F6"},
        border_radius="4px",
        width="100%",
    )


def _col_header(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    is_filtered = ExpListState.filter_active_flags[col_index] == "active"
    has_sort = ExpListState.sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#4361EE", "inherit"),
                ),
                rx.text(
                    ExpListState.sort_indicators[col_index],
                    font_size="10px", color="#4361EE", font_weight="700",
                ),
                spacing="1",
                on_click=ExpListState.toggle_sort(col_key),
                cursor="pointer",
                _hover={"color": "#4361EE"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=ExpListState.open_filter_modal(col_key),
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
            ),
            spacing="1", align="center",
        ),
        bg=rx.cond(is_active, "#EEF2FF", "transparent"),
        border_bottom=rx.cond(is_active, "2px solid #4361EE", "none"),
        **kwargs,
    )


def _view_line_row(line: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(line["gl_name"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.text(line["name"], font_size="12px", color="#5C6475")),
        rx.table.cell(rx.text("\u20b9 ", line["base_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("\u20b9 ", line["basic_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("\u20b9 ", line["cgst_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("\u20b9 ", line["sgst_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("\u20b9 ", line["igst_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("\u20b9 ", line["gross_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
    )


def _bill_row(b: dict, index: int) -> rx.Component:
    is_void = b["is_void"] == "Yes"
    is_draft = b["is_draft"] == "Yes"
    is_active = ExpListState.viewing_sr == b["sr_number"]
    click = ExpListState.view_bill(b["sr_number"])

    return rx.fragment(
        rx.table.row(
            rx.table.cell(rx.text(b["date"], font_size="11px"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["sr_number"], font_size="11px", font_weight="600", font_family="'JetBrains Mono', monospace", color="#DC2626"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["entity_name"], font_size="11px", font_weight="500"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["document_number"], font_size="11px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["vendor_name"], font_size="11px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["narration"], font_size="11px", color="#5C6475", max_width="140px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["period"], font_size="11px"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["ded_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["terms"], font_size="11px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["gross_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["cgst_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["sgst_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["igst_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["tds_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text("\u20b9 ", b["net_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#DC2626"), text_align="right", on_click=click, cursor="pointer"),
            rx.table.cell(rx.cond(is_draft, rx.badge("Yes", color_scheme="yellow", size="1"), rx.text("No", font_size="11px", color="#94A3B8")), text_align="center", on_click=click, cursor="pointer"),
            rx.table.cell(rx.cond(is_void, rx.badge("VOID", color_scheme="red", size="1"), rx.text("\u2014", color="#CBD5E1")), text_align="center", on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(b["void_date"], font_size="11px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(
                rx.cond(b["has_links"] == "yes", rx.badge(b["linked_count"], " linked", color_scheme="yellow", size="1"), rx.text("\u2014", color="#CBD5E1")),
                text_align="center", on_click=click, cursor="pointer",
            ),
            rx.table.cell(rx.text(b["first_gl_name"], font_size="11px", color="#5C6475", max_width="140px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), on_click=click, cursor="pointer"),
            rx.table.cell(
                rx.hstack(
                    rx.button("View", on_click=ExpListState.view_bill_page(b["sr_number"]), variant="outline", color_scheme="blue", size="1"),
                    rx.cond(
                        b["is_locked"] == "yes",
                        rx.button("Edit", size="1", variant="outline", disabled=True, color_scheme="gray", cursor="not-allowed"),
                        rx.button("Edit", on_click=ExpListState.edit_bill(b["sr_number"]), variant="outline", size="1"),
                    ),
                    rx.button("Copy", on_click=ExpListState.copy_bill(b["sr_number"]), variant="outline", color_scheme="green", size="1"),
                    spacing="1",
                ),
            ),
            bg=rx.cond(is_active, "#FFF1F1", "white"),
            _hover={"bg": rx.cond(is_active, "#FFF1F1", "#F8FAFC")},
        ),
        # Inline detail row
        rx.cond(
            is_active,
            rx.table.row(
                rx.table.cell(
                    rx.box(
                        rx.hstack(
                            rx.hstack(
                                rx.text("GL ENTRIES \u2014 ", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                                rx.text(b["sr_number"], font_size="11px", font_weight="700", color="#DC2626", font_family="'JetBrains Mono', monospace"),
                                spacing="1",
                            ),
                            rx.button(rx.icon("x", size=14), on_click=ExpListState.close_view, variant="ghost", size="1"),
                            justify="between", margin_bottom="8px",
                        ),
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("#", width="40px", text_align="center"),
                                rx.table.column_header_cell("GL Account"),
                                rx.table.column_header_cell("Name"),
                                rx.table.column_header_cell("Base Amt", text_align="right"),
                                rx.table.column_header_cell("Basic INR", text_align="right"),
                                rx.table.column_header_cell("CGST", text_align="right"),
                                rx.table.column_header_cell("SGST", text_align="right"),
                                rx.table.column_header_cell("IGST", text_align="right"),
                                rx.table.column_header_cell("Gross", text_align="right"),
                            )),
                            rx.table.body(
                                rx.foreach(ExpListState.view_lines, lambda line, idx: _view_line_row(line, idx)),
                            ),
                            width="100%",
                        ),
                        padding="12px 20px",
                    ),
                    col_span=21, bg="#FFF8F8", border_top="2px solid #DC2626",
                ),
            ),
            rx.fragment(),
        ),
    )


def _filter_modal() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ExpListState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    rx.cond(
                        ExpListState.show_range_inputs,
                        rx.box(
                            rx.text("RANGE", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                            rx.hstack(
                                rx.input(
                                    value=ExpListState.filter_modal_range_from,
                                    on_change=ExpListState.set_filter_modal_range_from,
                                    placeholder=ExpListState.range_label_from,
                                    size="2", flex="1",
                                ),
                                rx.text("to", font_size="12px", color="#94A3B8"),
                                rx.input(
                                    value=ExpListState.filter_modal_range_to,
                                    on_change=ExpListState.set_filter_modal_range_to,
                                    placeholder=ExpListState.range_label_to,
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
                    rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.input(
                        value=ExpListState.filter_modal_search,
                        on_change=ExpListState.set_filter_modal_search,
                        placeholder="Search values...",
                        size="2", margin_bottom="8px", width="100%",
                    ),
                    rx.hstack(
                        rx.button("Select All", on_click=ExpListState.select_all_filter_items, variant="ghost", size="1", color_scheme="blue"),
                        rx.button("Clear", on_click=ExpListState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(ExpListState.filter_modal_count, " selected", font_size="11px", color="#94A3B8"),
                        spacing="2", margin_bottom="4px",
                    ),
                    rx.box(
                        rx.foreach(ExpListState.filter_modal_items, _filter_item_row),
                        max_height="260px",
                        overflow_y="auto",
                        border="1px solid #E9ECF2",
                        border_radius="6px",
                        padding="4px",
                    ),
                ),
            ),
            rx.hstack(
                rx.button("Clear Filter", on_click=ExpListState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=ExpListState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=ExpListState.apply_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=ExpListState.close_filter_modal,
        ),
        open=ExpListState.filter_modal_open,
        on_open_change=lambda v: ExpListState.close_filter_modal(),
    )


def exp_list_page() -> rx.Component:
    return layout(rx.flex(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.box(
                    rx.text("EB", font_weight="700", font_size="11px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg="linear-gradient(135deg, #DC2626, #F76B15)",
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.heading("Expense Bills", size="4"),
                    rx.text(ExpListState.result_count, " bills", font_size="11px", color="#94A3B8"),
                ),
                spacing="3",
            ),
            rx.link(rx.button("+ New Expense Bill", color_scheme="red", size="2"), href="/expense/add"),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E1E5EE",
            flex_shrink="0",
        ),

        # ── Toast ──
        rx.cond(
            ExpListState.has_toast,
            rx.hstack(
                rx.icon("circle-check", size=16, color="#16A34A"),
                rx.text(ExpListState.toast_message, font_size="13px", font_weight="500", color="#166534"),
                rx.spacer(),
                rx.icon_button(rx.icon("x", size=14), on_click=ExpListState.dismiss_toast, variant="ghost", size="1"),
                padding="8px 32px", bg="#ECFDF5", border_bottom="1px solid #A7F3D0",
                align="center",
                flex_shrink="0",
            ),
            rx.fragment(),
        ),

        # ── Search bar ──
        rx.hstack(
            rx.input(
                value=ExpListState.filter_search,
                on_change=ExpListState.set_filter_search,
                placeholder="Search vendor, narration, doc no, entity, period...",
                size="2", width="380px",
            ),
            rx.cond(
                ExpListState.has_active_filters,
                rx.button("Clear All Filters & Sort", on_click=ExpListState.clear_all_filters, variant="outline", color_scheme="red", size="2"),
                rx.fragment(),
            ),
            spacing="3", padding="16px 28px 12px",
            flex_shrink="0",
        ),

        # ── Table ──
        rx.box(
            rx.table.root(
                rx.table.header(rx.table.row(
                    _col_header("Date", 0, "date"),
                    _col_header("Expense #", 1, "sr_number"),
                    _col_header("Entity", 2, "entity_name"),
                    _col_header("Doc No.", 3, "document_number"),
                    _col_header("Name", 4, "vendor_name"),
                    _col_header("Narration", 5, "narration"),
                    _col_header("Period", 6, "period"),
                    _col_header("Other Ded.", 7, "ded", text_align="right"),
                    _col_header("Terms", 8, "terms"),
                    _col_header("Gross", 9, "gross", text_align="right"),
                    _col_header("CGST", 10, "cgst", text_align="right"),
                    _col_header("SGST", 11, "sgst", text_align="right"),
                    _col_header("IGST", 12, "igst", text_align="right"),
                    _col_header("TDS", 13, "tds", text_align="right"),
                    _col_header("Net Amt", 14, "net", text_align="right"),
                    _col_header("Draft?", 15, "is_draft", text_align="center"),
                    _col_header("Void?", 16, "is_void", text_align="center"),
                    _col_header("Void Date", 17, "void_date"),
                    _col_header("Linked", 18, "linked_count", text_align="center"),
                    _col_header("GL", 19, "first_gl_name"),
                    rx.table.column_header_cell("Actions"),
                ), position="sticky", top="0", z_index="10", background="white"),
                rx.table.body(
                    rx.foreach(ExpListState.filtered_list, lambda b, idx: _bill_row(b, idx)),
                ),
                width="100%",
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE",
            box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
            overflow_x="auto", overflow_y="auto",
            flex="1", min_height="0",
            margin="0 28px 16px",
        ),

        # Filter modal
        _filter_modal(),

        direction="column", height="100vh", max_height="100vh", overflow="hidden",
        bg="#F4F6F9", on_mount=ExpListState.load_data,
    ))
