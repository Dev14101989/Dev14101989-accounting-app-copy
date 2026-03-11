"""Bank Clear — GL split popup, CC, send to Approve."""
import json
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class BankClearState(rx.State):
    items: list[dict] = []
    gl_accounts: list[dict] = []
    cost_centers: list[dict] = []
    periods: list[str] = []
    entities: list[dict] = []
    message: str = ""

    # GL split popup
    show_gl_modal: bool = False
    gl_modal_item_id: int = 0
    gl_modal_bank_amt: float = 0.0
    gl_lines: list[dict] = []

    # CC modal
    show_cc_modal: bool = False
    cc_item_id: int = 0
    cc_allocs: list[dict] = []

    def load_data(self):
        client = get_client()
        if not client: return
        self.gl_accounts = (client.table("gl").select("id, name").order("name").execute()).data or []
        self.cost_centers = (client.table("cost_center").select("id, name").order("name").execute()).data or []
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        self._load_pending()

    def _fmt_date(self, raw) -> str:
        if not raw: return ""
        s = str(raw)
        if "-" in s and len(s) >= 10: p = s[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return s

    def _load_pending(self):
        client = get_client()
        if not client: return
        res = client.table("bank_statement_import").select("*, entity:entity_id(name), bank_gl:bank_gl_id(name)").eq("status", "Pending").order("id").execute()
        items = []
        for r in (res.data or []):
            ent = r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else ""
            bank = r["bank_gl"]["name"] if r.get("bank_gl") and isinstance(r["bank_gl"], dict) else ""
            sw = r.get("sw_data") or {}
            items.append({
                "id": r["id"], "txn_ref": r.get("txn_ref", "") or "",
                "date": self._fmt_date(r.get("txn_date")),
                "entity_name": ent, "bank_name": bank, "bank_gl_id": str(r.get("bank_gl_id", "")),
                "narration": r.get("narration", "") or "",
                "amount": float(r.get("amount", 0)),
                "amount_str": str(r.get("amount", 0)),
                "amount_fmt": fmt_inr(float(r.get("amount", 0))),
                "selected": "no",
                "sw_date": sw.get("txn_date", ""),
                "sw_period": sw.get("period", ""),
                "sw_doc_link": sw.get("doc_link", ""),
                "sw_narration": sw.get("narration", ""),
                "sw_gl_json": json.dumps(sw.get("gl_lines", [])),
                "sw_gl_summary": f"{len(sw.get('gl_lines', []))} GL" if sw.get("gl_lines") else "Set GL...",
                "sw_cc_json": json.dumps(sw.get("cc_allocs", [])),
                "sw_cc_summary": f"{len(sw.get('cc_allocs', []))} CC" if sw.get("cc_allocs") else "Set CC...",
            })
        self.items = items

    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]
    @rx.var
    def cc_name_list(self) -> list[str]: return [c["name"] for c in self.cost_centers]
    @rx.var
    def item_count(self) -> int: return len(self.items)
    @rx.var
    def selected_count(self) -> int: return len([i for i in self.items if i["selected"] == "yes"])

    def toggle_select(self, item_id: int):
        self.items = [{**i, "selected": "yes" if i["selected"] == "no" else "no"} if i["id"] == item_id else i for i in self.items]

    def update_sw(self, item_id: int, field: str, val: str):
        self.items = [{**i, field: val} if i["id"] == item_id else i for i in self.items]

    # ── GL split popup ──
    def open_gl_modal(self, item_id: int):
        self.gl_modal_item_id = item_id
        for i in self.items:
            if i["id"] == item_id:
                self.gl_modal_bank_amt = i["amount"]
                try: self.gl_lines = json.loads(i.get("sw_gl_json", "[]"))
                except: self.gl_lines = []
                break
        if not self.gl_lines: self.gl_lines = [{"gl_name": "", "amount": ""}]
        self.show_gl_modal = True

    def close_gl_modal(self): self.show_gl_modal = False

    def save_gl_modal(self):
        clean = [l for l in self.gl_lines if l.get("gl_name") and l.get("amount")]
        gl_json = json.dumps(clean) if clean else "[]"
        summary = f"{len(clean)} GL" if clean else "Set GL..."
        self.items = [{**i, "sw_gl_json": gl_json, "sw_gl_summary": summary} if i["id"] == self.gl_modal_item_id else i for i in self.items]
        self.show_gl_modal = False

    def add_gl_line(self): self.gl_lines = self.gl_lines + [{"gl_name": "", "amount": ""}]
    def remove_gl_line(self, idx: int):
        if len(self.gl_lines) > 1: self.gl_lines = [l for i, l in enumerate(self.gl_lines) if i != idx]
    def update_gl_line_name(self, idx: int, v: str): self.gl_lines = [{**l, "gl_name": v} if i == idx else l for i, l in enumerate(self.gl_lines)]
    def update_gl_line_amt(self, idx: int, v: str): self.gl_lines = [{**l, "amount": v} if i == idx else l for i, l in enumerate(self.gl_lines)]

    @rx.var
    def gl_modal_total(self) -> float:
        t = 0.0
        for l in self.gl_lines:
            try: t += float(l["amount"]) if l["amount"] else 0
            except: pass
        return t

    @rx.var
    def gl_modal_total_fmt(self) -> str: return fmt_inr(self.gl_modal_total)

    @rx.var
    def gl_modal_bank_amt_fmt(self) -> str: return fmt_inr(self.gl_modal_bank_amt)

    @rx.var
    def gl_modal_is_matched(self) -> bool:
        return abs(self.gl_modal_total + self.gl_modal_bank_amt) < 0.01

    @rx.var
    def gl_modal_remaining_fmt(self) -> str:
        return fmt_inr(-(self.gl_modal_bank_amt + self.gl_modal_total))

    # ── CC modal ──
    def open_cc(self, item_id: int):
        self.cc_item_id = item_id
        for i in self.items:
            if i["id"] == item_id:
                try: self.cc_allocs = json.loads(i.get("sw_cc_json", "[]"))
                except: self.cc_allocs = []
                break
        if not self.cc_allocs: self.cc_allocs = [{"name": "", "pct": ""}]
        self.show_cc_modal = True
    def close_cc(self): self.show_cc_modal = False
    def save_cc(self):
        clean = [a for a in self.cc_allocs if a.get("name") and a.get("pct")]
        cc_json = json.dumps(clean) if clean else "[]"
        summary = f"{len(clean)} CC" if clean else "Set CC..."
        self.items = [{**i, "sw_cc_json": cc_json, "sw_cc_summary": summary} if i["id"] == self.cc_item_id else i for i in self.items]
        self.show_cc_modal = False
    def add_cc_row(self): self.cc_allocs = self.cc_allocs + [{"name": "", "pct": ""}]
    def remove_cc_row(self, idx: int): self.cc_allocs = [a for i, a in enumerate(self.cc_allocs) if i != idx]
    def update_cc_name(self, idx: int, v: str): self.cc_allocs = [{**a, "name": v} if i == idx else a for i, a in enumerate(self.cc_allocs)]
    def update_cc_pct(self, idx: int, v: str): self.cc_allocs = [{**a, "pct": v} if i == idx else a for i, a in enumerate(self.cc_allocs)]
    @rx.var
    def cc_total(self) -> float:
        t = 0.0
        for a in self.cc_allocs:
            try: t += float(a["pct"]) if a["pct"] else 0
            except: pass
        return t

    # ── Send to Approve ──
    def send_to_approve(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item: return
        try: gl_lines = json.loads(item.get("sw_gl_json", "[]"))
        except: gl_lines = []
        if not gl_lines or not item["sw_period"]:
            self.message = "Set GL lines and Period before clearing"; return

        # Validate total
        gl_total = sum(float(l["amount"]) for l in gl_lines if l.get("amount"))
        if abs(gl_total + item["amount"]) > 0.01:
            self.message = "GL total doesn't balance with bank amount"; return

        client = get_client()
        if not client: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == item["entity_name"]), None)
        bank_gl_id = int(item["bank_gl_id"]) if item.get("bank_gl_id") else None
        if not entity_id or not bank_gl_id: self.message = "Error: Invalid entity/bank"; return

        try:
            sw_date = item["sw_date"] or item["date"]
            parts = sw_date.split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"; month = parts[1]; year = parts[2]
        except: self.message = "Error: Invalid date"; return

        amt = item["amount"]
        txn_type = "Bank Receipt" if amt >= 0 else "Bank Payment"
        prefix = "BR" if amt >= 0 else "BP"
        abs_amt = abs(amt)

        eid = f"{entity_id:02d}"
        sr_prefix = f"{prefix}-{eid}-{year}{month}"
        res = client.table("transactions_data").select("sr_number").like("sr_number", f"{sr_prefix}%").order("sr_number", desc=True).limit(1).execute()
        seq = int(res.data[0]["sr_number"][-3:]) + 1 if res.data else 1
        sr_number = f"{sr_prefix}{seq:03d}"

        try: cc_allocs = json.loads(item.get("sw_cc_json", "[]"))
        except: cc_allocs = None
        cc_json = cc_allocs if cc_allocs else None
        cc_flat = {}
        if cc_allocs:
            for idx, a in enumerate(cc_allocs):
                if idx < 23: cc_flat[f"cs_{idx+1}_pct"] = float(a.get("pct", 0))

        shared = {
            "sr_number": sr_number, "transaction_type": txn_type,
            "date": db_date, "entity_id": entity_id, "period": item["sw_period"],
            "narration": item["sw_narration"] or item["narration"] or None,
            "document_link": item["sw_doc_link"] or None,
            "bank_txn_ref": item["txn_ref"], "bank_source": "Statement", "bank_status": "Cleared",
            "cost_center_allocation": cc_json, **cc_flat,
        }

        rows = []
        # Bank GL entry
        if amt >= 0:
            rows.append({**shared, "gl_id": bank_gl_id, "name": item["bank_name"], "debit": abs_amt, "credit": 0})
        else:
            rows.append({**shared, "gl_id": bank_gl_id, "name": item["bank_name"], "debit": 0, "credit": abs_amt})

        # Counter GL entries from popup (positive = debit, negative = credit)
        for gl_line in gl_lines:
            if not gl_line.get("gl_name") or not gl_line.get("amount"): continue
            gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == gl_line["gl_name"]), None)
            if not gl_id: self.message = f"Error: GL '{gl_line['gl_name']}' not found"; return
            line_amt = float(gl_line["amount"])
            if line_amt > 0:
                rows.append({**shared, "gl_id": gl_id, "name": gl_line["gl_name"], "debit": round(line_amt, 2), "credit": 0})
            elif line_amt < 0:
                rows.append({**shared, "gl_id": gl_id, "name": gl_line["gl_name"], "debit": 0, "credit": round(abs(line_amt), 2)})

        try:
            client.table("transactions_data").insert(rows).execute()
            sw_data = {"txn_date": item["sw_date"], "gl_lines": gl_lines, "period": item["sw_period"], "cc_allocs": cc_allocs, "doc_link": item["sw_doc_link"], "narration": item["sw_narration"]}
            client.table("bank_statement_import").update({"status": "Sent", "sw_data": sw_data}).eq("id", item_id).execute()
            self.items = [i for i in self.items if i["id"] != item_id]
            self.message = f"{sr_number} sent to Approve"
        except Exception as e:
            self.message = f"Error: {str(e)[:100]}"

    def bulk_send(self):
        selected = [i for i in self.items if i["selected"] == "yes"]
        for item in selected: self.send_to_approve(item["id"])

    def exclude_item(self, item_id: int):
        client = get_client()
        if not client: return
        try:
            client.table("bank_statement_import").update({"status": "Excluded"}).eq("id", item_id).execute()
            self.items = [i for i in self.items if i["id"] != item_id]
            self.message = "Excluded"
        except Exception as e: self.message = f"Error: {str(e)[:80]}"


# ── Render ──
def _gl_line_row(l: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(BankClearState.gl_name_list, value=l["gl_name"], placeholder="Select GL...", on_change=lambda v: BankClearState.update_gl_line_name(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=l["amount"], placeholder="0.00", on_change=lambda v: BankClearState.update_gl_line_amt(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="140px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=BankClearState.remove_gl_line(index), variant="ghost", color_scheme="red", size="1"), width="40px"),
    )

def _cc_row(a: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(BankClearState.cc_name_list, value=a["name"], placeholder="Select...", on_change=lambda v: BankClearState.update_cc_name(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=a["pct"], placeholder="0", on_change=lambda v: BankClearState.update_cc_pct(index, v), type="number", size="2", style={"text_align": "right"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=BankClearState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px"),
    )

def _clear_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=item["selected"] == "yes", on_change=lambda v: BankClearState.toggle_select(item["id"])), text_align="center", width="35px"),
        rx.table.cell(rx.text(item["txn_ref"], font_size="10px", font_family="'JetBrains Mono', monospace")),
        rx.table.cell(rx.text(item["date"], font_size="10px")),
        rx.table.cell(rx.text(item["entity_name"], font_size="10px", font_weight="500")),
        rx.table.cell(rx.text(item["bank_name"], font_size="10px", color="#6B7280")),
        rx.table.cell(rx.text(item["narration"], font_size="10px", color="#6B7280", max_width="140px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.text("₹ ", item["amount_fmt"], font_size="10px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
        # SW fields
        rx.table.cell(rx.input(value=item["sw_date"], placeholder="DD/MM/YYYY", on_change=lambda v: BankClearState.update_sw(item["id"], "sw_date", v), size="1"), min_width="85px"),
        rx.table.cell(rx.button(item["sw_gl_summary"], on_click=BankClearState.open_gl_modal(item["id"]), variant="outline", size="1", color_scheme="blue"), min_width="80px"),
        rx.table.cell(rx.select(BankClearState.periods, value=item["sw_period"], placeholder="Period...", on_change=lambda v: BankClearState.update_sw(item["id"], "sw_period", v), size="1"), min_width="85px"),
        rx.table.cell(rx.button(item["sw_cc_summary"], on_click=BankClearState.open_cc(item["id"]), variant="outline", size="1"), min_width="70px"),
        rx.table.cell(rx.input(value=item["sw_doc_link"], placeholder="URL...", on_change=lambda v: BankClearState.update_sw(item["id"], "sw_doc_link", v), size="1"), min_width="75px"),
        rx.table.cell(rx.input(value=item["sw_narration"], placeholder="Narration...", on_change=lambda v: BankClearState.update_sw(item["id"], "sw_narration", v), size="1"), min_width="95px"),
        rx.table.cell(rx.hstack(rx.button("Clear", on_click=BankClearState.send_to_approve(item["id"]), size="1", color_scheme="green"), rx.button("Excl", on_click=BankClearState.exclude_item(item["id"]), size="1", variant="outline", color_scheme="red"), spacing="1"), min_width="100px"),
    )


def bank_clear_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(rx.box(rx.text("CL", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4F6EF7, #30A46C)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Clear Bank Transactions", size="4"), rx.text(BankClearState.item_count, " pending clearance", font_size="11px", color="#9CA3AF")), spacing="3"),
            rx.hstack(rx.cond(BankClearState.selected_count > 0, rx.hstack(rx.text(BankClearState.selected_count, " selected", font_size="12px"), rx.button("Bulk Clear", on_click=BankClearState.bulk_send, size="2", color_scheme="green"), spacing="2"), rx.fragment()), rx.cond(BankClearState.message != "", rx.badge(BankClearState.message, color_scheme="blue", size="2"), rx.fragment()), spacing="3"),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(rx.table.root(rx.table.header(rx.table.row(
                rx.table.column_header_cell("", width="35px"),
                rx.table.column_header_cell(rx.text("Txn Ref", color="#4F6EF7", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Date", color="#4F6EF7", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Entity", color="#4F6EF7", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Bank", color="#4F6EF7", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Narration", color="#4F6EF7", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Amount", color="#4F6EF7", font_size="9px", font_weight="700"), text_align="right"),
                rx.table.column_header_cell(rx.text("Txn Date *", color="#30A46C", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("GL *", color="#30A46C", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Period *", color="#30A46C", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("CC", color="#30A46C", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Doc Link", color="#30A46C", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Narration", color="#30A46C", font_size="9px", font_weight="700")),
                rx.table.column_header_cell(rx.text("Action", font_size="9px", font_weight="700")),
            )), rx.table.body(rx.foreach(BankClearState.items, lambda item, idx: _clear_row(item, idx))), width="100%"), bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow_x="auto"),
            padding="24px 28px 60px",
        ),
        # GL Split Modal
        rx.alert_dialog.root(rx.alert_dialog.content(
            rx.alert_dialog.title("GL Split — Allocate Bank Amount"),
            rx.alert_dialog.description(rx.box(
                rx.text("Positive = Debit, Negative = Credit. Total must offset bank amount to zero.", font_size="11px", color="#9CA3AF", margin_bottom="8px"),
                rx.hstack(rx.text("Bank Amount: ₹ ", BankClearState.gl_modal_bank_amt_fmt, font_weight="700", font_family="'JetBrains Mono', monospace"), spacing="2", margin_bottom="12px"),
                rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Amount (₹)", width="140px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(BankClearState.gl_lines, lambda l, idx: _gl_line_row(l, idx))), width="100%"),
                rx.hstack(
                    rx.button("+ Add Line", on_click=BankClearState.add_gl_line, variant="ghost", size="1", color_scheme="blue"),
                    rx.spacer(),
                    rx.text("Total: ₹ ", BankClearState.gl_modal_total_fmt, font_weight="700", font_family="'JetBrains Mono', monospace"),
                    rx.cond(BankClearState.gl_modal_is_matched, rx.badge("✓ Balanced", color_scheme="green", size="1"), rx.badge("Remaining: ₹ ", BankClearState.gl_modal_remaining_fmt, color_scheme="red", size="1")),
                    margin_top="12px",
                ),
            )),
            rx.hstack(rx.button("Cancel", on_click=BankClearState.close_gl_modal, variant="outline", size="2"), rx.button("Save", on_click=BankClearState.save_gl_modal, size="2", color_scheme="blue"), spacing="3", justify="end", margin_top="16px"),
            max_width="550px",
        ), open=BankClearState.show_gl_modal, on_open_change=lambda v: BankClearState.close_gl_modal()),
        # CC Modal
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("Cost Center Allocation"), rx.alert_dialog.description(rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("Cost Center"), rx.table.column_header_cell("%", width="100px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(BankClearState.cc_allocs, lambda a, i: _cc_row(a, i))), width="100%"), rx.hstack(rx.button("+ Add Row", on_click=BankClearState.add_cc_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ", BankClearState.cc_total, "%", font_weight="700", font_family="'JetBrains Mono', monospace"), margin_top="12px"))), rx.hstack(rx.button("Cancel", on_click=BankClearState.close_cc, variant="outline", size="2"), rx.button("Save", on_click=BankClearState.save_cc, size="2", color_scheme="green"), spacing="3", justify="end", margin_top="16px")), open=BankClearState.show_cc_modal, on_open_change=lambda v: BankClearState.close_cc()),
        min_height="100vh", bg="#F7F8FA", on_mount=BankClearState.load_data,
    ))
