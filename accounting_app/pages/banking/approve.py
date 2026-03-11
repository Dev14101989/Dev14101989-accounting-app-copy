"""Bank Approve — GL edit popup, approve/reject/exclude."""
import json
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class BankApproveState(rx.State):
    items: list[dict] = []
    gl_accounts: list[dict] = []
    periods: list[str] = []
    message: str = ""

    # GL edit popup
    show_gl: bool = False
    gl_sr: str = ""
    gl_bank_amt: float = 0.0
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
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        res = client.table("transactions_data").select(
            "sr_number, date, entity_id, period, narration, bank_txn_ref, bank_source, debit, credit, gl_id, name, entity:entity_id(name), gl:gl_id(name)"
        ).eq("bank_status", "Cleared").order("sr_number", desc=True).execute()
        rows = res.data or []
        groups: dict = {}
        for r in rows:
            sr = r["sr_number"]
            if sr not in groups:
                ent = r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else ""
                groups[sr] = {"sr_number": sr, "date": self._fmt_date(r.get("date")), "entity_name": ent, "bank_txn_ref": r.get("bank_txn_ref", "") or "", "bank_source": r.get("bank_source", "") or "", "period": r.get("period", ""), "narration": r.get("narration", "") or "", "total_dr": 0.0, "total_cr": 0.0, "gl_names": [], "selected": "no"}
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            dr = float(r.get("debit", 0) or 0); cr = float(r.get("credit", 0) or 0)
            groups[sr]["total_dr"] += dr; groups[sr]["total_cr"] += cr
            if gl_name and gl_name not in groups[sr]["gl_names"]: groups[sr]["gl_names"].append(gl_name)
        for g in groups.values():
            g["total_dr_fmt"] = fmt_inr(g["total_dr"]); g["total_cr_fmt"] = fmt_inr(g["total_cr"])
            g["is_balanced"] = "yes" if abs(g["total_dr"] - g["total_cr"]) < 0.01 else "no"
            g["gl_display"] = ", ".join(g["gl_names"][:2]) + ("..." if len(g["gl_names"]) > 2 else "")
            del g["gl_names"]
        self.items = list(groups.values())

    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]
    @rx.var
    def item_count(self) -> int: return len(self.items)
    @rx.var
    def selected_count(self) -> int: return len([i for i in self.items if i["selected"] == "yes"])

    def toggle_select(self, sr: str):
        self.items = [{**i, "selected": "yes" if i["selected"] == "no" else "no"} if i["sr_number"] == sr else i for i in self.items]

    # ── GL edit popup ──
    def open_gl(self, sr: str):
        """Load existing GL entries into editable popup with Dr/Cr columns."""
        client = get_client()
        if not client: return
        res = client.table("transactions_data").select("date, period, narration, debit, credit, gl:gl_id(name)").eq("sr_number", sr).execute()
        lines = []
        for r in (res.data or []):
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            dr = float(r.get("debit", 0) or 0); cr = float(r.get("credit", 0) or 0)
            lines.append({"gl_name": gl_name, "debit": str(dr) if dr > 0 else "", "credit": str(cr) if cr > 0 else ""})
        self.gl_sr = sr; self.gl_lines = lines
        # Load header fields for editing
        first = res.data[0] if res.data else {}
        raw_date = str(first.get("date", "") or "")
        if "-" in raw_date and len(raw_date) >= 10:
            dp = raw_date[:10].split("-"); self.edit_date = f"{dp[2]}/{dp[1]}/{dp[0]}"
        else: self.edit_date = raw_date
        self.edit_period = first.get("period", "") or ""
        self.edit_narration = first.get("narration", "") or ""
        self.show_gl = True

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

    def save_gl(self):
        """Re-save GL entries: delete old, insert new."""
        if not self.gl_sr: return
        clean = [l for l in self.gl_lines if l.get("gl_name") and (l.get("debit") or l.get("credit"))]
        if not clean: self.message = "No GL lines"; return

        total_dr = sum(float(l["debit"]) for l in clean if l.get("debit"))
        total_cr = sum(float(l["credit"]) for l in clean if l.get("credit"))
        if abs(total_dr - total_cr) > 0.01:
            self.message = "Debits don't equal Credits"; return

        client = get_client()
        if not client: return

        # Get shared fields from existing first row
        existing = client.table("transactions_data").select("*").eq("sr_number", self.gl_sr).limit(1).execute()
        if not existing.data: self.message = "Error: transaction not found"; return
        first = existing.data[0]

        shared = {k: first[k] for k in ["sr_number", "transaction_type", "entity_id", "document_link", "bank_txn_ref", "bank_source", "bank_status", "cost_center_allocation"] if k in first}
        # Apply edited header fields
        try:
            dp = self.edit_date.split("/")
            shared["date"] = f"{dp[2]}-{dp[1]}-{dp[0]}"
        except: shared["date"] = first.get("date")
        shared["period"] = self.edit_period or first.get("period")
        shared["narration"] = self.edit_narration or first.get("narration")
        # Copy cc flat fields
        for k in first:
            if k.startswith("cs_") and k.endswith("_pct"): shared[k] = first[k]

        try:
            client.table("transactions_data").delete().eq("sr_number", self.gl_sr).execute()
        except Exception as e:
            self.message = f"Error deleting: {str(e)[:80]}"; return

        rows = []
        for gl_line in clean:
            gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == gl_line["gl_name"]), None)
            if not gl_id: self.message = f"GL '{gl_line['gl_name']}' not found"; return
            dr = float(gl_line["debit"]) if gl_line.get("debit") else 0
            cr = float(gl_line["credit"]) if gl_line.get("credit") else 0
            rows.append({**shared, "gl_id": gl_id, "name": gl_line["gl_name"], "debit": round(dr, 2), "credit": round(cr, 2)})

        try:
            client.table("transactions_data").insert(rows).execute()
            self.message = f"{self.gl_sr} GL entries updated"
            self.show_gl = False
            self.load_data()
        except Exception as e:
            self.message = f"Error: {str(e)[:100]}"

    # ── Actions ──
    def approve_item(self, sr: str):
        client = get_client()
        if not client: return
        try:
            client.table("transactions_data").update({"bank_status": "Approved"}).eq("sr_number", sr).eq("bank_status", "Cleared").execute()
            self.items = [i for i in self.items if i["sr_number"] != sr]
            self.message = f"{sr} approved"
        except Exception as e: self.message = f"Error: {str(e)[:80]}"

    def bulk_approve(self):
        selected = [i for i in self.items if i["selected"] == "yes" and i["is_balanced"] == "yes"]
        for item in selected: self.approve_item(item["sr_number"])
        self.message = f"{len(selected)} approved"

    def reject_item(self, sr: str):
        client = get_client()
        if not client: return
        try:
            client.table("transactions_data").delete().eq("sr_number", sr).eq("bank_status", "Cleared").execute()
            self.items = [i for i in self.items if i["sr_number"] != sr]
            self.message = f"{sr} rejected"
        except Exception as e: self.message = f"Error: {str(e)[:80]}"

    def exclude_item(self, sr: str):
        client = get_client()
        if not client: return
        try:
            ref_res = client.table("transactions_data").select("bank_txn_ref").eq("sr_number", sr).limit(1).execute()
            txn_ref = ref_res.data[0]["bank_txn_ref"] if ref_res.data else None
            client.table("transactions_data").delete().eq("sr_number", sr).eq("bank_status", "Cleared").execute()
            if txn_ref and not txn_ref.startswith("MANUAL"):
                client.table("bank_statement_import").update({"status": "Excluded"}).eq("txn_ref", txn_ref).execute()
            self.items = [i for i in self.items if i["sr_number"] != sr]
            self.message = f"{sr} excluded"
        except Exception as e: self.message = f"Error: {str(e)[:80]}"


# ── Render ──
def _gl_line_row(l: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(BankApproveState.gl_name_list, value=l["gl_name"], placeholder="Select GL...", on_change=lambda v: BankApproveState.update_gl_line_name(index, v), size="2", width="100%")),
        rx.table.cell(rx.input(value=l["debit"], placeholder="0.00", on_change=lambda v: BankApproveState.update_gl_line_dr(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="120px"),
        rx.table.cell(rx.input(value=l["credit"], placeholder="0.00", on_change=lambda v: BankApproveState.update_gl_line_cr(index, v), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="120px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=BankApproveState.remove_gl_line(index), variant="ghost", color_scheme="red", size="1"), width="40px"),
    )

def _approve_row(item: dict, index: int) -> rx.Component:
    balanced = item["is_balanced"] == "yes"
    is_stmt = item["bank_source"] == "Statement"
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=item["selected"] == "yes", on_change=lambda v: BankApproveState.toggle_select(item["sr_number"])), text_align="center", width="35px"),
        rx.table.cell(rx.cond(is_stmt, rx.badge("Stmt", color_scheme="blue", size="1"), rx.badge("Manual", color_scheme="violet", size="1"))),
        rx.table.cell(rx.text(item["bank_txn_ref"], font_size="10px", font_family="'JetBrains Mono', monospace")),
        rx.table.cell(rx.text(item["date"], font_size="10px")),
        rx.table.cell(rx.text(item["entity_name"], font_size="10px", font_weight="500")),
        rx.table.cell(rx.text(item["period"], font_size="10px")),
        rx.table.cell(rx.text(item["gl_display"], font_size="10px", color="#6B7280")),
        rx.table.cell(rx.text(item["narration"], font_size="10px", color="#6B7280", max_width="130px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.text("₹ ", item["total_dr_fmt"], font_size="10px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", item["total_cr_fmt"], font_size="10px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.cond(balanced, rx.badge("✓", color_scheme="green", size="1"), rx.badge("✗", color_scheme="red", size="1")), text_align="center"),
        rx.table.cell(rx.hstack(
            rx.button("GL", on_click=BankApproveState.open_gl(item["sr_number"]), size="1", variant="outline", color_scheme="blue"),
            rx.cond(balanced, rx.button("Approve", on_click=BankApproveState.approve_item(item["sr_number"]), size="1", color_scheme="green"), rx.fragment()),
            rx.button("Excl", on_click=BankApproveState.exclude_item(item["sr_number"]), size="1", variant="outline", color_scheme="red"),
            spacing="1",
        )),
    )


def bank_approve_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(rx.box(rx.text("AP", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #30A46C, #4F6EF7)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Approve Bank Transactions", size="4"), rx.text(BankApproveState.item_count, " pending approval", font_size="11px", color="#9CA3AF")), spacing="3"),
            rx.hstack(rx.cond(BankApproveState.selected_count > 0, rx.hstack(rx.text(BankApproveState.selected_count, " selected", font_size="12px"), rx.button("Approve Selected", on_click=BankApproveState.bulk_approve, size="2", color_scheme="green"), spacing="2"), rx.fragment()), rx.cond(BankApproveState.message != "", rx.badge(BankApproveState.message, color_scheme="green", size="2"), rx.fragment()), spacing="3"),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(rx.table.root(rx.table.header(rx.table.row(
                rx.table.column_header_cell("", width="35px"), rx.table.column_header_cell("Source"),
                rx.table.column_header_cell("Txn Ref"), rx.table.column_header_cell("Date"),
                rx.table.column_header_cell("Entity"), rx.table.column_header_cell("Period"),
                rx.table.column_header_cell("GL"), rx.table.column_header_cell("Narration"),
                rx.table.column_header_cell("Total Dr", text_align="right"), rx.table.column_header_cell("Total Cr", text_align="right"),
                rx.table.column_header_cell("Bal", text_align="center"), rx.table.column_header_cell("Actions"),
            )), rx.table.body(rx.foreach(BankApproveState.items, lambda item, idx: _approve_row(item, idx))), width="100%"), bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow_x="auto"),
            padding="24px 28px 60px",
        ),
        # GL Edit Modal
        rx.alert_dialog.root(rx.alert_dialog.content(
            rx.alert_dialog.title("Edit Transaction — ", BankApproveState.gl_sr),
            rx.alert_dialog.description(rx.box(
                rx.hstack(
                    rx.box(rx.text("Date", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=BankApproveState.edit_date, on_change=BankApproveState.set_edit_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("Period", font_size="11px", font_weight="600", color="#6B7280"), rx.select(BankApproveState.periods, value=BankApproveState.edit_period, on_change=BankApproveState.set_edit_period, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=BankApproveState.edit_narration, on_change=BankApproveState.set_edit_narration, size="2", margin_top="4px"), flex="2"),
                    spacing="3", margin_bottom="16px",
                ),
                rx.text("Positive = Debit, Negative = Credit. Must net to zero.", font_size="11px", color="#9CA3AF", margin_bottom="12px"),
                rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Debit (₹)", width="120px", text_align="right"), rx.table.column_header_cell("Credit (₹)", width="120px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(BankApproveState.gl_lines, lambda l, idx: _gl_line_row(l, idx))), width="100%"),
                rx.hstack(rx.button("+ Add Line", on_click=BankApproveState.add_gl_line, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Dr: ₹ ", BankApproveState.gl_total_dr_fmt, font_weight="700", font_family="'JetBrains Mono', monospace", color="#30A46C"), rx.text("Cr: ₹ ", BankApproveState.gl_total_cr_fmt, font_weight="700", font_family="'JetBrains Mono', monospace", color="#E5484D"), rx.cond(BankApproveState.gl_modal_is_balanced, rx.badge("✓ Balanced", color_scheme="green", size="1"), rx.badge("✗ Unbalanced", color_scheme="red", size="1")), margin_top="12px"),
            )),
            rx.hstack(rx.button("Cancel", on_click=BankApproveState.close_gl, variant="outline", size="2"), rx.button("Save Changes", on_click=BankApproveState.save_gl, size="2", color_scheme="blue", disabled=rx.cond(BankApproveState.gl_modal_is_balanced, False, True)), spacing="3", justify="end", margin_top="16px"),
            max_width="650px",
        ), open=BankApproveState.show_gl, on_open_change=lambda v: BankApproveState.close_gl()),
        min_height="100vh", bg="#F7F8FA", on_mount=BankApproveState.load_data,
    ))
