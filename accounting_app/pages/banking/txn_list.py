"""Bank Transaction List — approved transactions, editable GL popup."""
import json
from functools import cmp_to_key
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr
from accounting_app.state.close_utils import get_all_close_settings, is_date_locked


LIST_COL_KEYS = ["sr_number", "bank_txn_ref", "date", "entity_name", "period", "gl_display", "narration", "total_dr", "total_cr"]
LIST_COL_LABELS = {
    "sr_number": "Sr No.", "bank_txn_ref": "Txn Ref", "date": "Date",
    "entity_name": "Entity", "period": "Period", "gl_display": "GL",
    "narration": "Narration", "total_dr": "Total Dr", "total_cr": "Total Cr",
}

def _sort_value_list(d: dict, col: str):
    if col in ("total_dr", "total_cr"): return d.get(col, 0.0)
    if col == "date":
        v = d.get("date", "")
        if "/" in v and len(v) == 10:
            p = v.split("/"); return f"{p[2]}{p[1]}{p[0]}"
        return v
    return str(d.get(col, "")).lower()

def _date_to_sortable_list(d: str) -> str:
    if "/" in d and len(d) == 10:
        p = d.split("/"); return f"{p[2]}{p[1]}{p[0]}"
    return d


class BankTxnListState(rx.State):
    items: list[dict] = []
    gl_accounts: list[dict] = []
    periods_list: list[str] = []
    message: str = ""

    # GL popup
    show_gl: bool = False
    gl_mode: str = "view"  # "view" or "edit"
    gl_sr: str = ""
    gl_lines: list[dict] = []
    edit_date: str = ""
    edit_period: str = ""
    edit_narration: str = ""

    def _fmt_date(self, raw) -> str:
        if not raw: return ""
        s = str(raw)
        if "-" in s and len(s) >= 10: p = s[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return s

    def load_data(self):
        client = get_client()
        if not client: return
        self.gl_accounts = (client.table("gl").select("id, name").order("name").execute()).data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods_list = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        res = client.table("transactions_data").select(
            "sr_number, date, entity_id, period, narration, bank_txn_ref, bank_source, debit, credit, gl_id, name, entity:entity_id(name), gl:gl_id(name)"
        ).eq("bank_status", "Approved").order("sr_number", desc=True).execute()
        rows = res.data or []
        close_settings = get_all_close_settings(client)
        groups: dict = {}
        for r in rows:
            sr = r["sr_number"]
            if sr not in groups:
                ent = r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else ""
                groups[sr] = {"sr_number": sr, "date": self._fmt_date(r.get("date")), "entity_id": r.get("entity_id"), "entity_name": ent, "bank_txn_ref": r.get("bank_txn_ref", "") or "", "bank_source": r.get("bank_source", "") or "", "period": r.get("period", ""), "narration": r.get("narration", "") or "", "total_dr": 0.0, "total_cr": 0.0, "gl_names": [], "selected": "no"}
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            groups[sr]["total_dr"] += float(r.get("debit", 0) or 0)
            groups[sr]["total_cr"] += float(r.get("credit", 0) or 0)
            if gl_name and gl_name not in groups[sr]["gl_names"]: groups[sr]["gl_names"].append(gl_name)
        for g in groups.values():
            g["total_dr_fmt"] = fmt_inr(g["total_dr"]); g["total_cr_fmt"] = fmt_inr(g["total_cr"])
            g["gl_display"] = ", ".join(g["gl_names"][:3]); del g["gl_names"]
            eid = g.get("entity_id")
            cs = close_settings.get(eid, {}) if eid else {}
            g["is_locked"] = "yes" if is_date_locked(g["date"], cs.get("closed_date", "")) else "no"
        self.items = list(groups.values())

    # JE-style filter / sort
    applied_filters: dict = {}
    date_range_from: str = ""
    date_range_to: str = ""
    amount_range_min: str = ""
    amount_range_max: str = ""
    sort_keys: list[dict] = []
    filter_modal_open: bool = False
    filter_modal_col: str = ""
    filter_modal_selected: list[str] = []
    filter_modal_search: str = ""
    filter_modal_range_from: str = ""
    filter_modal_range_to: str = ""

    def open_filter_modal(self, col: str):
        self.filter_modal_col = col
        self.filter_modal_selected = list(self.applied_filters.get(col, []))
        self.filter_modal_search = ""
        if col == "date":
            self.filter_modal_range_from = self.date_range_from
            self.filter_modal_range_to = self.date_range_to
        elif col in ("total_dr", "total_cr"):
            self.filter_modal_range_from = self.amount_range_min
            self.filter_modal_range_to = self.amount_range_max
        else:
            self.filter_modal_range_from = ""; self.filter_modal_range_to = ""
        self.filter_modal_open = True

    def close_filter_modal(self): self.filter_modal_open = False; self.filter_modal_col = ""
    def set_filter_modal_search(self, v: str): self.filter_modal_search = v
    def set_filter_modal_range_from(self, v: str): self.filter_modal_range_from = v
    def set_filter_modal_range_to(self, v: str): self.filter_modal_range_to = v

    def toggle_filter_item(self, val: str):
        if val in self.filter_modal_selected:
            self.filter_modal_selected = [v for v in self.filter_modal_selected if v != val]
        else:
            self.filter_modal_selected = self.filter_modal_selected + [val]

    def select_all_filter_items(self):
        self.filter_modal_selected = [item["value"] for item in self._get_modal_items()]
    def clear_all_filter_items(self): self.filter_modal_selected = []

    def apply_filter(self):
        col = self.filter_modal_col
        if not col: return
        self.applied_filters = {**self.applied_filters, col: list(self.filter_modal_selected)}
        if col == "date":
            self.date_range_from = self.filter_modal_range_from
            self.date_range_to = self.filter_modal_range_to
        elif col in ("total_dr", "total_cr"):
            self.amount_range_min = self.filter_modal_range_from
            self.amount_range_max = self.filter_modal_range_to
        self.filter_modal_open = False; self.filter_modal_col = ""

    def clear_column_filter(self):
        col = self.filter_modal_col
        if not col: return
        new_filters = {**self.applied_filters}; new_filters.pop(col, None)
        self.applied_filters = new_filters
        if col == "date": self.date_range_from = ""; self.date_range_to = ""
        elif col in ("total_dr", "total_cr"): self.amount_range_min = ""; self.amount_range_max = ""
        self.filter_modal_open = False; self.filter_modal_col = ""

    def clear_all_filters(self):
        self.applied_filters = {}; self.date_range_from = ""; self.date_range_to = ""
        self.amount_range_min = ""; self.amount_range_max = ""; self.sort_keys = []

    def _get_modal_items(self) -> list[dict]:
        col = self.filter_modal_col
        if not col: return []
        if col in ("total_dr", "total_cr"):
            vals = sorted(set(d.get(f"{col}_fmt", "") for d in self.items if d.get(f"{col}_fmt", "")))
        else:
            vals = sorted(set(str(d.get(col, "")) for d in self.items if d.get(col, "") != ""))
        search = self.filter_modal_search.lower()
        if search: vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.filter_modal_selected else "no"} for v in vals]

    @rx.var
    def filter_modal_items(self) -> list[dict]: return self._get_modal_items()
    @rx.var
    def filter_modal_title(self) -> str:
        return f"Filter: {LIST_COL_LABELS.get(self.filter_modal_col, self.filter_modal_col)}"
    @rx.var
    def show_range_inputs(self) -> bool: return self.filter_modal_col in ("date", "total_dr", "total_cr")
    @rx.var
    def filter_modal_count(self) -> int: return len(self.filter_modal_selected)

    def toggle_sort(self, col: str):
        existing_idx = None
        for i, sk in enumerate(self.sort_keys):
            if sk["col"] == col: existing_idx = i; break
        if existing_idx is not None:
            if self.sort_keys[existing_idx]["dir"] == "asc":
                self.sort_keys = [{**sk, "dir": "desc"} if i == existing_idx else sk for i, sk in enumerate(self.sort_keys)]
            else:
                self.sort_keys = [sk for i, sk in enumerate(self.sort_keys) if i != existing_idx]
        else:
            self.sort_keys = self.sort_keys + [{"col": col, "dir": "asc"}]

    @rx.var
    def sort_indicators(self) -> list[str]:
        result = []
        for col in LIST_COL_KEYS:
            indicator = ""
            for i, sk in enumerate(self.sort_keys):
                if sk["col"] == col:
                    arrow = "\u2191" if sk["dir"] == "asc" else "\u2193"
                    indicator = f"{arrow}{i+1}" if len(self.sort_keys) > 1 else arrow; break
            result.append(indicator)
        return result

    @rx.var
    def filter_active_flags(self) -> list[str]:
        result = []
        for col in LIST_COL_KEYS:
            has = bool(self.applied_filters.get(col))
            if col == "date": has = has or bool(self.date_range_from) or bool(self.date_range_to)
            elif col in ("total_dr", "total_cr"): has = has or bool(self.amount_range_min) or bool(self.amount_range_max)
            result.append("active" if has else "")
        return result

    def toggle_select(self, sr: str):
        self.items = [{**i, "selected": "yes" if i["selected"] == "no" else "no"} if i["sr_number"] == sr else i for i in self.items]

    def select_all(self, v: bool):
        val = "yes" if v else "no"
        self.items = [{**i, "selected": val} for i in self.items]

    @rx.var
    def all_selected(self) -> bool:
        return len(self.items) > 0 and all(i["selected"] == "yes" for i in self.items)

    @rx.var
    def selected_count(self) -> int:
        return len([i for i in self.items if i["selected"] == "yes"])

    def move_to_excluded(self):
        client = get_client()
        if not client: return
        selected = [i for i in self.items if i["selected"] == "yes"]
        if not selected: return
        for item in selected:
            try:
                client.table("transactions_data").update({"bank_status": "Excluded"}).eq("sr_number", item["sr_number"]).execute()
                if item["bank_source"] == "Statement" and not item["bank_txn_ref"].startswith("MANUAL"):
                    client.table("bank_statement_import").update({"status": "Excluded"}).eq("txn_ref", item["bank_txn_ref"]).execute()
            except Exception as e:
                self.message = f"Error: {str(e)[:80]}"; return
        self.message = f"{len(selected)} moved to Excluded"
        self.load_data()

    def move_to_clear(self):
        client = get_client()
        if not client: return
        selected = [i for i in self.items if i["selected"] == "yes"]
        if not selected: return
        for item in selected:
            try:
                client.table("transactions_data").delete().eq("sr_number", item["sr_number"]).execute()
                if item["bank_source"] == "Statement" and not item["bank_txn_ref"].startswith("MANUAL"):
                    client.table("bank_statement_import").update({"status": "Pending"}).eq("txn_ref", item["bank_txn_ref"]).execute()
            except Exception as e:
                self.message = f"Error: {str(e)[:80]}"; return
        self.message = f"{len(selected)} moved to Clear"
        self.load_data()

    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]

    # ── GL edit popup (same as Approve) ──
    def _load_gl_lines(self, sr: str):
        client = get_client()
        if not client: return
        res = client.table("transactions_data").select("date, period, narration, debit, credit, gl:gl_id(name)").eq("sr_number", sr).execute()
        lines = []
        for r in (res.data or []):
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            dr = float(r.get("debit", 0) or 0); cr = float(r.get("credit", 0) or 0)
            lines.append({"gl_name": gl_name, "debit": str(dr) if dr > 0 else "", "credit": str(cr) if cr > 0 else ""})
        self.gl_sr = sr; self.gl_lines = lines
        first = res.data[0] if res.data else {}
        raw_date = str(first.get("date", "") or "")
        if "-" in raw_date and len(raw_date) >= 10:
            dp = raw_date[:10].split("-"); self.edit_date = f"{dp[2]}/{dp[1]}/{dp[0]}"
        else: self.edit_date = raw_date
        self.edit_period = first.get("period", "") or ""
        self.edit_narration = first.get("narration", "") or ""

    def view_gl(self, sr: str):
        """Read-only GL view."""
        self._load_gl_lines(sr)
        self.gl_mode = "view"; self.show_gl = True

    def edit_gl(self, sr: str):
        """Editable GL popup."""
        self._load_gl_lines(sr)
        self.gl_mode = "edit"; self.show_gl = True

    def close_gl(self): self.show_gl = False
    def set_edit_date(self, v: str): self.edit_date = v
    def set_edit_period(self, v: str): self.edit_period = v
    def set_edit_narration(self, v: str): self.edit_narration = v
    def add_gl_line(self): self.gl_lines = self.gl_lines + [{"gl_name": "", "debit": "", "credit": ""}]
    def remove_gl_line(self, idx: int):
        if len(self.gl_lines) > 1: self.gl_lines = [l for i, l in enumerate(self.gl_lines) if i != idx]
    def update_gl_line_name(self, idx: int, v: str): self.gl_lines = [{**l, "gl_name": v} if i == idx else l for i, l in enumerate(self.gl_lines)]
    def update_gl_line_dr(self, idx: int, v: str): self.gl_lines = [{**l, "debit": v, "credit": ""} if i == idx else l for i, l in enumerate(self.gl_lines)]
    def update_gl_line_cr(self, idx: int, v: str): self.gl_lines = [{**l, "credit": v, "debit": ""} if i == idx else l for i, l in enumerate(self.gl_lines)]

    @rx.var
    def gl_total_dr(self) -> float:
        t = 0.0
        for l in self.gl_lines:
            try: t += float(l["debit"]) if l["debit"] else 0
            except: pass
        return t
    @rx.var
    def gl_total_cr(self) -> float:
        t = 0.0
        for l in self.gl_lines:
            try: t += float(l["credit"]) if l["credit"] else 0
            except: pass
        return t
    @rx.var
    def gl_total_dr_fmt(self) -> str: return fmt_inr(self.gl_total_dr)
    @rx.var
    def gl_total_cr_fmt(self) -> str: return fmt_inr(self.gl_total_cr)
    @rx.var
    def gl_modal_is_balanced(self) -> bool: return abs(self.gl_total_dr - self.gl_total_cr) < 0.01
    @rx.var
    def is_edit_mode(self) -> bool: return self.gl_mode == "edit"

    def save_gl(self):
        if not self.gl_sr: return
        clean = [l for l in self.gl_lines if l.get("gl_name") and (l.get("debit") or l.get("credit"))]
        total_dr = sum(float(l["debit"]) for l in clean if l.get("debit"))
        total_cr = sum(float(l["credit"]) for l in clean if l.get("credit"))
        if abs(total_dr - total_cr) > 0.01: self.message = "Debits don't equal Credits"; return

        client = get_client()
        if not client: return
        existing = client.table("transactions_data").select("*").eq("sr_number", self.gl_sr).limit(1).execute()
        if not existing.data: self.message = "Error: not found"; return
        first = existing.data[0]

        shared = {k: first[k] for k in ["sr_number", "transaction_type", "entity_id", "document_link", "bank_txn_ref", "bank_source", "bank_status", "cost_center_allocation"] if k in first}
        try:
            dp = self.edit_date.split("/")
            shared["date"] = f"{dp[2]}-{dp[1]}-{dp[0]}"
        except: shared["date"] = first.get("date")
        shared["period"] = self.edit_period or first.get("period")
        shared["narration"] = self.edit_narration or first.get("narration")
        for k in first:
            if k.startswith("cs_") and k.endswith("_pct"): shared[k] = first[k]

        try: client.table("transactions_data").delete().eq("sr_number", self.gl_sr).execute()
        except Exception as e: self.message = f"Error: {str(e)[:80]}"; return

        rows = []
        for gl_line in clean:
            gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == gl_line["gl_name"]), None)
            if not gl_id: self.message = f"GL '{gl_line['gl_name']}' not found"; return
            dr = float(gl_line["debit"]) if gl_line.get("debit") else 0
            cr = float(gl_line["credit"]) if gl_line.get("credit") else 0
            rows.append({**shared, "gl_id": gl_id, "name": gl_line["gl_name"], "debit": round(dr, 2), "credit": round(cr, 2)})

        try:
            client.table("transactions_data").insert(rows).execute()
            self.message = f"{self.gl_sr} updated"; self.show_gl = False; self.load_data()
        except Exception as e: self.message = f"Error: {str(e)[:100]}"

    @rx.var
    def filtered_sorted_items(self) -> list[dict]:
        data = self.items
        for col, selected in self.applied_filters.items():
            if not selected: continue
            if col in ("total_dr", "total_cr"):
                data = [d for d in data if d.get(f"{col}_fmt", "") in selected]
            else:
                data = [d for d in data if str(d.get(col, "")) in selected]
        if self.date_range_from:
            from_s = _date_to_sortable_list(self.date_range_from)
            data = [d for d in data if _date_to_sortable_list(d.get("date", "")) >= from_s]
        if self.date_range_to:
            to_s = _date_to_sortable_list(self.date_range_to)
            data = [d for d in data if _date_to_sortable_list(d.get("date", "")) <= to_s]
        if self.amount_range_min:
            try: mn = float(self.amount_range_min); data = [d for d in data if d.get("total_dr", 0) >= mn or d.get("total_cr", 0) >= mn]
            except: pass
        if self.amount_range_max:
            try: mx = float(self.amount_range_max); data = [d for d in data if d.get("total_dr", 0) <= mx or d.get("total_cr", 0) <= mx]
            except: pass
        if self.sort_keys:
            def compare(a, b):
                for sk in self.sort_keys:
                    ka = _sort_value_list(a, sk["col"]); kb = _sort_value_list(b, sk["col"])
                    if ka < kb: return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb: return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare))
        return data
    @rx.var
    def result_count(self) -> int: return len(self.filtered_sorted_items)


def _gl_line_row(l: dict, index: int) -> rx.Component:
    has_dr = l["debit"] != ""
    has_cr = l["credit"] != ""
    return rx.table.row(
        rx.table.cell(rx.cond(BankTxnListState.is_edit_mode, rx.select(BankTxnListState.gl_name_list, value=l["gl_name"], placeholder="Select GL...", on_change=lambda v: BankTxnListState.update_gl_line_name(index, v), size="2", width="100%"), rx.text(l["gl_name"], font_size="12px", font_weight="500"))),
        rx.table.cell(rx.cond(BankTxnListState.is_edit_mode, rx.input(value=l["debit"], placeholder="0.00", on_change=lambda v: BankTxnListState.update_gl_line_dr(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), rx.cond(has_dr, rx.text("₹ ", l["debit"], font_size="12px", font_family="'JetBrains Mono', monospace", color="#059669"), rx.text("—", color="#CBD5E1"))), width="120px", text_align="right"),
        rx.table.cell(rx.cond(BankTxnListState.is_edit_mode, rx.input(value=l["credit"], placeholder="0.00", on_change=lambda v: BankTxnListState.update_gl_line_cr(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), rx.cond(has_cr, rx.text("₹ ", l["credit"], font_size="12px", font_family="'JetBrains Mono', monospace", color="#DC2626"), rx.text("—", color="#CBD5E1"))), width="120px", text_align="right"),
        rx.table.cell(rx.cond(BankTxnListState.is_edit_mode, rx.icon_button(rx.icon("x", size=14), on_click=BankTxnListState.remove_gl_line(index), variant="ghost", color_scheme="red", size="1"), rx.fragment()), width="40px"),
    )

def _filter_item_row_list(item: dict) -> rx.Component:
    return rx.hstack(
        rx.cond(item["selected"] == "yes", rx.icon("square-check", size=14, color="#4361EE"), rx.icon("square", size=14, color="#CBD5E1")),
        rx.text(item["value"], font_size="13px"),
        on_click=BankTxnListState.toggle_filter_item(item["value"]),
        cursor="pointer", spacing="2", padding="4px 8px",
        _hover={"bg": "#F3F4F6"}, border_radius="4px", width="100%",
    )


def _col_header_list(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    is_filtered = BankTxnListState.filter_active_flags[col_index] == "active"
    has_sort = BankTxnListState.sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(label, font_size="11px", font_weight="600", color=rx.cond(is_active, "#4361EE", "inherit")),
                rx.text(BankTxnListState.sort_indicators[col_index], font_size="10px", color="#4361EE", font_weight="700"),
                spacing="1", on_click=BankTxnListState.toggle_sort(col_key), cursor="pointer", _hover={"color": "#4361EE"},
            ),
            rx.icon_button(
                rx.icon("list-filter", size=10),
                on_click=BankTxnListState.open_filter_modal(col_key),
                variant="ghost", size="1",
                color=rx.cond(is_filtered, "white", "#C4C9D4"),
                bg=rx.cond(is_filtered, "#4361EE", "transparent"),
                border_radius="4px", padding="0", min_width="20px", height="20px",
                _hover={"bg": rx.cond(is_filtered, "#2D50D6", "#F3F4F6")},
            ),
            spacing="1", align="center",
        ),
        bg=rx.cond(is_active, "#EEF2FF", "transparent"),
        border_bottom=rx.cond(is_active, "2px solid #4361EE", "none"),
        **kwargs,
    )


def _filter_modal_list() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(BankTxnListState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    rx.cond(
                        BankTxnListState.show_range_inputs,
                        rx.box(
                            rx.text("RANGE", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                            rx.hstack(
                                rx.input(value=BankTxnListState.filter_modal_range_from, on_change=BankTxnListState.set_filter_modal_range_from, placeholder="From", size="2", flex="1"),
                                rx.text("to", font_size="12px", color="#94A3B8"),
                                rx.input(value=BankTxnListState.filter_modal_range_to, on_change=BankTxnListState.set_filter_modal_range_to, placeholder="To", size="2", flex="1"),
                                spacing="2",
                            ),
                            margin_bottom="12px",
                        ),
                        rx.fragment(),
                    ),
                    rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.input(value=BankTxnListState.filter_modal_search, on_change=BankTxnListState.set_filter_modal_search, placeholder="Search values...", size="2", margin_bottom="8px", width="100%"),
                    rx.hstack(
                        rx.button("All", on_click=BankTxnListState.select_all_filter_items, variant="ghost", size="1"),
                        rx.button("Clear", on_click=BankTxnListState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(BankTxnListState.filter_modal_count, " selected", font_size="11px", color="#94A3B8"),
                        spacing="2", margin_bottom="4px",
                    ),
                    rx.box(
                        rx.foreach(BankTxnListState.filter_modal_items, _filter_item_row_list),
                        max_height="260px", overflow_y="auto", border="1px solid #E9ECF2", border_radius="6px", padding="4px",
                    ),
                ),
            ),
            rx.hstack(
                rx.button("Clear Filter", on_click=BankTxnListState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=BankTxnListState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=BankTxnListState.apply_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=BankTxnListState.close_filter_modal,
        ),
        open=BankTxnListState.filter_modal_open,
        on_open_change=lambda v: BankTxnListState.close_filter_modal(),
    )


def _txn_row(item: dict, index: int) -> rx.Component:
    is_stmt = item["bank_source"] == "Statement"
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=item["selected"] == "yes", on_change=lambda v: BankTxnListState.toggle_select(item["sr_number"])), text_align="center", width="35px"),
        rx.table.cell(rx.cond(is_stmt, rx.badge("Stmt", color_scheme="blue", size="1"), rx.badge("Manual", color_scheme="violet", size="1"))),
        rx.table.cell(rx.text(item["sr_number"], font_size="10px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#4361EE")),
        rx.table.cell(rx.text(item["bank_txn_ref"], font_size="10px", font_family="'JetBrains Mono', monospace")),
        rx.table.cell(rx.text(item["date"], font_size="10px")),
        rx.table.cell(rx.text(item["entity_name"], font_size="10px", font_weight="500")),
        rx.table.cell(rx.text(item["period"], font_size="10px")),
        rx.table.cell(rx.text(item["gl_display"], font_size="10px", color="#5C6475")),
        rx.table.cell(rx.text(item["narration"], font_size="10px", color="#5C6475", max_width="160px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.text("₹ ", item["total_dr_fmt"], font_size="10px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", item["total_cr_fmt"], font_size="10px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.hstack(
            rx.button("View", on_click=BankTxnListState.view_gl(item["sr_number"]), size="1", variant="outline", color_scheme="blue"),
            rx.cond(
                item["is_locked"] == "yes",
                rx.button("Edit", size="1", variant="outline", color_scheme="violet", disabled=True, color="#94A3B8", cursor="not-allowed"),
                rx.button("Edit", on_click=BankTxnListState.edit_gl(item["sr_number"]), size="1", variant="outline", color_scheme="violet"),
            ),
            spacing="1",
        )),
    )


def bank_txn_list_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(rx.box(rx.text("BT", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4361EE, #059669)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Bank Transaction List", size="4"), rx.text(BankTxnListState.result_count, " approved transactions", font_size="11px", color="#94A3B8")), spacing="3"),
            rx.hstack(
                rx.cond(BankTxnListState.selected_count > 0, rx.hstack(
                    rx.text(BankTxnListState.selected_count, " selected", font_size="12px", color="#5C6475"),
                    rx.button("Move to Excluded", on_click=BankTxnListState.move_to_excluded, size="2", color_scheme="red", variant="outline"),
                    rx.button("Move to Clear", on_click=BankTxnListState.move_to_clear, size="2", color_scheme="orange", variant="outline"),
                    spacing="2",
                ), rx.fragment()),
                rx.cond(BankTxnListState.message != "", rx.badge(BankTxnListState.message, color_scheme="green", size="2"), rx.fragment()),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(rx.table.root(rx.table.header(rx.table.row(
                rx.table.column_header_cell(rx.checkbox(checked=BankTxnListState.all_selected, on_change=BankTxnListState.select_all), width="35px"),
                rx.table.column_header_cell(rx.text("Source", font_size="11px", font_weight="600")),
                _col_header_list("Sr No.", 0, "sr_number"),
                _col_header_list("Txn Ref", 1, "bank_txn_ref"),
                _col_header_list("Date", 2, "date"),
                _col_header_list("Entity", 3, "entity_name"),
                _col_header_list("Period", 4, "period"),
                _col_header_list("GL", 5, "gl_display"),
                _col_header_list("Narration", 6, "narration"),
                _col_header_list("Total Dr", 7, "total_dr", text_align="right"),
                _col_header_list("Total Cr", 8, "total_cr", text_align="right"),
                rx.table.column_header_cell(rx.text("Actions", font_size="11px", font_weight="600")),
            )), rx.table.body(rx.foreach(BankTxnListState.filtered_sorted_items, lambda item, idx: _txn_row(item, idx))), width="100%"), bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow_x="auto"),
            padding="24px 28px 60px",
        ),
        # GL Modal (View or Edit based on gl_mode)
        rx.alert_dialog.root(rx.alert_dialog.content(
            rx.alert_dialog.title(rx.cond(BankTxnListState.is_edit_mode, "Edit Transaction — ", "GL Impact — "), BankTxnListState.gl_sr),
            rx.alert_dialog.description(rx.box(
                # Header fields — editable in edit mode, read-only in view mode
                rx.cond(BankTxnListState.is_edit_mode,
                    rx.hstack(
                        rx.box(rx.text("Date", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=BankTxnListState.edit_date, on_change=BankTxnListState.set_edit_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                        rx.box(rx.text("Period", font_size="11px", font_weight="600", color="#5C6475"), rx.select(BankTxnListState.periods_list, value=BankTxnListState.edit_period, on_change=BankTxnListState.set_edit_period, size="2", margin_top="4px", width="100%"), flex="1"),
                        rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=BankTxnListState.edit_narration, on_change=BankTxnListState.set_edit_narration, size="2", margin_top="4px"), flex="2"),
                        spacing="3", margin_bottom="16px",
                    ),
                    rx.hstack(
                        rx.text("Date: ", BankTxnListState.edit_date, font_size="12px", font_family="'JetBrains Mono', monospace"),
                        rx.text("Period: ", BankTxnListState.edit_period, font_size="12px"),
                        rx.text("Narration: ", BankTxnListState.edit_narration, font_size="12px", color="#5C6475"),
                        spacing="4", margin_bottom="12px",
                    ),
                ),
                rx.cond(BankTxnListState.is_edit_mode, rx.text("Positive = Debit, Negative = Credit. Must net to zero.", font_size="11px", color="#94A3B8", margin_bottom="12px"), rx.fragment()),
                rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Debit (₹)", width="120px", text_align="right"), rx.table.column_header_cell("Credit (₹)", width="120px", text_align="right"), rx.cond(BankTxnListState.is_edit_mode, rx.table.column_header_cell("", width="40px"), rx.fragment()))), rx.table.body(rx.foreach(BankTxnListState.gl_lines, lambda l, idx: _gl_line_row(l, idx))), width="100%"),
                rx.hstack(
                    rx.cond(BankTxnListState.is_edit_mode, rx.button("+ Add Line", on_click=BankTxnListState.add_gl_line, variant="ghost", size="1", color_scheme="blue"), rx.fragment()),
                    rx.spacer(),
                    rx.text("Dr: ₹ ", BankTxnListState.gl_total_dr_fmt, font_weight="700", font_family="'JetBrains Mono', monospace", color="#059669"), rx.text("Cr: ₹ ", BankTxnListState.gl_total_cr_fmt, font_weight="700", font_family="'JetBrains Mono', monospace", color="#DC2626"),
                    rx.cond(BankTxnListState.gl_modal_is_balanced, rx.badge("✓ Balanced", color_scheme="green", size="1"), rx.badge("✗ Unbalanced", color_scheme="red", size="1")),
                    margin_top="12px",
                ),
            )),
            rx.hstack(
                rx.button("Close", on_click=BankTxnListState.close_gl, variant="outline", size="2"),
                rx.cond(BankTxnListState.is_edit_mode, rx.button("Save Changes", on_click=BankTxnListState.save_gl, size="2", color_scheme="blue", disabled=rx.cond(BankTxnListState.gl_modal_is_balanced, False, True)), rx.fragment()),
                spacing="3", justify="end", margin_top="16px",
            ),
            max_width="650px",
        ), open=BankTxnListState.show_gl, on_open_change=lambda v: BankTxnListState.close_gl()),
        # Filter Modal
        _filter_modal_list(),
        min_height="100vh", bg="#F4F6F9", on_mount=BankTxnListState.load_data,
    ))
