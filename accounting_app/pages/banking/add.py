"""Bank Add Transaction (Manual) — direct entry without statement, goes to Approve."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class BankAddState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    cost_centers: list[dict] = []
    periods: list[str] = []
    rows: list[dict] = []
    next_id: int = 2
    message: str = ""

    # CC modal
    show_cc_modal: bool = False
    cc_row_id: int = 0
    cc_allocs: list[dict] = []

    def _new_row(self, rid: int) -> dict:
        return {"id": rid, "entity_name": "", "txn_date": "", "gl_name": "", "period": "", "bank_name": "", "amount": "", "doc_link": "", "narration": "", "cc_json": "[]", "cc_summary": "Set...", "status": "pending"}

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name").order("name").execute()).data or []
        self.cost_centers = (client.table("cost_center").select("id, name").order("name").execute()).data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        self.rows = [self._new_row(1)]
        self.next_id = 2
        self.message = ""

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]
    @rx.var
    def cc_name_list(self) -> list[str]: return [c["name"] for c in self.cost_centers]

    def add_row(self): self.rows = self.rows + [self._new_row(self.next_id)]; self.next_id += 1
    def remove_row(self, rid: int):
        if len(self.rows) > 1: self.rows = [r for r in self.rows if r["id"] != rid]

    def update_row(self, rid: int, field: str, val: str):
        self.rows = [{**r, field: val} if r["id"] == rid else r for r in self.rows]

    # CC modal
    def open_cc(self, rid: int):
        import json
        self.cc_row_id = rid
        for r in self.rows:
            if r["id"] == rid:
                try: self.cc_allocs = json.loads(r.get("cc_json", "[]"))
                except: self.cc_allocs = []
                break
        if not self.cc_allocs: self.cc_allocs = [{"name": "", "pct": ""}]
        self.show_cc_modal = True

    def close_cc(self): self.show_cc_modal = False
    def save_cc(self):
        import json
        clean = [a for a in self.cc_allocs if a.get("name") and a.get("pct")]
        total = sum(float(a["pct"]) for a in clean if a["pct"])
        cc_json = json.dumps(clean) if clean else "[]"
        summary = f"{len(clean)} CC · {total:.0f}%" if clean else "Set..."
        self.rows = [{**r, "cc_json": cc_json, "cc_summary": summary} if r["id"] == self.cc_row_id else r for r in self.rows]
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

    def handle_done(self, rid: int):
        """Mark row as done → insert into transactions_data with bank_status='Cleared', bank_source='Manual'."""
        row = next((r for r in self.rows if r["id"] == rid), None)
        if not row: return
        if not (row["entity_name"] and row["txn_date"] and row["gl_name"] and row["period"] and row["bank_name"] and row["amount"]):
            self.message = "Fill all required fields (Entity, Date, GL, Period, Bank, Amount)"
            return
        if row.get("cc_json", "[]") == "[]":
            self.message = "Set Cost Center before marking Done"
            return

        client = get_client()
        if not client: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == row["entity_name"]), None)
        gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == row["gl_name"]), None)
        bank_gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == row["bank_name"]), None)
        if not entity_id or not gl_id or not bank_gl_id:
            self.message = "Error: Invalid entity, GL, or bank"; return

        try:
            parts = row["txn_date"].split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
            month, year = parts[1], parts[2]
        except:
            self.message = "Error: Invalid date DD/MM/YYYY"; return

        amt = float(row["amount"])
        txn_type = "Bank Receipt" if amt >= 0 else "Bank Payment"
        prefix = "BR" if amt >= 0 else "BP"
        abs_amt = abs(amt)

        eid = f"{entity_id:02d}"
        sr_prefix = f"{prefix}-{eid}-{year}{month}"
        res = client.table("transactions_data").select("sr_number").like("sr_number", f"{sr_prefix}%").order("sr_number", desc=True).limit(1).execute()
        seq = int(res.data[0]["sr_number"][-3:]) + 1 if res.data else 1
        sr_number = f"{sr_prefix}{seq:03d}"

        import json
        try: cc_allocs = json.loads(row.get("cc_json", "[]"))
        except: cc_allocs = None
        cc_json = cc_allocs if cc_allocs else None
        cc_flat = {}
        if cc_allocs:
            for i, a in enumerate(cc_allocs):
                if i < 23: cc_flat[f"cs_{i+1}_pct"] = float(a.get("pct", 0))

        shared = {
            "sr_number": sr_number, "transaction_type": txn_type,
            "date": db_date, "entity_id": entity_id, "period": row["period"],
            "narration": row["narration"] or None, "document_link": row["doc_link"] or None,
            "bank_txn_ref": f"MANUAL-{sr_number}", "bank_source": "Manual", "bank_status": "Cleared",
            "cost_center_allocation": cc_json, **cc_flat,
        }

        # Double entry: Receipt = Dr Bank, Cr GL; Payment = Dr GL, Cr Bank
        rows_to_insert = []
        if amt >= 0:
            rows_to_insert.append({**shared, "gl_id": bank_gl_id, "name": row["bank_name"], "debit": abs_amt, "credit": 0})
            rows_to_insert.append({**shared, "gl_id": gl_id, "name": row["gl_name"], "debit": 0, "credit": abs_amt})
        else:
            rows_to_insert.append({**shared, "gl_id": gl_id, "name": row["gl_name"], "debit": abs_amt, "credit": 0})
            rows_to_insert.append({**shared, "gl_id": bank_gl_id, "name": row["bank_name"], "debit": 0, "credit": abs_amt})

        try:
            client.table("transactions_data").insert(rows_to_insert).execute()
            self.rows = [{**r, "status": "done"} if r["id"] == rid else r for r in self.rows]
            self.message = f"{sr_number} sent to Approve"
        except Exception as e:
            self.message = f"Error: {str(e)[:100]}"

    @rx.var
    def done_count(self) -> int: return len([r for r in self.rows if r["status"] == "done"])
    @rx.var
    def pending_count(self) -> int: return len([r for r in self.rows if r["status"] == "pending"])


def _bank_add_row(r: dict, index: int) -> rx.Component:
    is_done = r["status"] == "done"
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF"), text_align="center", width="30px"),
        rx.table.cell(rx.select(BankAddState.entity_name_list, value=r["entity_name"], placeholder="Entity...", on_change=lambda v: BankAddState.update_row(r["id"], "entity_name", v), size="1"), min_width="120px"),
        rx.table.cell(rx.input(value=r["txn_date"], placeholder="DD/MM/YYYY", on_change=lambda v: BankAddState.update_row(r["id"], "txn_date", v), size="1"), min_width="90px"),
        rx.table.cell(rx.select(BankAddState.gl_name_list, value=r["gl_name"], placeholder="GL...", on_change=lambda v: BankAddState.update_row(r["id"], "gl_name", v), size="1"), min_width="120px"),
        rx.table.cell(rx.select(BankAddState.periods, value=r["period"], placeholder="Period...", on_change=lambda v: BankAddState.update_row(r["id"], "period", v), size="1"), min_width="90px"),
        rx.table.cell(rx.select(BankAddState.gl_name_list, value=r["bank_name"], placeholder="Bank GL...", on_change=lambda v: BankAddState.update_row(r["id"], "bank_name", v), size="1"), min_width="120px"),
        rx.table.cell(rx.button(r["cc_summary"], on_click=BankAddState.open_cc(r["id"]), variant="outline", size="1"), min_width="80px"),
        rx.table.cell(rx.input(value=r["amount"], placeholder="0.00", on_change=lambda v: BankAddState.update_row(r["id"], "amount", v), type="number", size="1", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="100px"),
        rx.table.cell(rx.input(value=r["doc_link"], placeholder="URL...", on_change=lambda v: BankAddState.update_row(r["id"], "doc_link", v), size="1"), min_width="90px"),
        rx.table.cell(rx.input(value=r["narration"], placeholder="Narration...", on_change=lambda v: BankAddState.update_row(r["id"], "narration", v), size="1"), min_width="110px"),
        rx.table.cell(
            rx.cond(is_done, rx.badge("Done", color_scheme="green", size="1"),
                rx.button("Done", on_click=BankAddState.handle_done(r["id"]), size="1", color_scheme="green", disabled=r["cc_json"] == "[]")),
            text_align="center", width="70px",
        ),
        rx.table.cell(rx.cond(is_done, rx.fragment(), rx.icon_button(rx.icon("x", size=12), on_click=BankAddState.remove_row(r["id"]), variant="ghost", color_scheme="red", size="1")), width="30px"),
        bg=rx.cond(is_done, "#E9F9EF", "white"),
    )

def _cc_modal_row(a: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(BankAddState.cc_name_list, value=a["name"], placeholder="Select...", on_change=lambda v: BankAddState.update_cc_name(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=a["pct"], placeholder="0", on_change=lambda v: BankAddState.update_cc_pct(index, v), type="number", size="2", style={"text_align": "right"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=BankAddState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px"),
    )


def bank_add_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(rx.box(rx.text("BK", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4F6EF7, #30A46C)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Add Bank Transaction", size="4"), rx.text("Manual entry — no bank statement", font_size="11px", color="#9CA3AF")), spacing="3"),
            rx.hstack(
                rx.cond(BankAddState.done_count > 0, rx.badge(BankAddState.done_count, " sent to Approve", color_scheme="green", size="2"), rx.fragment()),
                rx.cond(BankAddState.message != "", rx.badge(BankAddState.message, color_scheme="blue", size="2"), rx.fragment()),
                spacing="2",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(
                rx.text("Payments = negative amount, Receipts = positive amount. On \"Done\", transaction moves to Approve.", font_size="11px", color="#9CA3AF", padding="8px 16px", bg="#EEF1FE", border_radius="6px", margin_bottom="12px"),
                rx.hstack(rx.text("TRANSACTIONS", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em"), rx.button("+ Add Row", on_click=BankAddState.add_row, variant="ghost", color_scheme="blue", size="1"), justify="between", padding="10px 20px", border_bottom="1px solid #E2E5EB"),
                rx.box(
                    rx.table.root(
                        rx.table.header(rx.table.row(
                            rx.table.column_header_cell("#", width="30px", text_align="center"),
                            rx.table.column_header_cell("Entity *", min_width="120px"),
                            rx.table.column_header_cell("Txn Date *", min_width="90px"),
                            rx.table.column_header_cell("GL *", min_width="120px"),
                            rx.table.column_header_cell("Period *", min_width="90px"),
                            rx.table.column_header_cell("Bank Name *", min_width="120px"),
                            rx.table.column_header_cell("Cost Center *", min_width="80px"),
                            rx.table.column_header_cell("Amount *", min_width="100px", text_align="right"),
                            rx.table.column_header_cell("Doc Link", min_width="90px"),
                            rx.table.column_header_cell("Narration", min_width="110px"),
                            rx.table.column_header_cell("Action", width="70px", text_align="center"),
                            rx.table.column_header_cell("", width="30px"),
                        )),
                        rx.table.body(rx.foreach(BankAddState.rows, lambda r, idx: _bank_add_row(r, idx))),
                        width="100%",
                    ),
                    overflow_x="auto", padding="0 16px 16px",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow="hidden",
            ),
            padding="24px 28px 60px",
        ),
        # CC Modal
        rx.alert_dialog.root(rx.alert_dialog.content(rx.alert_dialog.title("Cost Center Allocation"), rx.alert_dialog.description(rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("Cost Center"), rx.table.column_header_cell("%", width="100px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(BankAddState.cc_allocs, lambda a, i: _cc_modal_row(a, i))), width="100%"), rx.hstack(rx.button("+ Add Row", on_click=BankAddState.add_cc_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ", BankAddState.cc_total, "%", font_weight="700", font_family="'JetBrains Mono', monospace"), margin_top="12px"))), rx.hstack(rx.button("Cancel", on_click=BankAddState.close_cc, variant="outline", size="2"), rx.button("Save", on_click=BankAddState.save_cc, size="2", color_scheme="green"), spacing="3", justify="end", margin_top="16px")), open=BankAddState.show_cc_modal, on_open_change=lambda v: BankAddState.close_cc()),
        min_height="100vh", bg="#F7F8FA", on_mount=BankAddState.load_data,
    ))
