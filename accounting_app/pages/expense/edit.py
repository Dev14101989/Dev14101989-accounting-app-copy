"""Expense Bill Edit — pre-populated, void, GL Impact, TCS, deductions w/ GL."""
import json
import reflex as rx
from datetime import date as date_type
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words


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
    linked_txn: str = ""
    currency: str = "INR"
    exchange_rate: str = "1"
    cgst_rate: str = ""
    sgst_rate: str = ""
    igst_rate: str = ""
    tds_section: str = ""
    tcs_rate: str = ""
    tcs_section: str = ""
    is_void: str = "No"
    void_comment: str = ""
    void_date: str = ""

    lines: list[dict] = []
    next_line_id: int = 100
    show_ded_modal: bool = False
    ded_line_id: int = 0
    ded_items: list[dict] = []
    show_gl_impact: bool = False
    cc_allocs: list[dict] = []
    show_cc_modal: bool = False
    save_message: str = ""
    is_saving: bool = False

    def _new_line(self, lid: int) -> dict:
        return {"id": lid, "gl_name": "", "base_amt": "", "tds_amt": "", "ded_json": "[]", "ded_total": "0", "has_ded": "no"}

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name, gl_subtype_1, terms, gst_number").order("name").execute()).data or []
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
        self.tcs_rate = str(first.get("tcs_rate", 0) or ""); self.tcs_section = first.get("tcs_section", "") or ""
        linked = first.get("linked_transaction_number"); self.linked_txn = linked[0] if linked and isinstance(linked, list) and linked else ""
        self.is_void = "Yes" if first.get("is_void") else "No"; self.void_comment = first.get("void_comment", "") or ""
        vd = first.get("void_date")
        if vd:
            vd_s = str(vd)
            if "-" in vd_s: vp = vd_s.split("-"); self.void_date = f"{vp[2]}/{vp[1]}/{vp[0]}"
            else: self.void_date = vd_s
        else: self.void_date = ""
        cc = first.get("cost_center_allocation")
        self.cc_allocs = [{"name": a.get("name",""), "pct": str(a.get("pct",""))} for a in cc] if cc and isinstance(cc, list) else [{"name": "", "pct": ""}]
        lid = 1; lines = []
        for r in rows:
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            if gl_name in gl_skip or gl_name == self.vendor_name: continue
            if float(r.get("debit", 0) or 0) <= 0: continue
            da = float(r.get("other_deduction", 0) or 0)
            lines.append({"id": lid, "gl_name": gl_name, "base_amt": str(r.get("amount_base_currency", "") or ""), "tds_amt": str(r.get("tds_amount", "") or ""), "ded_json": "[]", "ded_total": fmt_inr(da) if da else "0", "has_ded": "yes" if da else "no"})
            lid += 1
        if not lines: lines = [self._new_line(1)]; lid = 2
        self.lines = lines; self.next_line_id = lid; self.save_message = ""

    # Setters
    def set_exp_date(self, v: str): self.exp_date = v
    def set_entity_name(self, v: str): self.entity_name = v
    def set_period(self, v: str): self.period = v
    def set_narration(self, v: str): self.narration = v
    def set_document_number(self, v: str): self.document_number = v
    def set_document_link(self, v: str): self.document_link = v
    def set_vendor_name(self, v: str): self.vendor_name = v
    def set_linked_txn(self, v: str): self.linked_txn = v
    def set_currency(self, v: str):
        self.currency = v
        if v.upper() == "INR": self.exchange_rate = "1"
    def set_exchange_rate(self, v: str): self.exchange_rate = v
    def set_cgst_rate(self, v: str): self.cgst_rate = v
    def set_sgst_rate(self, v: str): self.sgst_rate = v
    def set_igst_rate(self, v: str): self.igst_rate = v
    def set_tds_section(self, v: str): self.tds_section = v
    def set_tcs_rate(self, v: str): self.tcs_rate = v
    def set_tcs_section(self, v: str): self.tcs_section = v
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
    def update_line_tds(self, lid: int, v: str): self.lines = [{**l, "tds_amt": v} if l["id"] == lid else l for l in self.lines]

    # Deduction modal with TCS auto-seed
    def open_ded_modal(self, line_id: int):
        self.ded_line_id = line_id
        for l in self.lines:
            if l["id"] == line_id:
                try: self.ded_items = json.loads(l.get("ded_json", "[]"))
                except: self.ded_items = []
                break
        if self.tcs_rate and self.tcs_section:
            has_tcs = any(d.get("locked") == "yes" and d.get("name") == "TCS" for d in self.ded_items)
            if not has_tcs:
                self.ded_items = [{"gl_name": "TCS Payable", "name": "TCS", "amount": "", "locked": "yes"}] + self.ded_items
        if not self.ded_items: self.ded_items = [{"gl_name": "", "name": "", "amount": "", "locked": "no"}]
        self.ded_items = [{**d, "locked": d.get("locked", "no")} for d in self.ded_items]
        self.show_ded_modal = True
    def close_ded_modal(self): self.show_ded_modal = False
    def save_ded_modal(self):
        total = 0.0; clean = []
        for d in self.ded_items:
            if d.get("name") or d.get("amount") or d.get("gl_name"):
                clean.append(d)
                try: total += float(d["amount"]) if d["amount"] else 0
                except: pass
        ded_json = json.dumps(clean) if clean else "[]"
        self.lines = [{**l, "ded_json": ded_json, "ded_total": fmt_inr(total) if total != 0 else "0", "has_ded": "yes" if total != 0 else "no"} if l["id"] == self.ded_line_id else l for l in self.lines]
        self.show_ded_modal = False
    def add_ded_row(self): self.ded_items = self.ded_items + [{"gl_name": "", "name": "", "amount": "", "locked": "no"}]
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

    # Computed (same formulas as Add)
    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]
    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def vendor_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts if g.get("gl_subtype_1") == "Creditor"]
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
    def _calc_line(self, l: dict) -> dict:
        try: base = float(l["base_amt"]) if l["base_amt"] else 0
        except: base = 0
        try: tds = float(l["tds_amt"]) if l["tds_amt"] else 0
        except: tds = 0
        try: ded = sum(float(d["amount"]) for d in json.loads(l.get("ded_json", "[]")) if d.get("amount"))
        except: ded = 0
        bi = base * self.rate; ga = bi * self.gst_pct / 100; gr = bi + ga; net = gr - tds - ded
        return {"basic_inr": bi, "gst_amt": ga, "gross": gr, "tds": tds, "ded": ded, "net": net, "base": base}
    def _collect_ded_by_gl(self) -> dict:
        by_gl: dict = {}
        for l in self.lines:
            try: deds = json.loads(l.get("ded_json", "[]"))
            except: deds = []
            for d in deds:
                try: amt = float(d["amount"]) if d.get("amount") else 0
                except: amt = 0
                if amt == 0: continue
                gl = d.get("gl_name", "") or "Other Deductions"
                by_gl[gl] = by_gl.get(gl, 0) + amt
        return by_gl
    @rx.var
    def line_calcs(self) -> list[dict]:
        return [{"basic_inr_fmt": fmt_inr(c["basic_inr"]) if c["basic_inr"] else "", "gst_fmt": fmt_inr(c["gst_amt"]) if c["gst_amt"] else "", "gross_fmt": fmt_inr(c["gross"]) if c["gross"] else "", "tds_fmt": fmt_inr(c["tds"]) if c["tds"] else "", "net_fmt": fmt_inr(c["net"]) if c["net"] else ""} for c in [self._calc_line(l) for l in self.lines]]
    @rx.var
    def totals(self) -> dict:
        basic = gst = gross = tds = ded = net = 0.0
        for l in self.lines:
            c = self._calc_line(l); basic += c["basic_inr"]; gst += c["gst_amt"]; gross += c["gross"]; tds += c["tds"]; ded += c["ded"]; net += c["net"]
        return {"basic": fmt_inr(basic), "gst": fmt_inr(gst), "gross": fmt_inr(gross), "tds": fmt_inr(tds), "ded": fmt_inr(ded), "net": fmt_inr(net), "net_raw": net}
    @rx.var
    def net_words(self) -> str: return num_to_words(self.totals["net_raw"])
    @rx.var
    def gl_impact_entries(self) -> list[dict]:
        if not self.vendor_name: return []
        entries = []; tb = tt = td = tn = 0.0
        cgst_r = float(self.cgst_rate) if self.cgst_rate else 0; sgst_r = float(self.sgst_rate) if self.sgst_rate else 0; igst_r = float(self.igst_rate) if self.igst_rate else 0
        for l in self.lines:
            c = self._calc_line(l)
            if c["base"] == 0: continue
            entries.append({"gl": l["gl_name"], "dr": fmt_inr(c["basic_inr"]), "cr": "", "is_dr": "yes"})
            tb += c["basic_inr"]; tt += c["tds"]; td += c["ded"]; tn += c["net"]
        tc = tb * cgst_r / 100; ts = tb * sgst_r / 100; ti = tb * igst_r / 100
        if tc > 0: entries.append({"gl": "GST Input CGST", "dr": fmt_inr(tc), "cr": "", "is_dr": "yes"})
        if ts > 0: entries.append({"gl": "GST Input SGST", "dr": fmt_inr(ts), "cr": "", "is_dr": "yes"})
        if ti > 0: entries.append({"gl": "GST Input IGST", "dr": fmt_inr(ti), "cr": "", "is_dr": "yes"})
        if tt > 0: entries.append({"gl": "TDS Payable" + (f" ({self.tds_section})" if self.tds_section else ""), "dr": "", "cr": fmt_inr(tt), "is_dr": "no"})
        ded_by_gl = self._collect_ded_by_gl()
        for gl_name, amt in ded_by_gl.items():
            if amt > 0: entries.append({"gl": gl_name, "dr": "", "cr": fmt_inr(amt), "is_dr": "no"})
            elif amt < 0: entries.append({"gl": gl_name, "dr": fmt_inr(abs(amt)), "cr": "", "is_dr": "yes"})
        entries.append({"gl": self.vendor_name + " (Creditor)", "dr": "", "cr": fmt_inr(tn), "is_dr": "no"})
        return entries
    @rx.var
    def gl_impact_total_dr(self) -> str:
        tb = td = 0.0
        cgst_r = float(self.cgst_rate) if self.cgst_rate else 0; sgst_r = float(self.sgst_rate) if self.sgst_rate else 0; igst_r = float(self.igst_rate) if self.igst_rate else 0
        for l in self.lines:
            c = self._calc_line(l); tb += c["basic_inr"]; td += c["ded"]
        return fmt_inr(tb + tb * (cgst_r + sgst_r + igst_r) / 100 + (abs(td) if td < 0 else 0))
    @rx.var
    def gl_impact_total_cr(self) -> str:
        tt = td = tn = 0.0
        for l in self.lines:
            c = self._calc_line(l); tt += c["tds"]; td += c["ded"]; tn += c["net"]
        return fmt_inr(tn + tt + (td if td > 0 else 0))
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
    def cc_summary(self) -> str: return f"{len(self.cc_allocs)} center(s) · 100%" if self.cc_is_valid else "Set allocation..."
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

        cc_json = None; cc_flat = {}
        if self.cc_is_valid:
            cc_json = []
            for i, a in enumerate(self.cc_allocs):
                cc_id = next((c["id"] for c in self.cost_centers if c["name"] == a["name"]), None)
                cc_json.append({"id": cc_id, "name": a["name"], "pct": float(a["pct"])})
                if i < 23: cc_flat[f"cs_{i+1}_pct"] = float(a["pct"])
        linked = [self.linked_txn.strip()] if self.linked_txn.strip() else None
        r = self.rate; cgst_r = float(self.cgst_rate) if self.cgst_rate else 0; sgst_r = float(self.sgst_rate) if self.sgst_rate else 0; igst_r = float(self.igst_rate) if self.igst_rate else 0
        tcs_r = float(self.tcs_rate) if self.tcs_rate else 0

        shared = {"sr_number": self.sr_number, "transaction_type": "Expense Bill", "date": db_date, "entity_id": entity_id, "period": self.period, "narration": self.narration or None, "document_number": self.document_number or None, "document_link": self.document_link or None, "is_draft": as_draft, "currency": self.currency, "exchange_rate": r, "cgst_rate": cgst_r, "sgst_rate": sgst_r, "igst_rate": igst_r, "tds_section": self.tds_section or None, "tcs_rate": tcs_r, "tcs_section": self.tcs_section or None, "linked_transaction_number": linked, "is_void": self.is_void == "Yes", "void_comment": self.void_comment or None, "void_date": db_void_date, "cost_center_allocation": cc_json, **cc_flat}

        try: client.table("transactions_data").delete().eq("sr_number", self.sr_number).eq("transaction_type", "Expense Bill").execute()
        except Exception as e: self.save_message = f"Error: {str(e)[:80]}"; self.is_saving = False; return

        rows = []; tb = tt = td = tn = 0.0
        for l in self.lines:
            c = self._calc_line(l)
            if c["base"] == 0: continue
            gl_id = self._find_gl_id(l["gl_name"])
            if not gl_id: continue
            rows.append({**shared, "gl_id": gl_id, "name": self.vendor_name, "debit": c["basic_inr"], "credit": 0, "amount_base_currency": c["base"], "basic_amount_inr": c["basic_inr"], "cgst_amount": c["basic_inr"] * cgst_r / 100, "sgst_amount": c["basic_inr"] * sgst_r / 100, "igst_amount": c["basic_inr"] * igst_r / 100, "gst_amount": c["gst_amt"], "gross_amount": c["gross"], "tds_amount": c["tds"], "other_deduction": c["ded"], "net_amount": c["net"]})
            tb += c["basic_inr"]; tt += c["tds"]; td += c["ded"]; tn += c["net"]
        if not rows: self.save_message = "Error: No valid lines"; self.is_saving = False; return

        tc = tb * cgst_r / 100; ts = tb * sgst_r / 100; ti = tb * igst_r / 100
        if tc > 0 and cgst_gl_id: rows.append({**shared, "gl_id": cgst_gl_id, "name": "GST Input CGST", "debit": round(tc, 2), "credit": 0})
        if ts > 0 and sgst_gl_id: rows.append({**shared, "gl_id": sgst_gl_id, "name": "GST Input SGST", "debit": round(ts, 2), "credit": 0})
        if ti > 0 and igst_gl_id: rows.append({**shared, "gl_id": igst_gl_id, "name": "GST Input IGST", "debit": round(ti, 2), "credit": 0})
        if tt > 0 and tds_gl_id: rows.append({**shared, "gl_id": tds_gl_id, "name": "TDS Payable", "debit": 0, "credit": round(tt, 2)})
        rows.append({**shared, "gl_id": vendor_gl_id, "name": self.vendor_name, "debit": 0, "credit": round(tn, 2)})
        ded_by_gl = self._collect_ded_by_gl()
        for ded_gl_name, ded_amt in ded_by_gl.items():
            if ded_amt == 0: continue
            dg = self._find_gl_id(ded_gl_name)
            if not dg: self.save_message = f"Error: Deduction GL '{ded_gl_name}' not found"; self.is_saving = False; return
            if ded_amt > 0: rows.append({**shared, "gl_id": dg, "name": ded_gl_name, "debit": 0, "credit": round(ded_amt, 2)})
            else: rows.append({**shared, "gl_id": dg, "name": ded_gl_name, "debit": round(abs(ded_amt), 2), "credit": 0})

        try:
            client.table("transactions_data").insert(rows).execute()
            draft = " (Draft)" if as_draft else ""; void = " [VOID]" if self.is_void == "Yes" else ""
            self.save_message = f"Updated {self.sr_number}{draft}{void} — {len(rows)} entries"
        except Exception as e: self.save_message = f"Error: {str(e)[:120]}"
        self.is_saving = False

    def save_final(self): self.save_exp(False)
    def save_draft(self): self.save_exp(True)


# Render
def _edit_line_row(item: dict, calc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center", width="36px"),
        rx.table.cell(rx.select(ExpEditState.gl_name_list, value=item["gl_name"], placeholder="Select GL...", on_change=lambda v: ExpEditState.update_line_gl(item["id"], v), size="2", width="100%"), min_width="160px"),
        rx.table.cell(rx.input(value=item["base_amt"], placeholder="0.00", on_change=lambda v: ExpEditState.update_line_base(item["id"], v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="100px"),
        rx.table.cell(rx.text(calc["basic_inr_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", color="#6B7280"), text_align="right", min_width="100px"),
        rx.table.cell(rx.text(calc["gst_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", color="#6B7280"), text_align="right", min_width="90px"),
        rx.table.cell(rx.text(calc["gross_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), text_align="right", min_width="100px"),
        rx.table.cell(rx.input(value=item["tds_amt"], placeholder="0.00", on_change=lambda v: ExpEditState.update_line_tds(item["id"], v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="90px"),
        rx.table.cell(rx.button(rx.cond(item["has_ded"] == "yes", rx.text("₹ ", item["ded_total"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("Set...", font_size="12px", color="#9CA3AF")), on_click=ExpEditState.open_ded_modal(item["id"]), variant=rx.cond(item["has_ded"] == "yes", "soft", "outline"), color_scheme=rx.cond(item["has_ded"] == "yes", "blue", "gray"), size="1"), text_align="center", min_width="90px"),
        rx.table.cell(rx.text(calc["net_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#E5484D"), text_align="right", min_width="110px"),
        rx.table.cell(rx.cond(ExpEditState.line_count > 1, rx.icon_button(rx.icon("x", size=14), on_click=ExpEditState.remove_line(item["id"]), variant="ghost", color_scheme="red", size="1"), rx.fragment()), width="36px", text_align="center"),
    )

def _edit_ded_row(d: dict, index: int) -> rx.Component:
    is_locked = d["locked"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.cond(is_locked, rx.text(d["gl_name"], font_size="12px", font_weight="600", color="#B45309"), rx.select(ExpEditState.gl_name_list, value=d["gl_name"], placeholder="Select GL...", on_change=lambda v: ExpEditState.update_ded_gl(index, v), size="2", width="100%"))),
        rx.table.cell(rx.cond(is_locked, rx.text(d["name"], font_size="12px", font_weight="600", color="#B45309"), rx.input(value=d["name"], placeholder="e.g. Discount", on_change=lambda v: ExpEditState.update_ded_name(index, v), size="2"))),
        rx.table.cell(rx.input(value=d["amount"], placeholder="0.00", on_change=lambda v: ExpEditState.update_ded_amount(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="120px"),
        rx.table.cell(rx.cond(is_locked, rx.fragment(), rx.icon_button(rx.icon("x", size=14), on_click=ExpEditState.remove_ded_row(index), variant="ghost", color_scheme="red", size="1")), width="40px", text_align="center"),
        bg=rx.cond(is_locked, "#FFF8E1", "white"),
    )

def _edit_gl_row(entry: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(entry["gl"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.cond(entry["is_dr"] == "yes", rx.text("₹ ", entry["dr"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("—", color="#D1D5DB")), text_align="right"),
        rx.table.cell(rx.cond(entry["is_dr"] == "no", rx.text("₹ ", entry["cr"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("—", color="#D1D5DB")), text_align="right"),
    )

def _edit_cc_row(alloc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(ExpEditState.cc_name_list, value=alloc["name"], placeholder="Select...", on_change=lambda v: ExpEditState.update_cc_name(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=alloc["pct"], placeholder="0", on_change=lambda v: ExpEditState.update_cc_pct(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=ExpEditState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px", text_align="center"),
    )


def exp_edit_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(rx.hstack(rx.link(rx.icon_button(rx.icon("arrow-left", size=16), variant="ghost", size="1"), href="/expense/list"), rx.box(rx.text("EB", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg=rx.cond(ExpEditState.void_active, "#E5484D", "linear-gradient(135deg, #E5484D, #F76B15)"), display="flex", align_items="center", justify_content="center"), rx.box(rx.hstack(rx.heading("Edit Expense Bill", size="4"), rx.cond(ExpEditState.void_active, rx.badge("VOID", color_scheme="red", size="2"), rx.fragment()), spacing="2"), rx.text(ExpEditState.sr_number, font_size="11px", color="#9CA3AF", font_family="'JetBrains Mono', monospace")), spacing="3"), rx.cond(ExpEditState.save_message != "", rx.badge(ExpEditState.save_message, color_scheme=rx.cond(ExpEditState.save_message.contains("Error"), "red", "green"), size="2"), rx.fragment()), justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100"),
        rx.box(
            # Header
            rx.box(rx.text("EXPENSE BILL HEADER", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(rx.box(rx.hstack(rx.text("Date", font_size="11px", font_weight="600", color="#6B7280"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.input(value=ExpEditState.exp_date, on_change=ExpEditState.set_exp_date, size="2", margin_top="4px"), flex="1"), rx.box(rx.hstack(rx.text("Entity", font_size="11px", font_weight="600", color="#6B7280"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.select(ExpEditState.entity_name_list, value=ExpEditState.entity_name, on_change=ExpEditState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.hstack(rx.text("Vendor", font_size="11px", font_weight="600", color="#6B7280"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.select(ExpEditState.vendor_name_list, value=ExpEditState.vendor_name, on_change=ExpEditState.set_vendor_name, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.hstack(rx.text("Period", font_size="11px", font_weight="600", color="#6B7280"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.select(ExpEditState.periods, value=ExpEditState.period, on_change=ExpEditState.set_period, size="2", margin_top="4px", width="100%"), flex="1"), spacing="4", width="100%"),
                rx.hstack(rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.narration, on_change=ExpEditState.set_narration, size="2", margin_top="4px"), flex="1.5"), rx.box(rx.text("Doc Number", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.document_number, on_change=ExpEditState.set_document_number, size="2", margin_top="4px"), flex="1"), rx.box(rx.text("Doc Link", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.document_link, on_change=ExpEditState.set_document_link, size="2", margin_top="4px"), flex="1"), rx.box(rx.text("Terms", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.vendor_terms, size="2", margin_top="4px", disabled=True), flex="0.7"), spacing="4", width="100%", margin_top="12px"),
                rx.hstack(rx.box(rx.text("GST No", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.vendor_gst, size="2", margin_top="4px", disabled=True), flex="1"), rx.box(rx.text("Currency", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.currency, on_change=ExpEditState.set_currency, size="2", margin_top="4px"), flex="0.7"), rx.box(rx.text("Ex Rate", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.exchange_rate, on_change=ExpEditState.set_exchange_rate, size="2", margin_top="4px"), flex="0.7"), rx.box(rx.text("CGST %", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.cgst_rate, on_change=ExpEditState.set_cgst_rate, size="2", margin_top="4px"), flex="0.7"), rx.box(rx.text("SGST %", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.sgst_rate, on_change=ExpEditState.set_sgst_rate, size="2", margin_top="4px"), flex="0.7"), rx.box(rx.text("IGST %", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.igst_rate, on_change=ExpEditState.set_igst_rate, size="2", margin_top="4px"), flex="0.7"), spacing="4", width="100%", margin_top="12px"),
                rx.hstack(rx.box(rx.text("TDS Section", font_size="11px", font_weight="600", color="#6B7280"), rx.select(ExpEditState.tds_section_list, value=ExpEditState.tds_section, on_change=ExpEditState.set_tds_section, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.text("TCS Rate (%)", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.tcs_rate, on_change=ExpEditState.set_tcs_rate, type="number", size="2", margin_top="4px"), flex="0.7"), rx.box(rx.text("TCS Section", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.tcs_section, on_change=ExpEditState.set_tcs_section, size="2", margin_top="4px"), flex="0.7"), rx.box(rx.text("Linked Txn", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.linked_txn, on_change=ExpEditState.set_linked_txn, size="2", margin_top="4px"), flex="1"), spacing="4", width="100%", margin_top="12px"),
                rx.hstack(rx.box(rx.hstack(rx.text("Cost Center", font_size="11px", font_weight="600", color="#6B7280"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.button(ExpEditState.cc_summary, on_click=ExpEditState.open_cc_modal, variant=rx.cond(ExpEditState.cc_is_valid, "solid", "outline"), color_scheme=rx.cond(ExpEditState.cc_is_valid, "green", "gray"), size="2", margin_top="4px", width="100%"), flex="1"), rx.box(flex="3"), spacing="4", width="100%", margin_top="12px"),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px",
            ),
            # Void
            rx.box(rx.text("VOID INFORMATION", font_size="11px", font_weight="700", color=rx.cond(ExpEditState.void_active, "#E5484D", "#6B7280"), letter_spacing="0.08em", margin_bottom="16px"), rx.hstack(rx.box(rx.text("Is Void?", font_size="11px", font_weight="600", color="#6B7280"), rx.select(["No", "Yes"], value=ExpEditState.is_void, on_change=ExpEditState.set_is_void, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.text("Void Comment", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.void_comment, on_change=ExpEditState.set_void_comment, placeholder=rx.cond(ExpEditState.void_active, "Reason...", "N/A"), size="2", margin_top="4px", disabled=rx.cond(ExpEditState.void_active, False, True)), flex="1.5"), rx.box(rx.text("Void Date", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=ExpEditState.void_date, size="2", margin_top="4px", disabled=True), flex="1"), spacing="4", width="100%"), bg=rx.cond(ExpEditState.void_active, "#FFF8F8", "white"), border_radius="10px", border=rx.cond(ExpEditState.void_active, "1px solid #FECDD3", "1px solid #E2E5EB"), padding="20px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px"),
            # Lines
            rx.box(rx.hstack(rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em"), rx.button("+ Add Line", on_click=ExpEditState.add_line, variant="ghost", color_scheme="blue", size="1"), justify="between", padding="14px 24px", border_bottom="1px solid #E2E5EB"), rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("#", width="36px", text_align="center"), rx.table.column_header_cell("GL Account", min_width="160px"), rx.table.column_header_cell("Amt (Base)", min_width="100px", text_align="right"), rx.table.column_header_cell("Basic INR", min_width="100px", text_align="right"), rx.table.column_header_cell("GST Amt", min_width="90px", text_align="right"), rx.table.column_header_cell("Gross", min_width="100px", text_align="right"), rx.table.column_header_cell("TDS Amt", min_width="90px", text_align="right"), rx.table.column_header_cell("Other Ded.", min_width="90px", text_align="center"), rx.table.column_header_cell("Net Amt", min_width="110px", text_align="right"), rx.table.column_header_cell("", width="36px"))), rx.table.body(rx.foreach(ExpEditState.lines, lambda item, idx: _edit_line_row(item, ExpEditState.line_calcs[idx], idx))), width="100%"), overflow_x="auto", padding="0 24px 16px"), bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px", overflow="hidden"),
            # Summary
            rx.box(rx.hstack(rx.text("Basic: ₹ ", ExpEditState.totals["basic"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("GST: ₹ ", ExpEditState.totals["gst"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("Gross: ₹ ", ExpEditState.totals["gross"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("TDS: ₹ ", ExpEditState.totals["tds"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("Ded: ₹ ", ExpEditState.totals["ded"], font_size="12px", font_family="'JetBrains Mono', monospace"), rx.text("Net: ₹ ", ExpEditState.totals["net"], font_size="14px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#E5484D"), spacing="4"), rx.text("Net in words: ", ExpEditState.net_words, font_size="12px", color="#6B7280", font_style="italic", margin_top="8px"), bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="16px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px"),
            # Actions
            rx.hstack(rx.link(rx.button("Back to List", variant="outline", size="2"), href="/expense/list"), rx.button(rx.icon("eye", size=14), " GL Impact", on_click=ExpEditState.open_gl_impact, variant="outline", size="2"), rx.spacer(), rx.button("Save as Draft", on_click=ExpEditState.save_draft, variant="outline", size="2", disabled=rx.cond(ExpEditState.can_save, False, True)), rx.button("Save", on_click=ExpEditState.save_final, size="2", color_scheme="red", disabled=rx.cond(ExpEditState.can_save, False, True)), spacing="3"),
            max_width="1400px", margin="0 auto", padding="24px 28px 60px",
        ),
        # Modals
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("Other Deductions"), rx.alert_dialog.description(rx.box(rx.text("Positive = deducted. Negative = added.", font_size="11px", color="#9CA3AF", margin_bottom="12px"), rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Description"), rx.table.column_header_cell("Amount (₹)", width="120px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(ExpEditState.ded_items, lambda d, idx: _edit_ded_row(d, idx))), width="100%"), rx.hstack(rx.button("+ Add Row", on_click=ExpEditState.add_ded_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ₹ ", ExpEditState.ded_modal_total_fmt, font_weight="700", font_family="'JetBrains Mono', monospace"), margin_top="12px"))), rx.hstack(rx.button("Cancel", on_click=ExpEditState.close_ded_modal, variant="outline", size="2"), rx.button("Save", on_click=ExpEditState.save_ded_modal, size="2", color_scheme="blue"), spacing="3", justify="end", margin_top="16px"), max_width="600px"), open=ExpEditState.show_ded_modal, on_open_change=lambda v: ExpEditState.close_ded_modal()),
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("GL Impact Preview"), rx.alert_dialog.description(rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Debit (₹)", text_align="right", width="140px"), rx.table.column_header_cell("Credit (₹)", text_align="right", width="140px"))), rx.table.body(rx.foreach(ExpEditState.gl_impact_entries, lambda e, idx: _edit_gl_row(e, idx))), width="100%"), rx.hstack(rx.text("Total", font_weight="700"), rx.spacer(), rx.text("₹ ", ExpEditState.gl_impact_total_dr, font_weight="700", font_family="'JetBrains Mono', monospace"), rx.text("₹ ", ExpEditState.gl_impact_total_cr, font_weight="700", font_family="'JetBrains Mono', monospace"), spacing="4", padding="10px 0", border_top="2px solid #E2E5EB", margin_top="8px"))), rx.hstack(rx.button("Close", on_click=ExpEditState.close_gl_impact, variant="outline", size="2"), justify="end", margin_top="16px"), max_width="620px"), open=ExpEditState.show_gl_impact, on_open_change=lambda v: ExpEditState.close_gl_impact()),
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("Cost Center Allocation"), rx.alert_dialog.description(rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("Cost Center"), rx.table.column_header_cell("%", width="100px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(ExpEditState.cc_allocs, lambda a, i: _edit_cc_row(a, i))), width="100%"), rx.hstack(rx.button("+ Add Row", on_click=ExpEditState.add_cc_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ", ExpEditState.cc_total_pct, "%", font_weight="700", color=rx.cond(ExpEditState.cc_is_valid, "#30A46C", "#E5484D"), font_family="'JetBrains Mono', monospace"), margin_top="12px"))), rx.hstack(rx.button("Cancel", on_click=ExpEditState.close_cc_modal, variant="outline", size="2"), rx.button("Save", on_click=ExpEditState.close_cc_modal, size="2", color_scheme="green", disabled=rx.cond(ExpEditState.cc_is_valid, False, True)), spacing="3", justify="end", margin_top="16px")), open=ExpEditState.show_cc_modal, on_open_change=lambda v: ExpEditState.close_cc_modal()),
        min_height="100vh", bg="#F7F8FA", on_mount=ExpEditState.load_data,
    ))
