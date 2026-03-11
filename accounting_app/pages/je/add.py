"""JE Add page — create new Journal Entry with dynamic line items."""
import reflex as rx
from datetime import date as date_type
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words


class JEAddState(rx.State):
    # Lookups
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

    # Lines: each dict has id, gl_name, name, debit, credit (all strings for form binding)
    lines: list[dict] = []
    next_line_id: int = 3

    # Cost center
    cc_allocs: list[dict] = []
    show_cc_modal: bool = False

    # Save state
    save_message: str = ""
    is_saving: bool = False

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("entity").select("id, name").order("name").execute()
        self.entities = res.data or []
        res = client.table("gl").select("id, name").order("name").execute()
        self.gl_accounts = res.data or []
        res = client.table("cost_center").select("id, name").order("name").execute()
        self.cost_centers = res.data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        today = date_type.today()
        self.je_date = today.strftime("%d/%m/%Y")
        self.lines = [
            {"id": 1, "gl_name": "", "name": "", "debit": "", "credit": ""},
            {"id": 2, "gl_name": "", "name": "", "debit": "", "credit": ""},
        ]
        self.next_line_id = 3
        self.cc_allocs = [{"name": "", "pct": ""}]
        self.save_message = ""

    # ── Header setters ──
    def set_je_date(self, v: str): self.je_date = v
    def set_entity_name(self, v: str): self.entity_name = v
    def set_period(self, v: str): self.period = v
    def set_narration(self, v: str): self.narration = v
    def set_document_number(self, v: str): self.document_number = v
    def set_document_link(self, v: str): self.document_link = v

    # ── Line item methods ──
    def add_line(self):
        self.lines = self.lines + [{"id": self.next_line_id, "gl_name": "", "name": "", "debit": "", "credit": ""}]
        self.next_line_id += 1

    def remove_line(self, line_id: int):
        if len(self.lines) > 1:
            self.lines = [l for l in self.lines if l["id"] != line_id]

    def update_line_gl(self, line_id: int, val: str):
        self.lines = [{**l, "gl_name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_name(self, line_id: int, val: str):
        self.lines = [{**l, "name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_debit(self, line_id: int, val: str):
        self.lines = [{**l, "debit": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_credit(self, line_id: int, val: str):
        self.lines = [{**l, "credit": val} if l["id"] == line_id else l for l in self.lines]

    # ── Cost center methods ──
    def open_cc_modal(self):
        self.show_cc_modal = True

    def close_cc_modal(self):
        self.show_cc_modal = False

    def add_cc_row(self):
        self.cc_allocs = self.cc_allocs + [{"name": "", "pct": ""}]

    def remove_cc_row(self, idx: int):
        self.cc_allocs = [a for i, a in enumerate(self.cc_allocs) if i != idx]

    def update_cc_name(self, idx: int, val: str):
        self.cc_allocs = [{**a, "name": val} if i == idx else a for i, a in enumerate(self.cc_allocs)]

    def update_cc_pct(self, idx: int, val: str):
        self.cc_allocs = [{**a, "pct": val} if i == idx else a for i, a in enumerate(self.cc_allocs)]

    # ── Computed vars ──
    @rx.var
    def gl_name_list(self) -> list[str]:
        return [g["name"] for g in self.gl_accounts]

    @rx.var
    def entity_name_list(self) -> list[str]:
        return [e["name"] for e in self.entities]

    @rx.var
    def cc_name_list(self) -> list[str]:
        return [c["name"] for c in self.cost_centers]

    @rx.var
    def total_debit(self) -> float:
        total = 0.0
        for l in self.lines:
            try:
                total += float(l["debit"]) if l["debit"] else 0
            except (ValueError, TypeError):
                pass
        return total

    @rx.var
    def total_credit(self) -> float:
        total = 0.0
        for l in self.lines:
            try:
                total += float(l["credit"]) if l["credit"] else 0
            except (ValueError, TypeError):
                pass
        return total

    @rx.var
    def total_debit_fmt(self) -> str:
        return fmt_inr(self.total_debit)

    @rx.var
    def total_credit_fmt(self) -> str:
        return fmt_inr(self.total_credit)

    @rx.var
    def is_balanced(self) -> bool:
        return abs(self.total_debit - self.total_credit) < 0.01 and self.total_debit > 0

    @rx.var
    def balance_diff(self) -> str:
        diff = self.total_debit - self.total_credit
        if abs(diff) < 0.01:
            return "Balanced"
        return f"Difference: ₹ {fmt_inr(abs(diff))}"

    @rx.var
    def amount_words(self) -> str:
        return num_to_words(self.total_debit)

    @rx.var
    def cc_total_pct(self) -> float:
        total = 0.0
        for a in self.cc_allocs:
            try:
                total += float(a["pct"]) if a["pct"] else 0
            except (ValueError, TypeError):
                pass
        return total

    @rx.var
    def cc_is_valid(self) -> bool:
        if not self.cc_allocs:
            return False
        total = self.cc_total_pct
        return abs(total - 100) < 0.01 and all(a["name"] and a["pct"] for a in self.cc_allocs)

    @rx.var
    def cc_summary(self) -> str:
        if self.cc_is_valid:
            return f"{len(self.cc_allocs)} center(s) · 100%"
        return "Set allocation..."

    @rx.var
    def can_save(self) -> bool:
        return bool(
            self.je_date and self.entity_name and self.period
            and self.is_balanced
        )

    @rx.var
    def line_count(self) -> int:
        return len(self.lines)

    # ── Save ──
    def _generate_sr_number(self, client, entity_id: int) -> str:
        """Generate next JE sr_number: JE-01-202506001."""
        from datetime import datetime as dt
        try:
            parts = self.je_date.split("/")
            month = parts[1]; year = parts[2]
        except (IndexError, ValueError):
            now = dt.now(); month = f"{now.month:02d}"; year = str(now.year)
        eid = f"{entity_id:02d}"
        prefix = f"JE-{eid}-{year}{month}"
        res = client.table("transactions_data").select("sr_number").like("sr_number", f"{prefix}%").order("sr_number", desc=True).limit(1).execute()
        seq = int(res.data[0]["sr_number"][-3:]) + 1 if res.data else 1
        return f"{prefix}{seq:03d}"

    def save_je(self, as_draft: bool = False):
        if self.is_saving:
            return
        self.is_saving = True
        self.save_message = ""
        client = get_client()
        if not client:
            self.save_message = "Error: No database connection"
            self.is_saving = False
            return

        # Map entity name to id
        entity_id = None
        for e in self.entities:
            if e["name"] == self.entity_name:
                entity_id = e["id"]
                break
        if not entity_id:
            self.save_message = "Error: Please select an entity"
            self.is_saving = False
            return

        # Generate sr_number
        sr_number = self._generate_sr_number(client, entity_id)

        # Parse date
        try:
            parts = self.je_date.split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
        except (IndexError, ValueError):
            self.save_message = "Error: Invalid date format (use DD/MM/YYYY)"
            self.is_saving = False
            return

        # Build cost center JSONB
        cc_json = None
        cc_flat = {}
        if self.cc_is_valid:
            cc_json = []
            for i, a in enumerate(self.cc_allocs):
                cc_id = None
                for c in self.cost_centers:
                    if c["name"] == a["name"]:
                        cc_id = c["id"]
                        break
                cc_json.append({"id": cc_id, "name": a["name"], "pct": float(a["pct"])})
                if cc_id and i < 23:
                    cc_flat[f"cs_{i+1}_pct"] = float(a["pct"])

        # Insert lines
        rows = []
        for l in self.lines:
            dr = float(l["debit"]) if l["debit"] else 0
            cr = float(l["credit"]) if l["credit"] else 0
            if dr == 0 and cr == 0:
                continue
            # Map GL name to id
            gl_id = None
            for g in self.gl_accounts:
                if g["name"] == l["gl_name"]:
                    gl_id = g["id"]
                    break
            if not gl_id:
                continue
            row = {
                "sr_number": sr_number,
                "transaction_type": "Journal Entry",
                "date": db_date,
                "entity_id": entity_id,
                "period": self.period,
                "narration": self.narration or None,
                "document_number": self.document_number or None,
                "document_link": self.document_link or None,
                "is_draft": as_draft,
                "gl_id": gl_id,
                "name": l["name"] or None,
                "debit": dr,
                "credit": cr,
                "cost_center_allocation": cc_json,
                **cc_flat,
            }
            rows.append(row)

        if not rows:
            self.save_message = "Error: No valid line items"
            self.is_saving = False
            return

        try:
            client.table("transactions_data").insert(rows).execute()
            draft_label = " (Draft)" if as_draft else ""
            self.save_message = f"Saved {sr_number}{draft_label} — {len(rows)} lines, ₹ {fmt_inr(self.total_debit)}"
            # Reset form
            self.lines = [
                {"id": 1, "gl_name": "", "name": "", "debit": "", "credit": ""},
                {"id": 2, "gl_name": "", "name": "", "debit": "", "credit": ""},
            ]
            self.next_line_id = 3
            self.narration = ""
            self.document_number = ""
            self.document_link = ""
        except Exception as e:
            self.save_message = f"Error: {str(e)[:100]}"

        self.is_saving = False

    def save_final(self):
        self.save_je(as_draft=False)

    def save_draft(self):
        self.save_je(as_draft=True)


# ── Render helpers ──

def _line_row(item: dict, index: int) -> rx.Component:
    """Single line item row rendered by rx.foreach."""
    return rx.table.row(
        # Row number
        rx.table.cell(
            rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="'JetBrains Mono', monospace"),
            text_align="center", width="40px",
        ),
        # GL Account select
        rx.table.cell(
            rx.select(
                JEAddState.gl_name_list,
                value=item["gl_name"],
                placeholder="Select GL...",
                on_change=lambda val: JEAddState.update_line_gl(item["id"], val),
                size="2",
                width="100%",
            ),
            min_width="200px",
        ),
        # Name
        rx.table.cell(
            rx.input(
                value=item["name"],
                placeholder="Party name...",
                on_change=lambda val: JEAddState.update_line_name(item["id"], val),
                size="2",
            ),
            min_width="160px",
        ),
        # Debit
        rx.table.cell(
            rx.input(
                value=item["debit"],
                placeholder="0.00",
                on_change=lambda val: JEAddState.update_line_debit(item["id"], val),
                type="number",
                size="2",
                style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"},
            ),
            min_width="130px",
        ),
        # Credit
        rx.table.cell(
            rx.input(
                value=item["credit"],
                placeholder="0.00",
                on_change=lambda val: JEAddState.update_line_credit(item["id"], val),
                type="number",
                size="2",
                style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"},
            ),
            min_width="130px",
        ),
        # Remove
        rx.table.cell(
            rx.cond(
                JEAddState.line_count > 1,
                rx.icon_button(
                    rx.icon("x", size=14),
                    on_click=JEAddState.remove_line(item["id"]),
                    variant="ghost",
                    color_scheme="red",
                    size="1",
                ),
                rx.fragment(),
            ),
            text_align="center", width="40px",
        ),
    )


def _cc_row(alloc: dict, index: int) -> rx.Component:
    """Cost center allocation row."""
    return rx.table.row(
        rx.table.cell(
            rx.select(
                JEAddState.cc_name_list,
                value=alloc["name"],
                placeholder="Select...",
                on_change=lambda val: JEAddState.update_cc_name(index, val),
                size="2",
                width="100%",
            ),
        ),
        rx.table.cell(
            rx.input(
                value=alloc["pct"],
                placeholder="0",
                on_change=lambda val: JEAddState.update_cc_pct(index, val),
                type="number",
                size="2",
                style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"},
            ),
            width="100px",
        ),
        rx.table.cell(
            rx.icon_button(
                rx.icon("x", size=14),
                on_click=JEAddState.remove_cc_row(index),
                variant="ghost",
                color_scheme="red",
                size="1",
            ),
            width="40px", text_align="center",
        ),
    )


def je_add_page() -> rx.Component:
    return layout(rx.box(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.box(
                    rx.text("JE", font_weight="700", font_size="11px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg="linear-gradient(135deg, #4F6EF7, #6E56CF)",
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.heading("New Journal Entry", size="4"),
                    rx.text("transaction_type: Journal Entry", font_size="11px", color="#9CA3AF"),
                ),
                spacing="3",
            ),
            rx.cond(
                JEAddState.save_message != "",
                rx.badge(JEAddState.save_message, color_scheme=rx.cond(JEAddState.save_message.contains("Error"), "red", "green"), size="2"),
                rx.fragment(),
            ),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),

        rx.box(
            # ── Header section ──
            rx.box(
                rx.text("JOURNAL ENTRY HEADER", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(
                    # Date
                    rx.box(
                        rx.text("Date", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.input(value=JEAddState.je_date, on_change=JEAddState.set_je_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"),
                        flex="1",
                    ),
                    # Entity
                    rx.box(
                        rx.text("Entity *", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.select(JEAddState.entity_name_list, value=JEAddState.entity_name, placeholder="Select entity...", on_change=JEAddState.set_entity_name, size="2", margin_top="4px", width="100%"),
                        flex="1",
                    ),
                    # Period
                    rx.box(
                        rx.text("Period *", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.select(JEAddState.periods, value=JEAddState.period, placeholder="Select period...", on_change=JEAddState.set_period, size="2", margin_top="4px", width="100%"),
                        flex="1",
                    ),
                    # Narration
                    rx.box(
                        rx.text("Narration", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.input(value=JEAddState.narration, on_change=JEAddState.set_narration, placeholder="Purpose of entry...", size="2", margin_top="4px"),
                        flex="1.5",
                    ),
                    spacing="4", width="100%",
                ),
                rx.hstack(
                    # Document Number
                    rx.box(
                        rx.text("Document Number", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.input(value=JEAddState.document_number, on_change=JEAddState.set_document_number, placeholder="e.g. DOC-001", size="2", margin_top="4px"),
                        flex="1",
                    ),
                    # Document Link
                    rx.box(
                        rx.text("Document Link", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.input(value=JEAddState.document_link, on_change=JEAddState.set_document_link, placeholder="URL or reference...", size="2", margin_top="4px"),
                        flex="1",
                    ),
                    # Cost Center
                    rx.box(
                        rx.text("Cost Center", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.button(
                            JEAddState.cc_summary,
                            on_click=JEAddState.open_cc_modal,
                            variant=rx.cond(JEAddState.cc_is_valid, "solid", "outline"),
                            color_scheme=rx.cond(JEAddState.cc_is_valid, "green", "gray"),
                            size="2", margin_top="4px", width="100%",
                        ),
                        flex="1",
                    ),
                    rx.box(flex="1.5"),  # spacer
                    spacing="4", width="100%", margin_top="12px",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB",
                padding="20px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px",
            ),

            # ── Line items ──
            rx.box(
                rx.hstack(
                    rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em"),
                    rx.button("+ Add Line", on_click=JEAddState.add_line, variant="ghost", color_scheme="blue", size="1"),
                    justify="between", padding="14px 24px", border_bottom="1px solid #E2E5EB",
                ),
                rx.box(
                    rx.table.root(
                        rx.table.header(
                            rx.table.row(
                                rx.table.column_header_cell("#", width="40px", text_align="center"),
                                rx.table.column_header_cell("GL Account *", min_width="200px"),
                                rx.table.column_header_cell("Name", min_width="160px"),
                                rx.table.column_header_cell("Debit (₹)", min_width="130px", text_align="right"),
                                rx.table.column_header_cell("Credit (₹)", min_width="130px", text_align="right"),
                                rx.table.column_header_cell("", width="40px"),
                            ),
                        ),
                        rx.table.body(
                            rx.foreach(JEAddState.lines, lambda item, idx: _line_row(item, idx)),
                        ),
                        width="100%",
                    ),
                    overflow_x="auto", padding="0 24px 16px",
                ),
                # Totals row
                rx.hstack(
                    rx.text("Total:", font_weight="700", font_size="13px"),
                    rx.spacer(),
                    rx.box(
                        rx.text("Debit: ₹ ", JEAddState.total_debit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="160px",
                    ),
                    rx.box(
                        rx.text("Credit: ₹ ", JEAddState.total_credit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="160px",
                    ),
                    rx.box(width="40px"),
                    padding="12px 24px", border_top="2px solid #E2E5EB", bg="#F7F8FA",
                ),
                # Balance indicator
                rx.hstack(
                    rx.cond(
                        JEAddState.is_balanced,
                        rx.badge(rx.icon("check", size=12), " Balanced", color_scheme="green", size="2"),
                        rx.badge(JEAddState.balance_diff, color_scheme="red", size="2"),
                    ),
                    rx.spacer(),
                    rx.text(JEAddState.amount_words, font_size="12px", color="#6B7280", font_style="italic"),
                    padding="8px 24px", border_top="1px solid #E2E5EB",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB",
                box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px", overflow="hidden",
            ),

            # ── Action buttons ──
            rx.hstack(
                rx.spacer(),
                rx.button("Save as Draft", on_click=JEAddState.save_draft, variant="outline", size="2", disabled=rx.cond(JEAddState.can_save, False, True)),
                rx.button("Save", on_click=JEAddState.save_final, size="2", color_scheme="blue", disabled=rx.cond(JEAddState.can_save, False, True)),
                spacing="3",
            ),

            max_width="1200px", margin="0 auto", padding="24px 28px 60px",
        ),

        # ── Cost Center Modal ──
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Cost Center Allocation"),
                rx.alert_dialog.description(
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Cost Center"),
                                    rx.table.column_header_cell("%", width="100px", text_align="right"),
                                    rx.table.column_header_cell("", width="40px"),
                                ),
                            ),
                            rx.table.body(
                                rx.foreach(JEAddState.cc_allocs, lambda alloc, idx: _cc_row(alloc, idx)),
                            ),
                            width="100%",
                        ),
                        rx.hstack(
                            rx.button("+ Add Row", on_click=JEAddState.add_cc_row, variant="ghost", size="1", color_scheme="blue"),
                            rx.spacer(),
                            rx.text("Total: ", JEAddState.cc_total_pct, "%", font_weight="700", font_size="13px",
                                    color=rx.cond(JEAddState.cc_is_valid, "#30A46C", "#E5484D"),
                                    font_family="'JetBrains Mono', monospace"),
                            margin_top="12px",
                        ),
                    ),
                ),
                rx.hstack(
                    rx.button("Cancel", on_click=JEAddState.close_cc_modal, variant="outline", size="2"),
                    rx.button("Save", on_click=JEAddState.close_cc_modal, size="2", color_scheme="green", disabled=rx.cond(JEAddState.cc_is_valid, False, True)),
                    spacing="3", justify="end", margin_top="16px",
                ),
                on_escape_key_down=JEAddState.close_cc_modal,
            ),
            open=JEAddState.show_cc_modal,
            on_open_change=lambda v: JEAddState.close_cc_modal(),
        ),

        min_height="100vh", bg="#F7F8FA", on_mount=JEAddState.load_data,
    ))
