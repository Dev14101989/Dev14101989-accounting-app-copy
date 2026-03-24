"""ICJE Add page — Inter-Company Journal Entry with subsidiary per line."""
import json
import reflex as rx
from datetime import date as date_type
from functools import cmp_to_key
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words
from accounting_app.state.close_utils import get_close_settings, is_date_locked, is_period_locked

# Linkable transaction types for ICJE
ICJE_LINKABLE = ["Invoice", "Bill", "JE", "ICJE", "Bank Payment", "Bank Receipt"]
ICJE_LINKABLE_DB = {
    "Invoice": "Invoice", "Bill": "Expense Bill", "JE": "Journal Entry",
    "ICJE": "Inter-Company JE", "Bank Payment": "Bank Payment", "Bank Receipt": "Bank Receipt",
}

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


class ICJEAddState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    cost_centers: list[dict] = []
    periods: list[str] = []

    # Header
    je_date: str = ""
    entity_name: str = ""
    period: str = ""
    narration: str = ""
    document_number: str = ""
    document_link: str = ""

    # Lines: id, subsidiary_name, gl_name, name, debit, credit
    lines: list[dict] = []
    next_line_id: int = 3

    # Cost center
    cc_allocs: list[dict] = []
    show_cc_modal: bool = False

    # Linked transactions
    linked_txn_srs: list[str] = []
    show_linked_modal: bool = False
    linkable_txns: list[dict] = []
    linked_applied_filters: dict = {}
    linked_sort_keys: list[dict] = []
    linked_lm_open: bool = False
    linked_lm_col: str = ""
    linked_lm_selected: list[str] = []
    linked_lm_search: str = ""

    save_message: str = ""
    is_saving: bool = False

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("entity").select("id, name").order("name").execute()
        self.entities = res.data or []
        res = client.table("gl").select("id, name, gl_type_2, gl_subtype_1").order("name").execute()
        self.gl_accounts = res.data or []
        res = client.table("cost_center").select("id, name").order("name").execute()
        self.cost_centers = res.data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]

        params = self.router.page.params
        copy_sr = params.get("copy", "")
        if copy_sr:
            self._load_copy_data(client, copy_sr)
        else:
            today = date_type.today()
            self.je_date = today.strftime("%d/%m/%Y")
            self.lines = [
                {"id": 1, "subsidiary_name": "", "gl_name": "", "name": "", "debit": "", "credit": ""},
                {"id": 2, "subsidiary_name": "", "gl_name": "", "name": "", "debit": "", "credit": ""},
            ]
            self.next_line_id = 3
            self.cc_allocs = [{"name": "", "pct": ""}]
        self.save_message = ""

    def _load_copy_data(self, client, sr: str):
        res = client.table("transactions_data").select(
            "*, entity:entity_id(name), gl:gl_id(name), subsidiary:subsidiary_entity_id(name)"
        ).eq("sr_number", sr).eq("transaction_type", "Inter-Company JE").execute()
        rows = res.data or []
        if not rows:
            self.save_message = f"Error: ICJE {sr} not found for copying"
            return

        first = rows[0]
        entity_name = ""
        if first.get("entity") and isinstance(first["entity"], dict):
            entity_name = first["entity"].get("name", "")

        today = date_type.today()
        self.je_date = today.strftime("%d/%m/%Y")
        self.entity_name = entity_name
        self.period = first.get("period", "")
        self.narration = first.get("narration", "") or ""
        self.document_number = first.get("document_number", "") or ""
        self.document_link = first.get("document_link", "") or ""

        cc = first.get("cost_center_allocation")
        if cc and isinstance(cc, list):
            self.cc_allocs = [{"name": a.get("name", ""), "pct": str(a.get("pct", ""))} for a in cc]
        else:
            self.cc_allocs = [{"name": "", "pct": ""}]

        line_id = 1
        lines = []
        for r in rows:
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            sub_name = ""
            if r.get("subsidiary") and isinstance(r["subsidiary"], dict):
                sub_name = r["subsidiary"].get("name", "")
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            lines.append({
                "id": line_id, "subsidiary_name": sub_name, "gl_name": gl_name,
                "name": r.get("name", "") or "",
                "debit": str(dr) if dr else "", "credit": str(cr) if cr else "",
            })
            line_id += 1
        self.lines = lines
        self.next_line_id = line_id

    # Header setters
    def set_je_date(self, v: str): self.je_date = v
    def set_entity_name(self, v: str): self.entity_name = v
    def set_period(self, v: str): self.period = v
    def set_narration(self, v: str): self.narration = v
    def set_document_number(self, v: str): self.document_number = v
    def set_document_link(self, v: str): self.document_link = v

    # Line item methods
    def add_line(self):
        self.lines = self.lines + [{"id": self.next_line_id, "subsidiary_name": "", "gl_name": "", "name": "", "debit": "", "credit": ""}]
        self.next_line_id += 1

    def remove_line(self, line_id: int):
        if len(self.lines) > 1:
            self.lines = [l for l in self.lines if l["id"] != line_id]

    def update_line_subsidiary(self, line_id: int, val: str):
        self.lines = [{**l, "subsidiary_name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_gl(self, line_id: int, val: str):
        self.lines = [{**l, "gl_name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_name(self, line_id: int, val: str):
        self.lines = [{**l, "name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_debit(self, line_id: int, val: str):
        self.lines = [{**l, "debit": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_credit(self, line_id: int, val: str):
        self.lines = [{**l, "credit": val} if l["id"] == line_id else l for l in self.lines]

    # Cost center
    def open_cc_modal(self): self.show_cc_modal = True
    def close_cc_modal(self): self.show_cc_modal = False
    def add_cc_row(self):
        self.cc_allocs = self.cc_allocs + [{"name": "", "pct": ""}]
    def remove_cc_row(self, idx: int):
        self.cc_allocs = [a for i, a in enumerate(self.cc_allocs) if i != idx]
    def update_cc_name(self, idx: int, val: str):
        self.cc_allocs = [{**a, "name": val} if i == idx else a for i, a in enumerate(self.cc_allocs)]
    def update_cc_pct(self, idx: int, val: str):
        self.cc_allocs = [{**a, "pct": val} if i == idx else a for i, a in enumerate(self.cc_allocs)]

    # ── Linked transaction methods ──
    def open_linked_modal(self):
        self._load_linkable_txns()
        self.linked_applied_filters = {}
        self.linked_sort_keys = []
        self.show_linked_modal = True

    def close_linked_modal(self):
        self.show_linked_modal = False

    def _load_linkable_txns(self):
        client = get_client()
        if not client:
            return
        # Collect all subsidiary entity IDs used in lines + header entity
        entity_ids = set()
        header_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if header_id:
            entity_ids.add(header_id)
        for l in self.lines:
            sub_id = next((e["id"] for e in self.entities if e["name"] == l.get("subsidiary_name", "")), None)
            if sub_id:
                entity_ids.add(sub_id)
        if not entity_ids:
            return
        entity_name_map = {e["id"]: e["name"] for e in self.entities}
        all_txns = []
        for label, db_type in ICJE_LINKABLE_DB.items():
            for eid in entity_ids:
                res = client.table("transactions_data").select(
                    "sr_number, date, name, narration, debit, credit"
                ).eq("transaction_type", db_type).eq("entity_id", eid).order("sr_number", desc=True).execute()
                ent_name = entity_name_map.get(eid, "")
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
                            "amount": 0.0, "txn_type": label, "entity_name": ent_name,
                            "selected": "yes" if sr in self.linked_txn_srs else "no",
                        }
                    groups[sr]["amount"] += float(r.get("debit", 0) or 0)
                for g in groups.values():
                    g["amount_fmt"] = fmt_inr(g["amount"])
                    # Avoid duplicates from multiple entity matches
                    if not any(t["sr_number"] == g["sr_number"] for t in all_txns):
                        all_txns.append(g)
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

    # Computed
    @rx.var
    def gl_name_list(self) -> list[str]:
        return [g["name"] for g in self.gl_accounts]

    @rx.var
    def ap_ar_name_list(self) -> list[str]:
        return [g["name"] for g in self.gl_accounts if g.get("gl_type_2") in ("Sundry Debtors", "Sundry Creditors")]

    @rx.var
    def entity_name_list(self) -> list[str]:
        return [e["name"] for e in self.entities]

    @rx.var
    def cc_name_list(self) -> list[str]:
        return [c["name"] for c in self.cost_centers]

    @rx.var
    def total_debit(self) -> float:
        t = 0.0
        for l in self.lines:
            try: t += float(l["debit"]) if l["debit"] else 0
            except: pass
        return t

    @rx.var
    def total_credit(self) -> float:
        t = 0.0
        for l in self.lines:
            try: t += float(l["credit"]) if l["credit"] else 0
            except: pass
        return t

    @rx.var
    def total_debit_fmt(self) -> str: return fmt_inr(self.total_debit)
    @rx.var
    def total_credit_fmt(self) -> str: return fmt_inr(self.total_credit)

    @rx.var
    def entity_balances(self) -> list[dict]:
        """Compute debit/credit totals per subsidiary entity."""
        balances: dict = {}
        for l in self.lines:
            sub = l.get("subsidiary_name", "")
            if not sub:
                continue
            if sub not in balances:
                balances[sub] = {"entity": sub, "debit": 0.0, "credit": 0.0}
            try:
                balances[sub]["debit"] += float(l["debit"]) if l["debit"] else 0
            except: pass
            try:
                balances[sub]["credit"] += float(l["credit"]) if l["credit"] else 0
            except: pass
        result = []
        for b in balances.values():
            diff = b["debit"] - b["credit"]
            result.append({
                "entity": b["entity"],
                "debit_fmt": fmt_inr(b["debit"]),
                "credit_fmt": fmt_inr(b["credit"]),
                "diff": diff,
                "diff_fmt": fmt_inr(abs(diff)),
                "is_balanced": "yes" if abs(diff) < 0.01 and b["debit"] > 0 else "no",
            })
        return result

    @rx.var
    def all_entities_balanced(self) -> bool:
        """True only if every subsidiary has matching debit/credit totals."""
        ebs = self.entity_balances
        if not ebs:
            return False
        return all(b["is_balanced"] == "yes" for b in ebs)

    @rx.var
    def unique_entity_count(self) -> int:
        return len({l.get("subsidiary_name", "") for l in self.lines if l.get("subsidiary_name", "")})

    @rx.var
    def is_balanced(self) -> bool:
        return self.all_entities_balanced

    @rx.var
    def balance_diff(self) -> str:
        if self.all_entities_balanced:
            return "Balanced"
        return "Entity-level imbalance — see details below"

    @rx.var
    def amount_words(self) -> str: return num_to_words(self.total_debit)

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
    def cc_summary(self) -> str:
        return f"{len(self.cc_allocs)} center(s) \u00b7 100%" if self.cc_is_valid else "Set allocation..."

    @rx.var
    def can_save(self) -> bool:
        return bool(self.je_date and self.entity_name and self.period and self.all_entities_balanced and self.cc_is_valid and self.unique_entity_count >= 2)

    @rx.var
    def line_count(self) -> int: return len(self.lines)

    @rx.var
    def linked_count(self) -> int: return len(self.linked_txn_srs)

    @rx.var
    def linked_summary(self) -> str:
        n = len(self.linked_txn_srs)
        return f"{n} linked" if n > 0 else "Link transactions..."

    @rx.var
    def has_linked(self) -> bool: return len(self.linked_txn_srs) > 0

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

    # Save
    def _generate_sr_number(self, client, entity_id: int) -> str:
        from datetime import datetime as dt
        try:
            parts = self.je_date.split("/")
            month, year = parts[1], parts[2]
        except:
            now = dt.now()
            month, year = f"{now.month:02d}", str(now.year)
        eid = f"{entity_id:02d}"
        prefix = f"ICJE-{eid}-{year}{month}"
        res = client.table("transactions_data").select("sr_number").like("sr_number", f"{prefix}%").order("sr_number", desc=True).limit(1).execute()
        seq = int(res.data[0]["sr_number"][-3:]) + 1 if res.data else 1
        return f"{prefix}{seq:03d}"

    def save_icje(self, as_draft: bool = False):
        if self.is_saving: return
        self.is_saving = True
        self.save_message = ""
        client = get_client()
        if not client:
            self.save_message = "Error: No database connection"
            self.is_saving = False
            return

        # Header entity for sr_number generation
        header_entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if not header_entity_id:
            self.save_message = "Error: Select a primary entity"
            self.is_saving = False
            return

        cs = get_close_settings(client, header_entity_id)
        if cs["closed_date"] and is_date_locked(self.je_date, cs["closed_date"]):
            self.save_message = f"Cannot save: date falls on or before the closed date ({cs['closed_date']}) for this entity."
            self.is_saving = False
            return
        if cs["closed_period"] and is_period_locked(self.period, cs["closed_period"]):
            self.save_message = f"Cannot save: period falls on or before the closed period ({cs['closed_period']}) for this entity."
            self.is_saving = False
            return

        sr_number = self._generate_sr_number(client, header_entity_id)
        try:
            parts = self.je_date.split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
        except:
            self.save_message = "Error: Invalid date"
            self.is_saving = False
            return

        # Cost center
        cc_json = None
        if self.cc_is_valid:
            cc_json = []
            for i, a in enumerate(self.cc_allocs):
                cc_id = next((c["id"] for c in self.cost_centers if c["name"] == a["name"]), None)
                cc_json.append({"id": cc_id, "name": a["name"], "pct": float(a["pct"])})

        # Linked transactions
        linked_json = list(self.linked_txn_srs) if self.linked_txn_srs else None

        rows = []
        for l in self.lines:
            dr = float(l["debit"]) if l["debit"] else 0
            cr = float(l["credit"]) if l["credit"] else 0
            if dr == 0 and cr == 0: continue
            gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == l["gl_name"]), None)
            if not gl_id: continue
            # entity_id = subsidiary entity (multi-book posting)
            sub_id = next((e["id"] for e in self.entities if e["name"] == l["subsidiary_name"]), None)
            if not sub_id:
                self.save_message = f"Error: Select subsidiary for all lines"
                self.is_saving = False
                return
            row = {
                "sr_number": sr_number,
                "transaction_type": "Inter-Company JE",
                "date": db_date,
                "entity_id": sub_id,  # Multi-book: entity = subsidiary
                "subsidiary_entity_id": sub_id,
                "period": self.period,
                "narration": self.narration or None,
                "document_number": self.document_number or None,
                "document_link": self.document_link or None,
                "is_draft": as_draft,
                "gl_id": gl_id,
                "name": l["name"] or None,
                "debit": dr,
                "credit": cr,
                "linked_transaction_number": linked_json,
                "cost_center_allocation": cc_json,
            }
            rows.append(row)

        if not rows:
            self.save_message = "Error: No valid lines"
            self.is_saving = False
            return

        try:
            client.table("transactions_data").insert(rows).execute()
            # Bidirectional linking
            if self.linked_txn_srs:
                for linked_sr in self.linked_txn_srs:
                    res = client.table("transactions_data").select("id, linked_transaction_number").eq("sr_number", linked_sr).limit(1).execute()
                    if not res.data:
                        continue
                    existing = res.data[0].get("linked_transaction_number") or []
                    if isinstance(existing, str):
                        try: existing = json.loads(existing)
                        except: existing = []
                    updated = list(set(existing + [sr_number]))
                    client.table("transactions_data").update({"linked_transaction_number": updated}).eq("sr_number", linked_sr).execute()
            self.is_saving = False
            return rx.redirect(f"/icje/list?saved={sr_number}")
        except Exception as e:
            self.save_message = f"Error: {str(e)[:100]}"
            self.is_saving = False

    def save_final(self): return self.save_icje(False)
    def save_draft(self): return self.save_icje(True)


# ── Render ──

def _line_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center", width="40px"),
        rx.table.cell(rx.select(ICJEAddState.entity_name_list, value=item["subsidiary_name"], placeholder="Select subsidiary...", on_change=lambda val: ICJEAddState.update_line_subsidiary(item["id"], val), size="2", width="100%"), min_width="180px"),
        rx.table.cell(rx.select(ICJEAddState.gl_name_list, value=item["gl_name"], placeholder="Select GL...", on_change=lambda val: ICJEAddState.update_line_gl(item["id"], val), size="2", width="100%"), min_width="180px"),
        rx.table.cell(rx.select(ICJEAddState.ap_ar_name_list, value=item["name"], placeholder="Select name...", on_change=lambda val: ICJEAddState.update_line_name(item["id"], val), size="2", width="100%"), min_width="160px"),
        rx.table.cell(rx.input(value=item["debit"], placeholder="0.00", on_change=lambda val: ICJEAddState.update_line_debit(item["id"], val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="120px"),
        rx.table.cell(rx.input(value=item["credit"], placeholder="0.00", on_change=lambda val: ICJEAddState.update_line_credit(item["id"], val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="120px"),
        rx.table.cell(
            rx.cond(ICJEAddState.line_count > 1, rx.icon_button(rx.icon("x", size=14), on_click=ICJEAddState.remove_line(item["id"]), variant="ghost", color_scheme="red", size="1"), rx.fragment()),
            text_align="center", width="40px",
        ),
    )


def _cc_row(alloc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(ICJEAddState.cc_name_list, value=alloc["name"], placeholder="Select...", on_change=lambda val: ICJEAddState.update_cc_name(index, val), size="2", width="100%")),
        rx.table.cell(rx.input(value=alloc["pct"], placeholder="0", on_change=lambda val: ICJEAddState.update_cc_pct(index, val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=ICJEAddState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px", text_align="center"),
    )


def _entity_balance_row(b: dict) -> rx.Component:
    balanced = b["is_balanced"] == "yes"
    return rx.hstack(
        rx.text(b["entity"], font_size="12px", font_weight="600", color="#7C3AED", min_width="120px"),
        rx.text("Dr: \u20b9 ", b["debit_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", min_width="120px"),
        rx.text("Cr: \u20b9 ", b["credit_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", min_width="120px"),
        rx.cond(
            balanced,
            rx.badge("Balanced", color_scheme="green", size="1"),
            rx.badge("Diff: \u20b9 ", b["diff_fmt"], color_scheme="red", size="1"),
        ),
        spacing="3", padding="4px 0",
    )


def _linked_txn_row(t: dict) -> rx.Component:
    is_sel = t["selected"] == "yes"
    return rx.table.row(
        rx.table.cell(
            rx.cond(is_sel, rx.icon("square-check", size=14, color="#7C3AED"), rx.icon("square", size=14, color="#CBD5E1")),
            width="30px", text_align="center",
        ),
        rx.table.cell(rx.text(t["sr_number"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500")),
        rx.table.cell(rx.badge(t["txn_type"], color_scheme="violet", size="1", variant="soft")),
        rx.table.cell(rx.text(t["date"], font_size="11px")),
        rx.table.cell(rx.text("\u20b9 ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#5C6475", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.badge(t["entity_name"], color_scheme="blue", size="1", variant="soft")),
        on_click=ICJEAddState.toggle_linked_txn(t["sr_number"]),
        cursor="pointer",
        bg=rx.cond(is_sel, "#F3F0FF", "white"),
        _hover={"bg": rx.cond(is_sel, "#F3F0FF", "#F8FAFC")},
    )


def _linked_filter_item_row(item: dict) -> rx.Component:
    return rx.hstack(
        rx.cond(item["selected"] == "yes", rx.icon("square-check", size=14, color="#4361EE"), rx.icon("square", size=14, color="#CBD5E1")),
        rx.text(item["value"], font_size="13px"),
        on_click=ICJEAddState.toggle_linked_filter_item(item["value"]),
        cursor="pointer", spacing="2", padding="4px 8px",
        _hover={"bg": "#F3F4F6"}, border_radius="4px", width="100%",
    )


def _col_header_linked(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    is_filtered = ICJEAddState.linked_filter_active_flags[col_index] == "active"
    has_sort = ICJEAddState.linked_sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(label, font_size="11px", font_weight="600", color=rx.cond(is_active, "#4361EE", "inherit")),
                rx.text(ICJEAddState.linked_sort_indicators[col_index], font_size="10px", color="#4361EE", font_weight="700"),
                spacing="1",
                on_click=ICJEAddState.toggle_linked_sort(col_key),
                cursor="pointer", _hover={"color": "#4361EE"},
            ),
            rx.icon_button(
                rx.icon("list-filter", size=10),
                on_click=ICJEAddState.open_linked_filter_modal(col_key),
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


def _linked_filter_modal() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ICJEAddState.linked_lm_title),
            rx.alert_dialog.description(rx.box(
                rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                rx.input(value=ICJEAddState.linked_lm_search, on_change=ICJEAddState.set_linked_lm_search, placeholder="Search values...", size="2", margin_bottom="8px", width="100%"),
                rx.hstack(
                    rx.button("Select All", on_click=ICJEAddState.select_all_linked_filter, variant="ghost", size="1", color_scheme="blue"),
                    rx.button("Clear", on_click=ICJEAddState.clear_all_linked_filter, variant="ghost", size="1"),
                    rx.spacer(),
                    rx.text(ICJEAddState.linked_lm_count, " selected", font_size="11px", color="#94A3B8"),
                    spacing="2", margin_bottom="4px",
                ),
                rx.box(
                    rx.foreach(ICJEAddState.linked_filter_modal_items, _linked_filter_item_row),
                    max_height="240px", overflow_y="auto", border="1px solid #E9ECF2", border_radius="6px", padding="4px",
                ),
            )),
            rx.hstack(
                rx.button("Clear Filter", on_click=ICJEAddState.clear_linked_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=ICJEAddState.close_linked_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=ICJEAddState.apply_linked_filter, color_scheme="blue", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=ICJEAddState.close_linked_filter_modal,
            max_width="420px",
        ),
        open=ICJEAddState.linked_lm_open,
        on_open_change=lambda v: ICJEAddState.close_linked_filter_modal(),
    )


def icje_add_page() -> rx.Component:
    return layout(rx.box(
        # Top bar
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("IC", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #7C3AED, #9E77ED)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("New Inter-Company JE", size="4"), rx.text("transaction_type: Inter-Company JE", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            rx.cond(ICJEAddState.save_message != "", rx.badge(ICJEAddState.save_message, color_scheme=rx.cond(ICJEAddState.save_message.contains("Error"), "red", "green"), size="2"), rx.fragment()),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),

        rx.box(
            # Header
            rx.box(
                rx.text("ICJE HEADER", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(
                    rx.box(rx.text("Date", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.input(value=ICJEAddState.je_date, on_change=ICJEAddState.set_je_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.hstack(rx.text("Primary Entity", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.select(ICJEAddState.entity_name_list, value=ICJEAddState.entity_name, placeholder="Select entity...", on_change=ICJEAddState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.hstack(rx.text("Period", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"), rx.select(ICJEAddState.periods, value=ICJEAddState.period, placeholder="Select period...", on_change=ICJEAddState.set_period, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.input(value=ICJEAddState.narration, on_change=ICJEAddState.set_narration, placeholder="Purpose of entry...", size="2", margin_top="4px", width="100%"), flex="2"),
                    spacing="4", width="100%",
                ),
                rx.hstack(
                    rx.box(rx.text("Document Number", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.input(value=ICJEAddState.document_number, on_change=ICJEAddState.set_document_number, placeholder="e.g. ICJE-DOC-001", size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Document Link", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.input(value=ICJEAddState.document_link, on_change=ICJEAddState.set_document_link, placeholder="URL or reference...", size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(
                        rx.hstack(rx.text("Cost Center", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"),
                        rx.button(ICJEAddState.cc_summary, on_click=ICJEAddState.open_cc_modal, variant=rx.cond(ICJEAddState.cc_is_valid, "solid", "outline"), color_scheme=rx.cond(ICJEAddState.cc_is_valid, "green", "gray"), size="2", margin_top="4px", width="100%"),
                        flex="1",
                    ),
                    rx.box(
                        rx.text("Linked Transaction", font_size="11px", font_weight="600", color="#5C6475", text_transform="uppercase"),
                        rx.button(
                            ICJEAddState.linked_summary,
                            on_click=ICJEAddState.open_linked_modal,
                            variant=rx.cond(ICJEAddState.has_linked, "solid", "outline"),
                            color_scheme=rx.cond(ICJEAddState.has_linked, "violet", "gray"),
                            size="2", margin_top="4px", width="100%",
                        ),
                        flex="1",
                    ),
                    spacing="4", width="100%", margin_top="16px",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px",
            ),

            # Line items
            rx.box(
                rx.hstack(
                    rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                    rx.button("+ Add Line", on_click=ICJEAddState.add_line, variant="ghost", color_scheme="blue", size="1"),
                    justify="between", padding="14px 24px", border_bottom="1px solid #E1E5EE",
                ),
                rx.box(
                    rx.table.root(
                        rx.table.header(rx.table.row(
                            rx.table.column_header_cell("#", width="40px", text_align="center"),
                            rx.table.column_header_cell("Subsidiary *", min_width="180px"),
                            rx.table.column_header_cell("GL Account *", min_width="180px"),
                            rx.table.column_header_cell("Name", min_width="160px"),
                            rx.table.column_header_cell("Debit (\u20b9)", min_width="120px", text_align="right"),
                            rx.table.column_header_cell("Credit (\u20b9)", min_width="120px", text_align="right"),
                            rx.table.column_header_cell("", width="40px"),
                        )),
                        rx.table.body(rx.foreach(ICJEAddState.lines, lambda item, idx: _line_row(item, idx))),
                        width="100%",
                    ),
                    overflow_x="auto", padding="0 24px 16px",
                ),
                # Totals
                rx.hstack(
                    rx.text("Total:", font_weight="700", font_size="13px"),
                    rx.spacer(),
                    rx.box(rx.text("Debit: \u20b9 ", ICJEAddState.total_debit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"), text_align="right", min_width="160px"),
                    rx.box(rx.text("Credit: \u20b9 ", ICJEAddState.total_credit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"), text_align="right", min_width="160px"),
                    rx.box(width="40px"),
                    padding="12px 24px", border_top="2px solid #E1E5EE", bg="#F8FAFC",
                ),
                # Entity-level balance breakdown
                rx.box(
                    rx.text("ENTITY-LEVEL BALANCE", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.foreach(ICJEAddState.entity_balances, _entity_balance_row),
                    padding="10px 24px", border_top="1px solid #E1E5EE",
                ),
                # Overall indicator
                rx.hstack(
                    rx.cond(ICJEAddState.all_entities_balanced, rx.badge(rx.icon("check", size=12), " All Entities Balanced", color_scheme="green", size="2"), rx.badge("Entity-level imbalance", color_scheme="red", size="2")),
                    rx.cond(ICJEAddState.unique_entity_count < 2, rx.badge(rx.icon("triangle-alert", size=12), " Min. 2 entities required", color_scheme="orange", size="2"), rx.fragment()),
                    rx.spacer(),
                    rx.text(ICJEAddState.amount_words, font_size="12px", color="#5C6475", font_style="italic"),
                    padding="8px 24px", border_top="1px solid #E1E5EE",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
            ),

            # Actions
            rx.hstack(
                rx.spacer(),
                rx.button("Save as Draft", on_click=ICJEAddState.save_draft, variant="outline", size="2", disabled=rx.cond(ICJEAddState.can_save, False, True)),
                rx.button("Save", on_click=ICJEAddState.save_final, size="2", color_scheme="blue", disabled=rx.cond(ICJEAddState.can_save, False, True)),
                spacing="3",
            ),
            max_width="1300px", margin="0 auto", padding="24px 28px 60px",
        ),

        # CC Modal
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Cost Center Allocation"),
                rx.alert_dialog.description(rx.box(
                    rx.table.root(
                        rx.table.header(rx.table.row(rx.table.column_header_cell("Cost Center"), rx.table.column_header_cell("%", width="100px", text_align="right"), rx.table.column_header_cell("", width="40px"))),
                        rx.table.body(rx.foreach(ICJEAddState.cc_allocs, lambda a, i: _cc_row(a, i))),
                        width="100%",
                    ),
                    rx.hstack(rx.button("+ Add Row", on_click=ICJEAddState.add_cc_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ", ICJEAddState.cc_total_pct, "%", font_weight="700", color=rx.cond(ICJEAddState.cc_is_valid, "#059669", "#DC2626"), font_family="'JetBrains Mono', monospace"), margin_top="12px"),
                )),
                rx.hstack(
                    rx.button("Cancel", on_click=ICJEAddState.close_cc_modal, variant="outline", size="2"),
                    rx.button("Save", on_click=ICJEAddState.close_cc_modal, size="2", color_scheme="green", disabled=rx.cond(ICJEAddState.cc_is_valid, False, True)),
                    spacing="3", justify="end", margin_top="16px",
                ),
            ),
            open=ICJEAddState.show_cc_modal,
            on_open_change=lambda v: ICJEAddState.close_cc_modal(),
        ),

        # Linked Transaction Modal
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Linked Transactions"),
                rx.alert_dialog.description(rx.box(
                    rx.text(ICJEAddState.linked_count, " transaction(s) selected", font_size="11px", color="#94A3B8", margin_bottom="4px"),
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("", width="30px"),
                                _col_header_linked("Sr No.", 0, "sr_number"),
                                _col_header_linked("Type", 1, "txn_type"),
                                _col_header_linked("Date", 2, "date"),
                                _col_header_linked("Amount", 3, "amount", text_align="right"),
                                _col_header_linked("Name", 4, "name"),
                                rx.table.column_header_cell("Entity"),
                            )),
                            rx.table.body(rx.foreach(ICJEAddState.filtered_linkable_txns, _linked_txn_row)),
                            width="100%",
                        ),
                        max_height="300px", overflow_y="auto",
                        border="1px solid #E9ECF2", border_radius="6px",
                    ),
                )),
                rx.hstack(
                    rx.button("Done", on_click=ICJEAddState.close_linked_modal, color_scheme="violet", size="2"),
                    spacing="3", justify="end", margin_top="16px",
                ),
                on_escape_key_down=ICJEAddState.close_linked_modal,
                max_width="700px",
            ),
            open=ICJEAddState.show_linked_modal,
            on_open_change=lambda v: ICJEAddState.close_linked_modal(),
        ),

        # Linked Filter Modal
        _linked_filter_modal(),

        min_height="100vh", bg="#F4F6F9", on_mount=ICJEAddState.load_data,
    ))
