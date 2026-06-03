"""Bank Upload Statement — parse CSV, select entity+bank, send to Clear or Exclude."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class BankUploadState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    entity_name: str = ""
    bank_gl_name: str = ""
    rows: list[dict] = []
    next_id: int = 1
    message: str = ""
    warnings: list[str] = []

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name").eq("type", "Bank").order("name").execute()).data or []
        self.rows = []
        self.message = ""
        self.warnings = []

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def bank_gl_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]

    def set_entity_name(self, v: str): self.entity_name = v
    def set_bank_gl_name(self, v: str): self.bank_gl_name = v

    def load_sample(self):
        """Load sample data for testing."""
        samples = [
            {"txn_ref": "UTR20250601001", "date": "01/06/2025", "narration": "NEFT-Tata Motors Ltd-Inv Payment", "amount": "500000"},
            {"txn_ref": "UTR20250603002", "date": "03/06/2025", "narration": "IMPS-Sharma & Associates-Legal Fees", "amount": "-162000"},
            {"txn_ref": "UTR20250605003", "date": "05/06/2025", "narration": "RTGS-Godrej Interio-Furniture Order", "amount": "-295000"},
            {"txn_ref": "UTR20250610005", "date": "10/06/2025", "narration": "NEFT-Infosys Ltd-Service Payment", "amount": "320000"},
            {"txn_ref": "UTR20250614007", "date": "14/06/2025", "narration": "RTGS-Dell India-Computer Equipment", "amount": "-212400"},
            {"txn_ref": "UTR20250616008", "date": "16/06/2025", "narration": "NEFT-Wipro Ltd-Consulting Revenue", "amount": "1416000"},
        ]
        self.rows = [{"id": i + 1, "txn_ref": s["txn_ref"], "date": s["date"], "narration": s["narration"], "amount": s["amount"], "status": "pending", "selected": "no"} for i, s in enumerate(samples)]
        self.next_id = len(samples) + 1
        self.message = f"Loaded {len(samples)} sample rows"

    def handle_csv_upload(self, files: list[rx.UploadFile]):
        """Parse uploaded CSV file."""
        if not files: return
        file = files[0]
        content = file.file.read().decode("utf-8", errors="ignore")
        lines = content.strip().split("\n")
        if len(lines) < 2:
            self.message = "CSV must have header + data rows"
            return
        header = [h.strip().lower().replace('"', '') for h in lines[0].split(",")]
        date_idx = next((i for i, h in enumerate(header) if "date" in h), -1)
        ref_idx = next((i for i, h in enumerate(header) if "ref" in h or "utr" in h), -1)
        narr_idx = next((i for i, h in enumerate(header) if "narr" in h or "desc" in h or "particular" in h), -1)
        withdrawal_idx = next((i for i, h in enumerate(header) if "withdrawal" in h or "withdraw" in h), -1)
        deposit_idx = next((i for i, h in enumerate(header) if "deposit" in h), -1)
        amt_idx = next((i for i, h in enumerate(header) if "amount" in h or "amt" in h), -1)

        use_split = withdrawal_idx != -1 or deposit_idx != -1
        if not use_split and amt_idx == -1:
            self.message = "Could not find Withdrawal/Deposit or Amount column in CSV"
            return

        parsed = []
        skipped = []
        for i in range(1, len(lines)):
            cols = [c.strip().replace('"', '') for c in lines[i].split(",")]
            if use_split:
                try:
                    w = float(cols[withdrawal_idx].replace(",", "")) if withdrawal_idx >= 0 and withdrawal_idx < len(cols) and cols[withdrawal_idx] else 0.0
                except: w = 0.0
                try:
                    d = float(cols[deposit_idx].replace(",", "")) if deposit_idx >= 0 and deposit_idx < len(cols) and cols[deposit_idx] else 0.0
                except: d = 0.0
                if w != 0 and d != 0:
                    skipped.append(i)
                    continue
                if w == 0 and d == 0:
                    continue
                amt = -w if w != 0 else d
            else:
                if amt_idx >= len(cols): continue
                try: amt = float(cols[amt_idx].replace(",", "")) if cols[amt_idx] else 0.0
                except: continue
                if amt == 0: continue

            date_str = cols[date_idx] if date_idx >= 0 and date_idx < len(cols) else ""
            if date_str:
                parts = date_str.split("/")
                if len(parts) == 3 and len(parts[2]) == 2:
                    parts[2] = "20" + parts[2]
                    date_str = "/".join(parts)

            parsed.append({
                "id": self.next_id,
                "txn_ref": cols[ref_idx] if ref_idx >= 0 and ref_idx < len(cols) else f"ROW-{i}",
                "date": date_str,
                "narration": cols[narr_idx] if narr_idx >= 0 and narr_idx < len(cols) else "",
                "amount": str(amt),
                "status": "pending",
                "selected": "no",
            })
            self.next_id += 1

        self.rows = self.rows + parsed
        self.message = f"Parsed {len(parsed)} rows from CSV"
        self.warnings = [f"Row {r}: skipped — both Withdrawal and Deposit were filled" for r in skipped]

    def toggle_select(self, row_id: int):
        self.rows = [{**r, "selected": "yes" if r["selected"] == "no" else "no"} if r["id"] == row_id and r["status"] == "pending" else r for r in self.rows]

    def select_all(self, v: bool):
        val = "yes" if v else "no"
        self.rows = [{**r, "selected": val} if r["status"] == "pending" else r for r in self.rows]

    def send_row(self, row_id: int):
        """Send single row to Clear stage (insert into bank_statement_import)."""
        if not self.entity_name or not self.bank_gl_name:
            self.message = "Select Entity and Bank Name first"
            return
        client = get_client()
        if not client: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        bank_gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == self.bank_gl_name), None)
        if not entity_id or not bank_gl_id: self.message = "Error: Invalid entity or bank GL"; return

        row = next((r for r in self.rows if r["id"] == row_id), None)
        if not row: return
        try:
            parts = row["date"].split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else None
        except: db_date = None

        try:
            client.table("bank_statement_import").insert({
                "entity_id": entity_id, "bank_gl_id": bank_gl_id,
                "txn_ref": row["txn_ref"], "txn_date": db_date,
                "narration": row["narration"], "amount": float(row["amount"]),
                "status": "Pending",
            }).execute()
            self.rows = [{**r, "status": "sent"} if r["id"] == row_id else r for r in self.rows]
        except Exception as e:
            self.message = f"Error: {str(e)[:100]}"

    def bulk_send(self):
        """Send all selected pending rows to Clear."""
        if not self.entity_name or not self.bank_gl_name:
            self.message = "Select Entity and Bank Name first"; return
        client = get_client()
        if not client: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        bank_gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == self.bank_gl_name), None)
        if not entity_id or not bank_gl_id: return

        selected = [r for r in self.rows if r["selected"] == "yes" and r["status"] == "pending"]
        if not selected: return
        insert_rows = []
        for row in selected:
            try:
                parts = row["date"].split("/")
                db_date = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else None
            except: db_date = None
            insert_rows.append({"entity_id": entity_id, "bank_gl_id": bank_gl_id, "txn_ref": row["txn_ref"], "txn_date": db_date, "narration": row["narration"], "amount": float(row["amount"]), "status": "Pending"})
        try:
            client.table("bank_statement_import").insert(insert_rows).execute()
            sent_ids = {r["id"] for r in selected}
            self.rows = [{**r, "status": "sent", "selected": "no"} if r["id"] in sent_ids else r for r in self.rows]
            self.message = f"{len(selected)} rows sent to Clear"
        except Exception as e:
            self.message = f"Error: {str(e)[:100]}"

    def bulk_exclude(self):
        """Exclude selected pending rows."""
        if not self.entity_name or not self.bank_gl_name:
            self.message = "Select Entity and Bank Name first"; return
        client = get_client()
        if not client: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        bank_gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == self.bank_gl_name), None)
        if not entity_id or not bank_gl_id: return

        selected = [r for r in self.rows if r["selected"] == "yes" and r["status"] == "pending"]
        if not selected: return
        insert_rows = []
        for row in selected:
            try:
                parts = row["date"].split("/")
                db_date = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else None
            except: db_date = None
            insert_rows.append({"entity_id": entity_id, "bank_gl_id": bank_gl_id, "txn_ref": row["txn_ref"], "txn_date": db_date, "narration": row["narration"], "amount": float(row["amount"]), "status": "Excluded"})
        try:
            client.table("bank_statement_import").insert(insert_rows).execute()
            exc_ids = {r["id"] for r in selected}
            self.rows = [{**r, "status": "excluded", "selected": "no"} if r["id"] in exc_ids else r for r in self.rows]
            self.message = f"{len(selected)} rows excluded"
        except Exception as e:
            self.message = f"Error: {str(e)[:100]}"

    def remove_row(self, row_id: int):
        self.rows = [r for r in self.rows if r["id"] != row_id]

    @rx.var
    def pending_rows(self) -> list[dict]: return [r for r in self.rows if r["status"] == "pending"]
    @rx.var
    def sent_count(self) -> int: return len([r for r in self.rows if r["status"] == "sent"])
    @rx.var
    def excluded_count(self) -> int: return len([r for r in self.rows if r["status"] == "excluded"])
    @rx.var
    def pending_count(self) -> int: return len([r for r in self.rows if r["status"] == "pending"])
    @rx.var
    def selected_count(self) -> int: return len([r for r in self.rows if r["selected"] == "yes" and r["status"] == "pending"])
    @rx.var
    def all_pending_selected(self) -> bool:
        pending = [r for r in self.rows if r["status"] == "pending"]
        return len(pending) > 0 and all(r["selected"] == "yes" for r in pending)


def _upload_row(r: dict, index: int) -> rx.Component:
    is_pending = r["status"] == "pending"
    is_sent = r["status"] == "sent"
    amt_positive = r["amount"] != "" 
    return rx.table.row(
        rx.table.cell(rx.cond(is_pending, rx.checkbox(checked=r["selected"] == "yes", on_change=lambda v: BankUploadState.toggle_select(r["id"])), rx.fragment()), text_align="center", width="40px"),
        rx.table.cell(rx.text(r["txn_ref"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500")),
        rx.table.cell(rx.text(r["date"], font_size="11px", font_family="'JetBrains Mono', monospace")),
        rx.table.cell(rx.text(r["narration"], font_size="11px", color="#5C6475", max_width="250px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.text("₹ ", r["amount"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
        rx.table.cell(
            rx.cond(is_pending, rx.button("Send", on_click=BankUploadState.send_row(r["id"]), size="1", variant="outline", color_scheme="blue"),
            rx.cond(is_sent, rx.badge("Sent", color_scheme="green", size="1"), rx.badge("Excluded", color_scheme="red", size="1"))),
            text_align="center",
        ),
        rx.table.cell(rx.cond(is_pending, rx.icon_button(rx.icon("x", size=12), on_click=BankUploadState.remove_row(r["id"]), variant="ghost", color_scheme="red", size="1"), rx.fragment()), width="30px"),
        bg=rx.cond(is_sent, "#E9F9EF", rx.cond(r["status"] == "excluded", "#FFF1F1", "white")),
    )


def bank_upload_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(rx.box(rx.text("BS", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4361EE, #059669)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Upload Bank Statement", size="4"), rx.text(BankUploadState.pending_count, " pending · ", BankUploadState.sent_count, " sent · ", BankUploadState.excluded_count, " excluded", font_size="11px", color="#94A3B8")), spacing="3"),
            rx.cond(BankUploadState.message != "", rx.badge(BankUploadState.message, color_scheme="blue", size="2"), rx.fragment()),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            # Entity + Bank selection + Upload
            rx.box(
                rx.hstack(
                    rx.box(rx.text("Entity *", font_size="11px", font_weight="600", color="#5C6475"), rx.select(BankUploadState.entity_name_list, value=BankUploadState.entity_name, placeholder="Select entity...", on_change=BankUploadState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Bank GL *", font_size="11px", font_weight="600", color="#5C6475"), rx.select(BankUploadState.bank_gl_list, value=BankUploadState.bank_gl_name, placeholder="Select bank GL...", on_change=BankUploadState.set_bank_gl_name, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Upload CSV", font_size="11px", font_weight="600", color="#5C6475"), rx.upload(rx.button("Choose File", size="2", variant="outline", margin_top="4px"), id="csv_upload", accept={".csv": ["text/csv"]}, max_files=1, on_drop=BankUploadState.handle_csv_upload(rx.upload_files(upload_id="csv_upload"))), flex="1"),
                    rx.box(rx.text("Or", font_size="11px", font_weight="600", color="#5C6475"), rx.button("Load Sample", on_click=BankUploadState.load_sample, size="2", variant="outline", color_scheme="violet", margin_top="4px"), flex="0.5"),
                    spacing="4", width="100%",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="16px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="16px",
            ),
            # Skipped row warnings
            rx.cond(
                BankUploadState.warnings.length() > 0,
                rx.box(
                    rx.foreach(BankUploadState.warnings, lambda w: rx.hstack(
                        rx.icon("triangle-alert", size=13, color="#B45309"),
                        rx.text(w, font_size="12px", color="#92400E"),
                        spacing="2", align="center",
                    )),
                    bg="#FFFBEB", border="1px solid #FCD34D", border_radius="8px",
                    padding="10px 16px", margin_bottom="12px",
                    display="flex", flex_direction="column", gap="6px",
                ),
                rx.fragment(),
            ),
            # Bulk actions
            rx.cond(
                BankUploadState.selected_count > 0,
                rx.hstack(
                    rx.text(BankUploadState.selected_count, " selected", font_size="12px", color="#5C6475"),
                    rx.button("Send to Clear", on_click=BankUploadState.bulk_send, size="2", color_scheme="green"),
                    rx.button("Exclude", on_click=BankUploadState.bulk_exclude, size="2", color_scheme="red", variant="outline"),
                    spacing="3", margin_bottom="12px",
                ),
                rx.fragment(),
            ),
            # Table
            rx.box(
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell(rx.checkbox(checked=BankUploadState.all_pending_selected, on_change=BankUploadState.select_all), width="40px", text_align="center"),
                        rx.table.column_header_cell("Transaction Ref"),
                        rx.table.column_header_cell("Date"),
                        rx.table.column_header_cell("Narration"),
                        rx.table.column_header_cell("Amount", text_align="right"),
                        rx.table.column_header_cell("Action", text_align="center", width="80px"),
                        rx.table.column_header_cell("", width="30px"),
                    )),
                    rx.table.body(rx.foreach(BankUploadState.rows, lambda r, idx: _upload_row(r, idx))),
                    width="100%",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow_x="auto",
            ),
            padding="24px 28px 60px",
        ),
        min_height="100vh", bg="#F4F6F9", on_mount=BankUploadState.load_data,
    ))
