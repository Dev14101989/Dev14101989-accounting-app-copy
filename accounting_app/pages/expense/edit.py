"""Expense Bill Edit — pre-populated, void, GL Impact, TCS, deductions w/ GL."""
import json
from functools import cmp_to_key
import reflex as rx
from datetime import date as date_type
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words
from accounting_app.state.close_utils import get_close_settings, is_date_locked, is_period_locked

# Linkable transaction types for Expense Bills
EXP_LINKABLE_DB = {
    "Invoice": "Invoice", "Bill": "Expense Bill", "JE": "Journal Entry",
    "ICJE": "Inter-Company JE", "Bank Payment": "Bank Payment", "Bank Receipt": "Bank Receipt",
}
EXP_LINKABLE = list(EXP_LINKABLE_DB.keys())

LINKED_COL_KEYS = ["sr_number", "txn_type", "date", "amount", "name"]
LINKED_COL_LABELS = {"sr_number": "Sr No.", "txn_type": "Type", "date": "Date", "amount": "Amount", "name": "Name"}

def _sort_value_linked(d: dict, col: str):
    if col == "amount": return d.get("amount", 0.0)
    if col == "date":
        v = d.get("date", "")
        if "/" in v and len(v) == 10:
            p = v.split("/"); return f"{p[2]}{p[1]}{p[0]}"
        return v
    return str(d.get(col, "")).lower()


class ExpEditState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    cost_centers: list[dict] = []
    tds_sections: list[dict] = []
    periods: list[str] = []

    sr_number: str = ""
    exp_date: str = ""
    entity_name: str = ""
    period: str = ""
    narration: str = ""
    document_number: str = ""
    document_link: str = ""
    vendor_name: str = ""
    currency: str = "INR"
    exchange_rate: str = "1"
    cgst_rate: str = ""
    sgst_rate: str = ""
    igst_rate: str = ""
    tds_section: str = ""
    is_void: str = "No"
    void_comment: str = ""
    void_date: str = ""

    edit_date_locked: bool = False
    edit_period_locked: bool = False

    lines: list[dict] = []
    next_line_id: int = 100
    tds_amount: str = ""
    show_ded_modal: bool = False
    ded_items: list[dict] = []
    show_gl_impact: bool = False
    cc_allocs: list[dict] = []
    show_cc_modal: bool = False
    save_message: str = ""
    is_saving: bool = False

    # Linked transactions popup
    linked_txn_srs: list[str] = []
    show_linked_modal: bool = False
    linkable_txns: list[dict] = []
    linked_applied_filters: dict = {}
    linked_sort_keys: list[dict] = []
    linked_lm_open: bool = False
    linked_lm_col: str = ""
    linked_lm_selected: list[str] = []
    linked_lm_search: str = ""

    def _new_line(self, lid: int) -> dict:
        return {"id": lid, "gl_name": "", "base_amt": ""}

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name, gl_type_2, gl_subtype_1, terms, gst_number").order("name").execute()).data or []
        self.cost_centers = (client.table("cost_center").select("id, name").order("name").execute()).data or []
        self.tds_sections = (client.table("tds_section").select("id, name").order("name").execute()).data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        sr = self.router.page.params.get("sr", "")
        if not sr: self.save_message = "Error: No sr_number"; return
        self.sr_number = sr; self._load_bill(client, sr)

    def _load_bill(self, client, sr: str):
        gl_skip = {"GST Input CGST","GST Input SGST","GST Input IGST","TDS Payable","TCS Payable","Other Deductions","Discount Received"}
        res = client.table("transactions_data").select("*, entity:entity_id(name), gl:gl_id(name)").eq("sr_number", sr).eq("transaction_type", "Expense Bill").execute()
        rows = res.data or []
        if not rows: self.save_message = f"Error: {sr} not found"; return
        first = rows[0]
        self.entity_name = first["entity"]["name"] if first.get("entity") and isinstance(first["entity"], dict) else ""
        dt = str(first.get("date", ""))
        if "-" in dt: p = dt.split("-"); self.exp_date = f"{p[2]}/{p[1]}/{p[0]}"
        else: self.exp_date = dt
        self.period = first.get("period", ""); self.narration = first.get("narration", "") or ""
        self.document_number = first.get("document_number", "") or ""; self.document_link = first.get("document_link", "") or ""
        self.vendor_name = first.get("name", "") or ""; self.currency = first.get("currency", "INR") or "INR"
        self.exchange_rate = str(first.get("exchange_rate", 1) or "1")
        self.cgst_rate = str(first.get("cgst_rate", 0) or ""); self.sgst_rate = str(first.get("sgst_rate", 0) or ""); self.igst_rate = str(first.get("igst_rate", 0) or "")
        self.tds_section = first.get("tds_section", "") or ""
        # Populate linked transactions
        linked = first.get("linked_transaction_number") or []
        if isinstance(linked, str):
            try: linked = json.loads(linked)
            except: linked = []
        self.linked_txn_srs = list(linked) if linked else []
        self.is_void = "Yes" if first.get("is_void") else "No"; self.void_comment = first.get("void_comment", "") or ""
        vd = first.get("void_date")
        if vd:
            vd_s = str(vd)
            if "-" in vd_s: vp = vd_s.split("-"); self.void_date = f"{vp[2]}/{vp[1]}/{vp[0]}"
            else: self.void_date = vd_s
        else: self.void_date = ""
        cc = first.get("cost_center_allocation")
        self.cc_allocs = [{"name": a.get("name",""), "pct": str(a.get("pct",""))} for a in cc] if cc and isinstance(cc, list) else [{"name": "", "pct": ""}]
        # Build line items: debit > 0 AND basic_amount_inr > 0
        lid = 1; lines = []; line_gls = set()
        for r in rows:
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            if gl_name in gl_skip or gl_name == self.vendor_name: continue
            debit_val = float(r.get("debit", 0) or 0)
            basic_inr_check = float(r.get("basic_amount_inr", 0) or 0)
            if debit_val <= 0 or basic_inr_check <= 0: continue
            lines.append({"id": lid, "gl_name": gl_name, "base_amt": str(r.get("amount_base_currency", "") or "")})
            line_gls.add(gl_name)
            lid += 1
        if not lines: lines = [self._new_line(1)]; lid = 2
        self.lines = lines; self.next_line_id = lid; self.save_message = ""
        # Extract TDS from TDS Payable GL row (credit amount)
        self.tds_amount = ""
        for r in rows:
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            if gl_name == "TDS Payable":
                credit_amt = float(r.get("credit", 0) or 0)
                self.tds_amount = str(credit_amt) if credit_amt else ""
                break
        # Extract deductions: rows not in gl_skip, not vendor, not line GLs
        ded_items = []
        for r in rows:
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            if gl_name in gl_skip: continue
            if gl_name == self.vendor_name: continue
            if gl_name in line_gls: continue
            debit_amt = float(r.get("debit", 0) or 0)
            credit_amt = float(r.get("credit", 0) or 0)
            basic_inr_check = float(r.get("basic_amount_inr", 0) or 0)
            if credit_amt > 0:
                ded_items.append({"gl_name": gl_name, "name": gl_name, "amount": str(credit_amt)})
            elif debit_amt > 0 and basic_inr_check <= 0:
                ded_items.append({"gl_name": gl_name, "name": gl_name, "amount": str(-debit_amt)})
        self.ded_items = ded_items
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if entity_id:
            cs = get_close_settings(client, entity_id)
            self.edit_date_locked = is_date_locked(self.exp_date, cs["closed_date"]) if cs["closed_date"] else False
            self.edit_period_locked = is_period_locked(self.period, cs["closed_period"]) if cs["closed_period"] else False
        else:
            self.edit_date_locked = False
            self.edit_period_locked = False

    # Setters
    def set_exp_date(self, v: str): self.exp_date = v
    def set_entity_name(self, v: str): self.entity_name = v
    def set_period(self, v: str): self.period = v
    def set_narration(self, v: str): self.narration = v
    def set_document_number(self, v: str): self.document_number = v
    def set_document_link(self, v: str): self.document_link = v
    def set_vendor_name(self, v: str): self.vendor_name = v
    def set_currency(self, v: str):
        self.currency = v
        if v.upper() == "INR": self.exchange_rate = "1"
    def set_exchange_rate(self, v: str): self.exchange_rate = v
    def set_cgst_rate(self, v: str): self.cgst_rate = v
    def set_sgst_rate(self, v: str): self.sgst_rate = v
    def set_igst_rate(self, v: str): self.igst_rate = v
    def set_tds_section(self, v: str): self.tds_section = v
    def set_is_void(self, v: str):
        self.is_void = v
        if v == "Yes": self.void_date = date_type.today().strftime("%d/%m/%Y")
        else: self.void_date = ""; self.void_comment = ""
    def set_void_comment(self, v: str): self.void_comment = v

    # Lines
    def add_line(self): self.lines = self.lines + [self._new_line(self.next_line_id)]; self.next_line_id += 1
    def remove_line(self, lid: int):
        if len(self.lines) > 1: self.lines = [l for l in self.lines if l["id"] != lid]
    def update_line_gl(self, lid: int, v: str): self.lines = [{**l, "gl_name": v} if l["id"] == lid else l for l in self.lines]
    def update_line_base(self, lid: int, v: str): self.lines = [{**l, "base_amt": v} if l["id"] == lid else l for l in self.lines]
    def set_tds_amount(self, v: str): self.tds_amount = v

    # Deduction modal
    def open_ded_modal(self):
        if not self.ded_items:
            self.ded_items = [{"gl_name": "", "name": "", "amount": ""}]
        self.show_ded_modal = True
    def close_ded_modal(self): self.show_ded_modal = False
    def save_ded_modal(self):
        clean = []
        for d in self.ded_items:
            if d.get("name") or d.get("amount") or d.get("gl_name"):
                clean.append(d)
        self.ded_items = clean if clean else []
        self.show_ded_modal = False
    def add_ded_row(self): self.ded_items = self.ded_items + [{"gl_name": "", "name": "", "amount": ""}]
    def remove_ded_row(self, idx: int): self.ded_items = [d for i, d in enumerate(self.ded_items) if i != idx]
    def update_ded_gl(self, idx: int, v: str): self.ded_items = [{**d, "gl_name": v} if i == idx else d for i, d in enumerate(self.ded_items)]
    def update_ded_name(self, idx: int, v: str): self.ded_items = [{**d, "name": v} if i == idx else d for i, d in enumerate(self.ded_items)]
    def update_ded_amount(self, idx: int, v: str): self.ded_items = [{**d, "amount": v} if i == idx else d for i, d in enumerate(self.ded_items)]
    @rx.var
    def ded_modal_total(self) -> float:
        t = 0.0
        for d in self.ded_items:
            try: t += float(d["amount"]) if d["amount"] else 0
            except: pass
        return t
    @rx.var
    def ded_modal_total_fmt(self) -> str: return fmt_inr(self.ded_modal_total)

    def open_gl_impact(self): self.show_gl_impact = True
    def close_gl_impact(self): self.show_gl_impact = False
    def open_cc_modal(self): self.show_cc_modal = True
    def close_cc_modal(self): self.show_cc_modal = False
    def add_cc_row(self): self.cc_allocs = self.cc_allocs + [{"name": "", "pct": ""}]
    def remove_cc_row(self, idx: int): self.cc_allocs = [a for i, a in enumerate(self.cc_allocs) if i != idx]
    def update_cc_name(self, idx: int, v: str): self.cc_allocs = [{**a, "name": v} if i == idx else a for i, a in enumerate(self.cc_allocs)]
    def update_cc_pct(self, idx: int, v: str): self.cc_allocs = [{**a, "pct": v} if i == idx else a for i, a in enumerate(self.cc_allocs)]

    # ── Linked transaction methods ──
    def open_linked_modal(self):
        if not self.entity_name:
            self.save_message = "Please select an entity first"
            return
        self._load_linkable_txns()
        self.linked_applied_filters = {}
        self.linked_sort_keys = []
        self.show_linked_modal = True

    def close_linked_modal(self): self.show_linked_modal = False

    def _load_linkable_txns(self):
        client = get_client()
        if not client: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if not entity_id: return
        all_txns = []
        for label, db_type in EXP_LINKABLE_DB.items():
            res = client.table("transactions_data").select(
                "sr_number, date, name, narration, debit, credit"
            ).eq("transaction_type", db_type).eq("entity_id", entity_id).order("sr_number", desc=True).execute()
            groups: dict = {}
            for r in (res.data or []):
                sr = r["sr_number"]
                if sr not in groups:
                    raw_date = str(r.get("date", ""))
                    if "-" in raw_date and len(raw_date) == 10:
                        dp = raw_date.split("-")
                        display_date = f"{dp[2]}/{dp[1]}/{dp[0]}"
                    else:
                        display_date = raw_date
                    groups[sr] = {
                        "sr_number": sr, "date": display_date,
                        "name": r.get("name", "") or "", "narration": r.get("narration", "") or "",
                        "amount": 0.0, "txn_type": label,
                        "selected": "yes" if sr in self.linked_txn_srs else "no",
                    }
                groups[sr]["amount"] += float(r.get("debit", 0) or 0)
            for g in groups.values():
                g["amount_fmt"] = fmt_inr(g["amount"])
            all_txns.extend(groups.values())
        self.linkable_txns = all_txns

    def toggle_linked_txn(self, sr: str):
        if sr in self.linked_txn_srs:
            self.linked_txn_srs = [s for s in self.linked_txn_srs if s != sr]
        else:
            self.linked_txn_srs = self.linked_txn_srs + [sr]
        self.linkable_txns = [
            {**t, "selected": "yes" if t["sr_number"] in self.linked_txn_srs else "no"}
            for t in self.linkable_txns
        ]

    def open_linked_filter_modal(self, col: str):
        self.linked_lm_col = col
        self.linked_lm_selected = list(self.linked_applied_filters.get(col, []))
        self.linked_lm_search = ""
        self.linked_lm_open = True

    def close_linked_filter_modal(self):
        self.linked_lm_open = False
        self.linked_lm_col = ""

    def set_linked_lm_search(self, v: str):
        self.linked_lm_search = v

    def toggle_linked_filter_item(self, val: str):
        if val in self.linked_lm_selected:
            self.linked_lm_selected = [v for v in self.linked_lm_selected if v != val]
        else:
            self.linked_lm_selected = self.linked_lm_selected + [val]

    def select_all_linked_filter(self):
        items = self._get_linked_modal_items()
        self.linked_lm_selected = [item["value"] for item in items]

    def clear_all_linked_filter(self):
        self.linked_lm_selected = []

    def apply_linked_filter(self):
        col = self.linked_lm_col
        if not col: return
        self.linked_applied_filters = {**self.linked_applied_filters, col: list(self.linked_lm_selected)}
        self.linked_lm_open = False
        self.linked_lm_col = ""

    def clear_linked_column_filter(self):
        col = self.linked_lm_col
        if not col: return
        new_f = {**self.linked_applied_filters}
        new_f.pop(col, None)
        self.linked_applied_filters = new_f
        self.linked_lm_open = False
        self.linked_lm_col = ""

    def toggle_linked_sort(self, col: str):
        sort_keys = self.linked_sort_keys
        existing_idx = None
        for i, sk in enumerate(sort_keys):
            if sk["col"] == col:
                existing_idx = i; break
        if existing_idx is not None:
            if sort_keys[existing_idx]["dir"] == "asc":
                self.linked_sort_keys = [{**sk, "dir": "desc"} if i == existing_idx else sk for i, sk in enumerate(sort_keys)]
            else:
                self.linked_sort_keys = [sk for i, sk in enumerate(sort_keys) if i != existing_idx]
        else:
            self.linked_sort_keys = sort_keys + [{"col": col, "dir": "asc"}]

    def _get_linked_modal_items(self) -> list[dict]:
        col = self.linked_lm_col
        if not col: return []
        if col == "amount":
            pairs = sorted(set((d.get("amount", 0), d.get("amount_fmt", "")) for d in self.linkable_txns))
            vals = [fmt for _, fmt in pairs if fmt]
        else:
            vals = sorted(set(str(d.get(col, "")) for d in self.linkable_txns if d.get(col, "") != ""))
        search = self.linked_lm_search.lower()
        if search:
            vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.linked_lm_selected else "no"} for v in vals]

    # Computed (same formulas as Add)
    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]
    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def vendor_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts if g.get("gl_type_2") == "Sundry Creditors"]
    @rx.var
    def tds_section_list(self) -> list[str]: return [t["name"] for t in self.tds_sections]
    @rx.var
    def cc_name_list(self) -> list[str]: return [c["name"] for c in self.cost_centers]
    @rx.var
    def vendor_terms(self) -> str:
        for g in self.gl_accounts:
            if g["name"] == self.vendor_name: return g.get("terms", "") or ""
        return ""
    @rx.var
    def vendor_gst(self) -> str:
        for g in self.gl_accounts:
            if g["name"] == self.vendor_name: return g.get("gst_number", "") or ""
        return ""
    @rx.var
    def rate(self) -> float:
        if self.currency.upper() == "INR": return 1.0
        try: return float(self.exchange_rate) if self.exchange_rate else 1.0
        except: return 1.0
    @rx.var
    def gst_pct(self) -> float:
        t = 0.0
        for v in [self.cgst_rate, self.sgst_rate, self.igst_rate]:
            try: t += float(v) if v else 0
            except: pass
        return t

    @rx.var
    def linked_count(self) -> int: return len(self.linked_txn_srs)
    @rx.var
    def linked_summary(self) -> str:
        n = len(self.linked_txn_srs)
        return f"{n} linked" if n > 0 else "Link transactions..."
    @rx.var
    def has_linked(self) -> bool: return len(self.linked_txn_srs) > 0
    @rx.var
    def linked_lm_title(self) -> str:
        return f"Filter: {LINKED_COL_LABELS.get(self.linked_lm_col, self.linked_lm_col)}"

    @rx.var
    def linked_filter_modal_items(self) -> list[dict]:
        return self._get_linked_modal_items()

    @rx.var
    def linked_lm_count(self) -> int:
        return len(self.linked_lm_selected)

    @rx.var
    def linked_filter_active_flags(self) -> list[str]:
        result = []
        for col in LINKED_COL_KEYS:
            result.append("active" if bool(self.linked_applied_filters.get(col)) else "")
        return result

    @rx.var
    def linked_sort_indicators(self) -> list[str]:
        result = []
        for col in LINKED_COL_KEYS:
            indicator = ""
            for i, sk in enumerate(self.linked_sort_keys):
                if sk["col"] == col:
                    arrow = "\u2191" if sk["dir"] == "asc" else "\u2193"
                    indicator = f"{arrow}{i+1}" if len(self.linked_sort_keys) > 1 else arrow
                    break
            result.append(indicator)
        return result

    @rx.var
    def filtered_linkable_txns(self) -> list[dict]:
        data = self.linkable_txns
        for col, selected in self.linked_applied_filters.items():
            if not selected: continue
            if col == "amount":
                data = [d for d in data if d.get("amount_fmt", "") in selected]
            else:
                data = [d for d in data if str(d.get(col, "")) in selected]
        if self.linked_sort_keys:
            sort_keys = self.linked_sort_keys
            def _cmp(a, b):
                for sk in sort_keys:
                    ka = _sort_value_linked(a, sk["col"])
                    kb = _sort_value_linked(b, sk["col"])
                    if ka < kb: return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb: return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(_cmp))
        return data

    def _calc_line(self, l: dict) -> dict:
        try: base = float(l["base_amt"]) if l["base_amt"] else 0
        except: base = 0
        bi = base * self.rate; ga = bi * self.gst_pct / 100; gr = bi + ga
        return {"basic_inr": bi, "gst_amt": ga, "gross": gr, "base": base}

    def _collect_ded_by_gl(self) -> dict:
        by_gl: dict = {}
        for d in self.ded_items:
            try: amt = float(d["amount"]) if d.get("amount") else 0
            except: amt = 0
            if amt == 0: continue
            gl = d.get("gl_name", "") or "Other Deductions"
            by_gl[gl] = by_gl.get(gl, 0) + amt
        return by_gl

    @rx.var
    def line_calcs(self) -> list[dict]:
        return [{"basic_inr_fmt": fmt_inr(c["basic_inr"]) if c["basic_inr"] else "", "gst_fmt": fmt_inr(c["gst_amt"]) if c["gst_amt"] else "", "gross_fmt": fmt_inr(c["gross"]) if c["gross"] else ""} for c in [self._calc_line(l) for l in self.lines]]

    @rx.var
    def totals(self) -> dict:
        basic = gst = gross = 0.0
        for l in self.lines:
            c = self._calc_line(l); basic += c["basic_inr"]; gst += c["gst_amt"]; gross += c["gross"]
        return {"basic": fmt_inr(basic), "gst": fmt_inr(gst), "gross": fmt_inr(gross), "gross_raw": gross}

    @rx.var
    def total_tds(self) -> float:
        try: return float(self.tds_amount) if self.tds_amount else 0
        except: return 0

    @rx.var
    def total_ded(self) -> float:
        t = 0.0
        for d in self.ded_items:
            try: t += float(d["amount"]) if d.get("amount") else 0
            except: pass
        return t

    @rx.var
    def total_ded_fmt(self) -> str: return fmt_inr(self.total_ded)

    @rx.var
    def net_amount_raw(self) -> float:
        return self.totals["gross_raw"] - self.total_tds - self.total_ded

    @rx.var
    def net_amount_fmt(self) -> str: return fmt_inr(self.net_amount_raw)

    @rx.var
    def has_ded(self) -> bool: return self.total_ded != 0

    @rx.var
    def excluded_ded_gls(self) -> list[str]:
        excluded = {"GST Input CGST", "GST Input SGST", "GST Input IGST", "TDS Payable"}
        if self.vendor_name:
            excluded.add(self.vendor_name)
        for l in self.lines:
            if l.get("gl_name"):
                excluded.add(l["gl_name"])
        return list(excluded)

    @rx.var
    def ded_gl_name_list(self) -> list[str]:
        excluded = set(self.excluded_ded_gls)
        return [g["name"] for g in self.gl_accounts if g["name"] not in excluded]

    @rx.var
    def net_words(self) -> str: return num_to_words(self.net_amount_raw)

    @rx.var
    def gl_impact_entries(self) -> list[dict]:
        if not self.vendor_name: return []
        entries = []; tb = 0.0
        cgst_r = float(self.cgst_rate) if self.cgst_rate else 0; sgst_r = float(self.sgst_rate) if self.sgst_rate else 0; igst_r = float(self.igst_rate) if self.igst_rate else 0
        for l in self.lines:
            c = self._calc_line(l)
            if c["base"] == 0: continue
            entries.append({"gl": l["gl_name"], "dr": fmt_inr(c["basic_inr"]), "cr": "", "is_dr": "yes"})
            tb += c["basic_inr"]
        tc = tb * cgst_r / 100; ts = tb * sgst_r / 100; ti = tb * igst_r / 100
        if tc > 0: entries.append({"gl": "GST Input CGST", "dr": fmt_inr(tc), "cr": "", "is_dr": "yes"})
        if ts > 0: entries.append({"gl": "GST Input SGST", "dr": fmt_inr(ts), "cr": "", "is_dr": "yes"})
        if ti > 0: entries.append({"gl": "GST Input IGST", "dr": fmt_inr(ti), "cr": "", "is_dr": "yes"})
        tt = self.total_tds
        if tt > 0: entries.append({"gl": "TDS Payable" + (f" ({self.tds_section})" if self.tds_section else ""), "dr": "", "cr": fmt_inr(tt), "is_dr": "no"})
        ded_by_gl = self._collect_ded_by_gl()
        for gl_name, amt in ded_by_gl.items():
            if amt > 0: entries.append({"gl": gl_name, "dr": "", "cr": fmt_inr(amt), "is_dr": "no"})
            elif amt < 0: entries.append({"gl": gl_name, "dr": fmt_inr(abs(amt)), "cr": "", "is_dr": "yes"})
        net = self.net_amount_raw
        entries.append({"gl": self.vendor_name + " (Creditor)", "dr": "", "cr": fmt_inr(net), "is_dr": "no"})
        return entries

    @rx.var
    def gl_impact_total_dr(self) -> str:
        tb = sum(self._calc_line(l)["basic_inr"] for l in self.lines)
        cgst_r = float(self.cgst_rate) if self.cgst_rate else 0; sgst_r = float(self.sgst_rate) if self.sgst_rate else 0; igst_r = float(self.igst_rate) if self.igst_rate else 0
        total_ded = self.total_ded
        return fmt_inr(tb + tb * (cgst_r + sgst_r + igst_r) / 100 + (abs(total_ded) if total_ded < 0 else 0))

    @rx.var
    def gl_impact_total_cr(self) -> str:
        net = self.net_amount_raw
        total_tds = self.total_tds
        total_ded = self.total_ded
        return fmt_inr(net + total_tds + (total_ded if total_ded > 0 else 0))

    @rx.var
    def cc_total_pct(self) -> float:
        t = 0.0
        for a in self.cc_allocs:
            try: t += float(a["pct"]) if a["pct"] else 0
            except: pass
        return t
    @rx.var
    def cc_is_valid(self) -> bool:
        if not self.cc_allocs: return False
        return abs(self.cc_total_pct - 100) < 0.01 and all(a["name"] and a["pct"] for a in self.cc_allocs)
    @rx.var
    def cc_summary(self) -> str: return f"{len(self.cc_allocs)} center(s) \u00b7 100%" if self.cc_is_valid else "Set allocation..."
    @rx.var
    def can_save(self) -> bool: return bool(self.exp_date and self.entity_name and self.period and self.vendor_name and any(l["base_amt"] for l in self.lines) and self.cc_is_valid)
    @rx.var
    def line_count(self) -> int: return len(self.lines)
    @rx.var
    def void_active(self) -> bool: return self.is_void == "Yes"

    def _find_gl_id(self, name: str):
        for g in self.gl_accounts:
            if g["name"] == name: return g["id"]
        return None

    def save_exp(self, as_draft: bool = False):
        if self.is_saving: return
        self.is_saving = True; self.save_message = ""
        client = get_client()
        if not client: self.save_message = "Error: No DB"; self.is_saving = False; return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if not entity_id: self.save_message = "Error: Invalid entity"; self.is_saving = False; return
        cs = get_close_settings(client, entity_id)
        if cs["closed_date"] and is_date_locked(self.exp_date, cs["closed_date"]):
            self.save_message = f"Cannot save: date falls on or before the closed date ({cs['closed_date']}) for this entity."
            self.is_saving = False; return
        if cs["closed_period"] and is_period_locked(self.period, cs["closed_period"]):
            self.save_message = f"Cannot save: period falls on or before the closed period ({cs['closed_period']}) for this entity."
            self.is_saving = False; return
        try: parts = self.exp_date.split("/"); db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
        except: self.save_message = "Error: Invalid date"; self.is_saving = False; return
        db_void_date = None
        if self.is_void == "Yes" and self.void_date:
            try: vp = self.void_date.split("/"); db_void_date = f"{vp[2]}-{vp[1]}-{vp[0]}"
            except: pass

        vendor_gl_id = self._find_gl_id(self.vendor_name)
        cgst_gl_id = self._find_gl_id("GST Input CGST"); sgst_gl_id = self._find_gl_id("GST Input SGST"); igst_gl_id = self._find_gl_id("GST Input IGST")
        tds_gl_id = self._find_gl_id("TDS Payable")
        if not vendor_gl_id: self.save_message = "Error: Vendor GL not found"; self.is_saving = False; return

        cc_json = None
        if self.cc_is_valid:
            cc_json = []
            for i, a in enumerate(self.cc_allocs):
                cc_id = next((c["id"] for c in self.cost_centers if c["name"] == a["name"]), None)
                cc_json.append({"id": cc_id, "name": a["name"], "pct": float(a["pct"])})
        linked = list(self.linked_txn_srs) if self.linked_txn_srs else None
        r = self.rate; cgst_r = float(self.cgst_rate) if self.cgst_rate else 0; sgst_r = float(self.sgst_rate) if self.sgst_rate else 0; igst_r = float(self.igst_rate) if self.igst_rate else 0
        shared = {"sr_number": self.sr_number, "transaction_type": "Expense Bill", "date": db_date, "entity_id": entity_id, "period": self.period, "narration": self.narration or None, "document_number": self.document_number or None, "document_link": self.document_link or None, "is_draft": as_draft, "currency": self.currency, "exchange_rate": r, "cgst_rate": cgst_r, "sgst_rate": sgst_r, "igst_rate": igst_r, "tds_section": self.tds_section or None, "linked_transaction_number": linked, "is_void": self.is_void == "Yes", "void_comment": self.void_comment or None, "void_date": db_void_date, "cost_center_allocation": cc_json}

        try: client.table("transactions_data").delete().eq("sr_number", self.sr_number).eq("transaction_type", "Expense Bill").execute()
        except Exception as e: self.save_message = f"Error: {str(e)[:80]}"; self.is_saving = False; return

        rows = []; tb = 0.0
        for l in self.lines:
            c = self._calc_line(l)
            if c["base"] == 0: continue
            gl_id = self._find_gl_id(l["gl_name"])
            if not gl_id: continue
            rows.append({**shared, "gl_id": gl_id, "name": self.vendor_name, "debit": c["basic_inr"], "credit": 0, "amount_base_currency": c["base"], "basic_amount_inr": c["basic_inr"]})
            tb += c["basic_inr"]
        if not rows: self.save_message = "Error: No valid lines"; self.is_saving = False; return

        tc = tb * cgst_r / 100; ts = tb * sgst_r / 100; ti = tb * igst_r / 100
        if tc > 0 and cgst_gl_id: rows.append({**shared, "gl_id": cgst_gl_id, "name": "GST Input CGST", "debit": round(tc, 2), "credit": 0})
        if ts > 0 and sgst_gl_id: rows.append({**shared, "gl_id": sgst_gl_id, "name": "GST Input SGST", "debit": round(ts, 2), "credit": 0})
        if ti > 0 and igst_gl_id: rows.append({**shared, "gl_id": igst_gl_id, "name": "GST Input IGST", "debit": round(ti, 2), "credit": 0})
        total_tds = self.total_tds
        total_ded = self.total_ded
        total_gross = tb + tc + ts + ti
        total_net = total_gross - total_tds - total_ded
        if total_tds > 0 and tds_gl_id: rows.append({**shared, "gl_id": tds_gl_id, "name": "TDS Payable", "debit": 0, "credit": round(total_tds, 2)})
        rows.append({**shared, "gl_id": vendor_gl_id, "name": self.vendor_name, "debit": 0, "credit": round(total_net, 2)})
        ded_by_gl = self._collect_ded_by_gl()
        for ded_gl_name, ded_amt in ded_by_gl.items():
            if ded_amt == 0: continue
            dg = self._find_gl_id(ded_gl_name)
            if not dg: self.save_message = f"Error: Deduction GL '{ded_gl_name}' not found"; self.is_saving = False; return
            if ded_amt > 0: rows.append({**shared, "gl_id": dg, "name": ded_gl_name, "debit": 0, "credit": round(ded_amt, 2)})
            else: rows.append({**shared, "gl_id": dg, "name": ded_gl_name, "debit": round(abs(ded_amt), 2), "credit": 0})

        try:
            client.table("transactions_data").insert(rows).execute()
            self.is_saving = False
            return rx.redirect(f"/expense/list?saved={self.sr_number}")
        except Exception as e:
            self.save_message = f"Error: {str(e)[:120]}"
        self.is_saving = False

    def save_final(self): return self.save_exp(False)
    def save_draft(self): return self.save_exp(True)


# Render
def _edit_line_row(item: dict, calc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center", width="36px"),
        rx.table.cell(rx.select(ExpEditState.gl_name_list, value=item["gl_name"], placeholder="Select GL...", on_change=lambda v: ExpEditState.update_line_gl(item["id"], v), size="2", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), min_width="160px"),
        rx.table.cell(rx.input(value=item["base_amt"], placeholder="0.00", on_change=lambda v: ExpEditState.update_line_base(item["id"], v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}, disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), min_width="100px"),
        rx.table.cell(rx.text(calc["basic_inr_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", color="#5C6475"), text_align="right", min_width="100px"),
        rx.table.cell(rx.text(calc["gst_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", color="#5C6475"), text_align="right", min_width="90px"),
        rx.table.cell(rx.text(calc["gross_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right", min_width="100px"),
        rx.table.cell(rx.cond(ExpEditState.line_count > 1, rx.icon_button(rx.icon("x", size=14), on_click=ExpEditState.remove_line(item["id"]), variant="ghost", color_scheme="red", size="1"), rx.fragment()), width="36px", text_align="center"),
    )

def _edit_ded_row(d: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(ExpEditState.ded_gl_name_list, value=d["gl_name"], placeholder="Select GL...", on_change=lambda v: ExpEditState.update_ded_gl(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=d["name"], placeholder="e.g. Discount", on_change=lambda v: ExpEditState.update_ded_name(index, v), size="2")),
        rx.table.cell(rx.input(value=d["amount"], placeholder="0.00", on_change=lambda v: ExpEditState.update_ded_amount(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="120px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=ExpEditState.remove_ded_row(index), variant="ghost", color_scheme="red", size="1"), width="40px", text_align="center"),
    )

def _edit_gl_row(entry: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(entry["gl"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.cond(entry["is_dr"] == "yes", rx.text("\u20b9 ", entry["dr"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("\u2014", color="#CBD5E1")), text_align="right"),
        rx.table.cell(rx.cond(entry["is_dr"] == "no", rx.text("\u20b9 ", entry["cr"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("\u2014", color="#CBD5E1")), text_align="right"),
    )

def _edit_cc_row(alloc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(ExpEditState.cc_name_list, value=alloc["name"], placeholder="Select...", on_change=lambda v: ExpEditState.update_cc_name(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=alloc["pct"], placeholder="0", on_change=lambda v: ExpEditState.update_cc_pct(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=ExpEditState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px", text_align="center"),
    )

def _edit_linked_txn_row(t: dict) -> rx.Component:
    is_sel = t["selected"] == "yes"
    return rx.table.row(
        rx.table.cell(
            rx.hstack(
                rx.cond(is_sel, rx.icon("square-check", size=14, color="#4361EE"), rx.icon("square", size=14, color="#CBD5E1")),
                spacing="0",
            ),
            width="30px", text_align="center",
        ),
        rx.table.cell(rx.text(t["sr_number"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500")),
        rx.table.cell(rx.badge(t["txn_type"], color_scheme="blue", size="1", variant="soft")),
        rx.table.cell(rx.text(t["date"], font_size="11px")),
        rx.table.cell(rx.text("\u20b9 ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#5C6475", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        on_click=ExpEditState.toggle_linked_txn(t["sr_number"]),
        cursor="pointer",
        bg=rx.cond(is_sel, "#EEF2FF", "white"),
        _hover={"bg": rx.cond(is_sel, "#EEF2FF", "#F8FAFC")},
    )

def _linked_filter_item_row_edit(item: dict) -> rx.Component:
    return rx.hstack(
        rx.cond(item["selected"] == "yes", rx.icon("square-check", size=14, color="#4361EE"), rx.icon("square", size=14, color="#CBD5E1")),
        rx.text(item["value"], font_size="13px"),
        on_click=ExpEditState.toggle_linked_filter_item(item["value"]),
        cursor="pointer", spacing="2", padding="4px 8px",
        _hover={"bg": "#F3F4F6"}, border_radius="4px", width="100%",
    )

def _col_header_linked_edit(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    is_filtered = ExpEditState.linked_filter_active_flags[col_index] == "active"
    has_sort = ExpEditState.linked_sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(label, font_size="11px", font_weight="600", color=rx.cond(is_active, "#4361EE", "inherit")),
                rx.text(ExpEditState.linked_sort_indicators[col_index], font_size="10px", color="#4361EE", font_weight="700"),
                spacing="1",
                on_click=ExpEditState.toggle_linked_sort(col_key),
                cursor="pointer", _hover={"color": "#4361EE"},
            ),
            rx.icon_button(
                rx.icon("list-filter", size=10),
                on_click=ExpEditState.open_linked_filter_modal(col_key),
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

def _linked_filter_modal_edit() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ExpEditState.linked_lm_title),
            rx.alert_dialog.description(rx.box(
                rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                rx.input(value=ExpEditState.linked_lm_search, on_change=ExpEditState.set_linked_lm_search, placeholder="Search values...", size="2", margin_bottom="8px", width="100%"),
                rx.hstack(
                    rx.button("Select All", on_click=ExpEditState.select_all_linked_filter, variant="ghost", size="1", color_scheme="blue"),
                    rx.button("Clear", on_click=ExpEditState.clear_all_linked_filter, variant="ghost", size="1"),
                    rx.spacer(),
                    rx.text(ExpEditState.linked_lm_count, " selected", font_size="11px", color="#94A3B8"),
                    spacing="2", margin_bottom="4px",
                ),
                rx.box(
                    rx.foreach(ExpEditState.linked_filter_modal_items, _linked_filter_item_row_edit),
                    max_height="240px", overflow_y="auto", border="1px solid #E9ECF2", border_radius="6px", padding="4px",
                ),
            )),
            rx.hstack(
                rx.button("Clear Filter", on_click=ExpEditState.clear_linked_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=ExpEditState.close_linked_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=ExpEditState.apply_linked_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=ExpEditState.close_linked_filter_modal,
            max_width="420px",
        ),
        open=ExpEditState.linked_lm_open,
        on_open_change=lambda v: ExpEditState.close_linked_filter_modal(),
    )


def exp_edit_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(rx.hstack(rx.link(rx.icon_button(rx.icon("arrow-left", size=16), variant="ghost", size="1"), href="/expense/list"), rx.box(rx.text("EB", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg=rx.cond(ExpEditState.void_active, "#DC2626", "linear-gradient(135deg, #DC2626, #F76B15)"), display="flex", align_items="center", justify_content="center"), rx.box(rx.hstack(rx.heading("Edit Expense Bill", size="4"), rx.cond(ExpEditState.void_active, rx.badge("VOID", color_scheme="red", size="2"), rx.fragment()), spacing="2"), rx.text(ExpEditState.sr_number, font_size="11px", color="#94A3B8", font_family="'JetBrains Mono', monospace")), spacing="3"), rx.cond(ExpEditState.save_message != "", rx.badge(ExpEditState.save_message, color_scheme=rx.cond(ExpEditState.save_message.contains("Error"), "red", "green"), size="2"), rx.fragment()), justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100"),
        rx.box(
            # Header
            rx.box(rx.text("EXPENSE BILL HEADER", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(rx.box(rx.hstack(rx.text("Date", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.input(value=ExpEditState.exp_date, on_change=ExpEditState.set_exp_date, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked), flex="1"), rx.box(rx.hstack(rx.text("Entity", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.select(ExpEditState.entity_name_list, value=ExpEditState.entity_name, on_change=ExpEditState.set_entity_name, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.hstack(rx.text("Vendor", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.select(ExpEditState.vendor_name_list, value=ExpEditState.vendor_name, on_change=ExpEditState.set_vendor_name, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.hstack(rx.text("Period", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.select(ExpEditState.periods, value=ExpEditState.period, on_change=ExpEditState.set_period, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_period_locked), flex="1"), spacing="4", width="100%"),
                rx.hstack(rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.narration, on_change=ExpEditState.set_narration, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="2"), rx.box(rx.text("Doc Number", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.document_number, on_change=ExpEditState.set_document_number, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("Doc Link", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.document_link, on_change=ExpEditState.set_document_link, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("Terms", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.vendor_terms, size="2", margin_top="4px", width="100%", disabled=True), flex="1"), spacing="4", width="100%", margin_top="16px"),
                rx.hstack(rx.box(rx.text("GST No", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.vendor_gst, size="2", margin_top="4px", width="100%", disabled=True), flex="1"), rx.box(rx.text("Currency", font_size="11px", font_weight="600", color="#5C6475"), rx.select(["INR", "AUD", "AED", "USD"], value=ExpEditState.currency, on_change=ExpEditState.set_currency, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("Ex Rate", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.exchange_rate, on_change=ExpEditState.set_exchange_rate, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("CGST %", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.cgst_rate, on_change=ExpEditState.set_cgst_rate, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("SGST %", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.sgst_rate, on_change=ExpEditState.set_sgst_rate, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("IGST %", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.igst_rate, on_change=ExpEditState.set_igst_rate, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), spacing="4", width="100%", margin_top="16px"),
                rx.hstack(rx.box(rx.text("TDS Section", font_size="11px", font_weight="600", color="#5C6475"), rx.select(ExpEditState.tds_section_list, value=ExpEditState.tds_section, on_change=ExpEditState.set_tds_section, size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(rx.text("Linked Transactions", font_size="11px", font_weight="600", color="#5C6475"), rx.button(ExpEditState.linked_summary, on_click=ExpEditState.open_linked_modal, variant=rx.cond(ExpEditState.has_linked, "solid", "outline"), color_scheme=rx.cond(ExpEditState.has_linked, "blue", "gray"), size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), spacing="4", width="100%", margin_top="16px"),
                rx.hstack(rx.box(rx.hstack(rx.text("Cost Center", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.button(ExpEditState.cc_summary, on_click=ExpEditState.open_cc_modal, variant=rx.cond(ExpEditState.cc_is_valid, "solid", "outline"), color_scheme=rx.cond(ExpEditState.cc_is_valid, "green", "gray"), size="2", margin_top="4px", width="100%", disabled=ExpEditState.edit_date_locked | ExpEditState.edit_period_locked), flex="1"), rx.box(flex="3"), spacing="4", width="100%", margin_top="16px"),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px",
            ),
            # Void
            rx.box(rx.text("VOID INFORMATION", font_size="11px", font_weight="700", color=rx.cond(ExpEditState.void_active, "#DC2626", "#5C6475"), letter_spacing="0.08em", margin_bottom="16px"), rx.hstack(rx.box(rx.text("Is Void?", font_size="11px", font_weight="600", color="#5C6475"), rx.select(["No", "Yes"], value=ExpEditState.is_void, on_change=ExpEditState.set_is_void, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.text("Void Comment", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.void_comment, on_change=ExpEditState.set_void_comment, placeholder=rx.cond(ExpEditState.void_active, "Reason...", "N/A"), size="2", margin_top="4px", width="100%", disabled=rx.cond(ExpEditState.void_active, False, True)), flex="2"), rx.box(rx.text("Void Date", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=ExpEditState.void_date, size="2", margin_top="4px", width="100%", disabled=True), flex="1"), spacing="4", width="100%"), bg=rx.cond(ExpEditState.void_active, "#FFF8F8", "white"), border_radius="12px", border=rx.cond(ExpEditState.void_active, "1px solid #FECDD3", "1px solid #E1E5EE"), padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px"),
            # Lines
            rx.box(rx.hstack(rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"), rx.button("+ Add Line", on_click=ExpEditState.add_line, variant="ghost", color_scheme="blue", size="1"), justify="between", padding="14px 24px", border_bottom="1px solid #E1E5EE"), rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("#", width="36px", text_align="center"), rx.table.column_header_cell("GL Account", min_width="160px"), rx.table.column_header_cell("Amt (Base)", min_width="100px", text_align="right"), rx.table.column_header_cell("Basic INR", min_width="100px", text_align="right"), rx.table.column_header_cell("GST Amt", min_width="90px", text_align="right"), rx.table.column_header_cell("Gross", min_width="100px", text_align="right"), rx.table.column_header_cell("", width="36px"))), rx.table.body(rx.foreach(ExpEditState.lines, lambda item, idx: _edit_line_row(item, ExpEditState.line_calcs[idx], idx))), width="100%"), overflow_x="auto", padding="0 24px 16px"), bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden"),
            # Summary
            rx.box(
                rx.text("SUMMARY & ADJUSTMENTS", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em", margin_bottom="12px"),
                rx.hstack(
                    rx.text("Basic: \u20b9 ", ExpEditState.totals["basic"], font_size="12px", font_family="'JetBrains Mono', monospace"),
                    rx.text("GST: \u20b9 ", ExpEditState.totals["gst"], font_size="12px", font_family="'JetBrains Mono', monospace"),
                    rx.text("Gross: \u20b9 ", ExpEditState.totals["gross"], font_size="12px", font_weight="600", font_family="'JetBrains Mono', monospace"),
                    spacing="4",
                ),
                rx.divider(margin_y="12px"),
                rx.hstack(
                    rx.hstack(
                        rx.text("TDS Amount", font_size="12px", color="#5C6475"),
                        rx.input(value=ExpEditState.tds_amount, on_change=ExpEditState.set_tds_amount, placeholder="0.00", type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace", "max_width": "120px"}, disabled=ExpEditState.edit_date_locked & ExpEditState.edit_period_locked),
                        spacing="2", align="center",
                    ),
                    rx.hstack(
                        rx.text("Other Deductions", font_size="12px", color="#5C6475"),
                        rx.button(
                            rx.cond(ExpEditState.has_ded, rx.text("\u20b9 ", ExpEditState.total_ded_fmt, font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("Set...", font_size="12px", color="#94A3B8")),
                            on_click=ExpEditState.open_ded_modal,
                            variant=rx.cond(ExpEditState.has_ded, "soft", "outline"),
                            color_scheme=rx.cond(ExpEditState.has_ded, "blue", "gray"),
                            size="1",
                            disabled=ExpEditState.edit_date_locked & ExpEditState.edit_period_locked,
                        ),
                        spacing="2", align="center",
                    ),
                    rx.spacer(),
                    rx.text("Net: \u20b9 ", ExpEditState.net_amount_fmt, font_size="14px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#DC2626"),
                    spacing="4", align="center",
                ),
                rx.text("Net in words: ", ExpEditState.net_words, font_size="12px", color="#5C6475", font_style="italic", margin_top="8px"),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="16px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px",
            ),
            # Actions
            rx.hstack(rx.link(rx.button("Back to List", variant="outline", size="2"), href="/expense/list"), rx.button(rx.icon("eye", size=14), " GL Impact", on_click=ExpEditState.open_gl_impact, variant="outline", size="2"), rx.spacer(), rx.button("Save as Draft", on_click=ExpEditState.save_draft, variant="outline", size="2", disabled=rx.cond(ExpEditState.can_save, False, True) | (ExpEditState.edit_date_locked & ExpEditState.edit_period_locked)), rx.button("Save", on_click=ExpEditState.save_final, size="2", color_scheme="red", disabled=rx.cond(ExpEditState.can_save, False, True) | (ExpEditState.edit_date_locked & ExpEditState.edit_period_locked)), spacing="3"),
            max_width="1400px", margin="0 auto", padding="24px 28px 60px",
        ),
        # Modals
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("Other Deductions"), rx.alert_dialog.description(rx.box(rx.text("Positive = deducted. Negative = added.", font_size="11px", color="#94A3B8", margin_bottom="12px"), rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Description"), rx.table.column_header_cell("Amount (\u20b9)", width="120px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(ExpEditState.ded_items, lambda d, idx: _edit_ded_row(d, idx))), width="100%"), rx.hstack(rx.button("+ Add Row", on_click=ExpEditState.add_ded_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: \u20b9 ", ExpEditState.ded_modal_total_fmt, font_weight="700", font_family="'JetBrains Mono', monospace"), margin_top="12px"))), rx.hstack(rx.button("Cancel", on_click=ExpEditState.close_ded_modal, variant="outline", size="2"), rx.button("Save", on_click=ExpEditState.save_ded_modal, size="2", color_scheme="blue"), spacing="3", justify="end", margin_top="16px"), max_width="600px"), open=ExpEditState.show_ded_modal, on_open_change=lambda v: ExpEditState.close_ded_modal()),
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("GL Impact Preview"), rx.alert_dialog.description(rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Debit (\u20b9)", text_align="right", width="140px"), rx.table.column_header_cell("Credit (\u20b9)", text_align="right", width="140px"))), rx.table.body(rx.foreach(ExpEditState.gl_impact_entries, lambda e, idx: _edit_gl_row(e, idx))), width="100%"), rx.hstack(rx.text("Total", font_weight="700"), rx.spacer(), rx.text("\u20b9 ", ExpEditState.gl_impact_total_dr, font_weight="700", font_family="'JetBrains Mono', monospace"), rx.text("\u20b9 ", ExpEditState.gl_impact_total_cr, font_weight="700", font_family="'JetBrains Mono', monospace"), spacing="4", padding="10px 0", border_top="2px solid #E1E5EE", margin_top="8px"))), rx.hstack(rx.button("Close", on_click=ExpEditState.close_gl_impact, variant="outline", size="2"), justify="end", margin_top="16px"), max_width="620px"), open=ExpEditState.show_gl_impact, on_open_change=lambda v: ExpEditState.close_gl_impact()),
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("Cost Center Allocation"), rx.alert_dialog.description(rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("Cost Center"), rx.table.column_header_cell("%", width="100px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(ExpEditState.cc_allocs, lambda a, i: _edit_cc_row(a, i))), width="100%"), rx.hstack(rx.button("+ Add Row", on_click=ExpEditState.add_cc_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ", ExpEditState.cc_total_pct, "%", font_weight="700", color=rx.cond(ExpEditState.cc_is_valid, "#059669", "#DC2626"), font_family="'JetBrains Mono', monospace"), margin_top="12px"))), rx.hstack(rx.button("Cancel", on_click=ExpEditState.close_cc_modal, variant="outline", size="2"), rx.button("Save", on_click=ExpEditState.close_cc_modal, size="2", color_scheme="green", disabled=rx.cond(ExpEditState.cc_is_valid, False, True)), spacing="3", justify="end", margin_top="16px")), open=ExpEditState.show_cc_modal, on_open_change=lambda v: ExpEditState.close_cc_modal()),
        # Linked Transaction Modal
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Linked Transactions"),
                rx.alert_dialog.description(rx.box(
                    rx.text(ExpEditState.linked_count, " transaction(s) selected", font_size="11px", color="#94A3B8", margin_bottom="4px"),
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("", width="30px"),
                                _col_header_linked_edit("Sr No.", 0, "sr_number"),
                                _col_header_linked_edit("Type", 1, "txn_type"),
                                _col_header_linked_edit("Date", 2, "date"),
                                _col_header_linked_edit("Amount", 3, "amount", text_align="right"),
                                _col_header_linked_edit("Name", 4, "name"),
                            )),
                            rx.table.body(rx.foreach(ExpEditState.filtered_linkable_txns, _edit_linked_txn_row)),
                            width="100%",
                        ),
                        max_height="300px", overflow_y="auto",
                        border="1px solid #E9ECF2", border_radius="6px",
                    ),
                )),
                rx.hstack(
                    rx.button("Done", on_click=ExpEditState.close_linked_modal, color_scheme="blue", size="2"),
                    spacing="3", justify="end", margin_top="16px",
                ),
                on_escape_key_down=ExpEditState.close_linked_modal,
                max_width="700px",
            ),
            open=ExpEditState.show_linked_modal,
            on_open_change=lambda v: ExpEditState.close_linked_modal(),
        ),
        _linked_filter_modal_edit(),
        min_height="100vh", bg="#F4F6F9", on_mount=ExpEditState.load_data,
    ))
