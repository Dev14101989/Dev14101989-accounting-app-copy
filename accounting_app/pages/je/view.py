"""JE View page — read-only view of a Journal Entry."""
import json
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words


class JEViewState(rx.State):
    # Loaded JE identifier
    sr_number: str = ""

    # Header
    je_date: str = ""
    entity_name: str = ""
    period: str = ""
    narration: str = ""
    document_number: str = ""
    document_link: str = ""
    is_draft: str = "No"

    # Void
    is_void: str = "No"
    void_comment: str = ""
    void_date: str = ""

    # Lines
    lines: list[dict] = []

    # Cost center
    cc_allocs: list[dict] = []

    # Linked transactions
    linked_txns: list[dict] = []

    # Load state
    load_message: str = ""

    def load_data(self):
        client = get_client()
        if not client:
            self.load_message = "Error: No database connection"
            return

        params = self.router.page.params
        sr = params.get("sr", "")
        if not sr:
            self.load_message = "Error: No sr_number provided. Use /je/view?sr=JE-01-202506001"
            return
        self.sr_number = sr
        self._load_je_data(client, sr)

    def _load_je_data(self, client, sr: str):
        res = client.table("transactions_data").select(
            "*, entity:entity_id(name), gl:gl_id(name)"
        ).eq("sr_number", sr).eq("transaction_type", "Journal Entry").execute()
        rows = res.data or []
        if not rows:
            self.load_message = f"Error: JE {sr} not found"
            return

        # Header from first row
        first = rows[0]
        entity_name = ""
        if first.get("entity") and isinstance(first["entity"], dict):
            entity_name = first["entity"].get("name", "")
        dt = str(first.get("date", ""))
        if "-" in dt:
            parts = dt.split("-")
            self.je_date = f"{parts[2]}/{parts[1]}/{parts[0]}"
        else:
            self.je_date = dt
        self.entity_name = entity_name
        self.period = first.get("period", "")
        self.narration = first.get("narration", "") or ""
        self.document_number = first.get("document_number", "") or ""
        self.document_link = first.get("document_link", "") or ""
        self.is_draft = "Yes" if first.get("is_draft") else "No"
        self.is_void = "Yes" if first.get("is_void") else "No"
        self.void_comment = first.get("void_comment", "") or ""
        vd = first.get("void_date")
        if vd:
            vd_str = str(vd)
            if "-" in vd_str:
                p = vd_str.split("-")
                self.void_date = f"{p[2]}/{p[1]}/{p[0]}"
            else:
                self.void_date = vd_str
        else:
            self.void_date = ""

        # Cost center from first row
        cc = first.get("cost_center_allocation")
        if cc and isinstance(cc, list):
            self.cc_allocs = [{"name": a.get("name", ""), "pct": str(a.get("pct", ""))} for a in cc]
        else:
            self.cc_allocs = []

        # Linked transactions
        linked = first.get("linked_transaction_number") or []
        if isinstance(linked, str):
            try: linked = json.loads(linked)
            except: linked = []
        if linked:
            linked_details = []
            for linked_sr in linked:
                lres = client.table("transactions_data").select(
                    "sr_number, transaction_type, date, name, debit, credit"
                ).eq("sr_number", linked_sr).limit(10).execute()
                if lres.data:
                    lr = lres.data[0]
                    raw_date = str(lr.get("date", ""))
                    if "-" in raw_date and len(raw_date) == 10:
                        dp = raw_date.split("-")
                        ld = f"{dp[2]}/{dp[1]}/{dp[0]}"
                    else:
                        ld = raw_date
                    amt = sum(float(row.get("debit", 0) or 0) for row in lres.data)
                    linked_details.append({
                        "sr_number": linked_sr,
                        "txn_type": lr.get("transaction_type", ""),
                        "date": ld,
                        "name": lr.get("name", "") or "",
                        "amount_fmt": fmt_inr(amt),
                    })
            self.linked_txns = linked_details
        else:
            self.linked_txns = []

        # Lines
        lines = []
        for r in rows:
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            lines.append({
                "gl_name": gl_name,
                "name": r.get("name", "") or "",
                "debit": dr,
                "credit": cr,
                "debit_fmt": fmt_inr(dr) if dr > 0 else "",
                "credit_fmt": fmt_inr(cr) if cr > 0 else "",
                "has_debit": "yes" if dr > 0 else "no",
                "has_credit": "yes" if cr > 0 else "no",
            })
        self.lines = lines
        self.load_message = ""

    def go_edit(self):
        return rx.redirect(f"/je/edit?sr={self.sr_number}")

    def go_copy(self):
        return rx.redirect(f"/je/add?copy={self.sr_number}")

    # ── Computed vars ──
    @rx.var
    def total_debit(self) -> float:
        t = 0.0
        for l in self.lines:
            try:
                t += float(l["debit"]) if l["debit"] else 0
            except:
                pass
        return t

    @rx.var
    def total_credit(self) -> float:
        t = 0.0
        for l in self.lines:
            try:
                t += float(l["credit"]) if l["credit"] else 0
            except:
                pass
        return t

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
        d = self.total_debit - self.total_credit
        return "Balanced" if abs(d) < 0.01 else f"Difference: ₹ {fmt_inr(abs(d))}"

    @rx.var
    def amount_words(self) -> str:
        return num_to_words(self.total_debit)

    @rx.var
    def void_active(self) -> bool:
        return self.is_void == "Yes"

    @rx.var
    def draft_active(self) -> bool:
        return self.is_draft == "Yes"

    @rx.var
    def has_cc(self) -> bool:
        return len(self.cc_allocs) > 0

    @rx.var
    def has_doc_link(self) -> bool:
        return self.document_link != ""

    @rx.var
    def has_linked_txns(self) -> bool:
        return len(self.linked_txns) > 0

    @rx.var
    def cc_summary(self) -> str:
        if not self.cc_allocs:
            return "None"
        return f"{len(self.cc_allocs)} center(s)"


# ── Render helpers ──

def _field(label: str, value) -> rx.Component:
    return rx.box(
        rx.text(label, font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
        rx.text(value, font_size="14px", font_weight="500", margin_top="4px", min_height="20px"),
        flex="1",
    )


def _view_line_row(line: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(
            rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"),
            text_align="center",
        ),
        rx.table.cell(rx.text(line["gl_name"], font_size="13px", font_weight="500")),
        rx.table.cell(rx.text(line["name"], font_size="13px", color="#5C6475")),
        rx.table.cell(
            rx.cond(
                line["has_debit"] == "yes",
                rx.text("₹ ", line["debit_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"),
                rx.text("—", color="#CBD5E1"),
            ),
            text_align="right",
        ),
        rx.table.cell(
            rx.cond(
                line["has_credit"] == "yes",
                rx.text("₹ ", line["credit_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"),
                rx.text("—", color="#CBD5E1"),
            ),
            text_align="right",
        ),
    )


def _cc_row(alloc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(alloc["name"], font_size="13px", font_weight="500")),
        rx.table.cell(rx.text(alloc["pct"], "%", font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"), text_align="right"),
    )


def _linked_txn_row(t: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(t["sr_number"], font_size="13px", font_weight="500", font_family="'JetBrains Mono', monospace")),
        rx.table.cell(rx.badge(t["txn_type"], color_scheme="blue", size="1", variant="soft")),
        rx.table.cell(rx.text(t["date"], font_size="13px")),
        rx.table.cell(rx.text("\u20b9 ", t["amount_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"), text_align="right"),
        rx.table.cell(rx.text(t["name"], font_size="13px", color="#5C6475")),
    )


def je_view_page() -> rx.Component:
    return layout(rx.box(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.link(rx.icon_button(rx.icon("arrow-left", size=16), variant="ghost", size="1"), href="/je/list"),
                rx.box(
                    rx.text("JE", font_weight="700", font_size="11px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg=rx.cond(JEViewState.void_active, "#DC2626", "linear-gradient(135deg, #4361EE, #7C3AED)"),
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.hstack(
                        rx.heading("View Journal Entry", size="4"),
                        rx.cond(JEViewState.void_active, rx.badge("VOID", color_scheme="red", size="2"), rx.fragment()),
                        rx.cond(JEViewState.draft_active, rx.badge("DRAFT", color_scheme="yellow", size="2"), rx.fragment()),
                        spacing="2",
                    ),
                    rx.text(JEViewState.sr_number, font_size="11px", color="#94A3B8", font_family="'JetBrains Mono', monospace"),
                ),
                spacing="3",
            ),
            rx.hstack(
                rx.button("Edit", on_click=JEViewState.go_edit, variant="outline", size="2"),
                rx.button("Copy", on_click=JEViewState.go_copy, variant="outline", color_scheme="green", size="2"),
                spacing="2",
            ),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),

        rx.cond(
            JEViewState.load_message != "",
            rx.box(
                rx.badge(JEViewState.load_message, color_scheme="red", size="2"),
                padding="24px 28px",
            ),
            rx.fragment(),
        ),

        rx.box(
            # ── Header section ──
            rx.box(
                rx.text("JOURNAL ENTRY HEADER", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(
                    _field("Date", JEViewState.je_date),
                    _field("Entity", JEViewState.entity_name),
                    _field("Period", JEViewState.period),
                    rx.box(
                        rx.text("Narration", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.text(JEViewState.narration, font_size="14px", font_weight="500", margin_top="4px", min_height="20px"),
                        flex="1.5",
                    ),
                    spacing="4", width="100%",
                ),
                rx.hstack(
                    _field("Document Number", JEViewState.document_number),
                    rx.box(
                        rx.text("Document Link", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.cond(
                            JEViewState.has_doc_link,
                            rx.link(rx.text(JEViewState.document_link, font_size="14px", font_weight="500", color="#4361EE", text_decoration="underline", margin_top="4px"), href=JEViewState.document_link, is_external=True),
                            rx.text("—", font_size="14px", color="#CBD5E1", margin_top="4px"),
                        ),
                        flex="1",
                    ),
                    rx.box(
                        rx.text("Cost Center", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.text(JEViewState.cc_summary, font_size="14px", font_weight="500", margin_top="4px"),
                        flex="1",
                    ),
                    rx.box(flex="1.5"),
                    spacing="4", width="100%", margin_top="12px",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE",
                padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px",
            ),

            # ── Void section (only if void) ──
            rx.cond(
                JEViewState.void_active,
                rx.box(
                    rx.text("VOID INFORMATION", font_size="11px", font_weight="700", color="#DC2626", letter_spacing="0.08em", margin_bottom="16px"),
                    rx.hstack(
                        _field("Void Status", "Yes"),
                        rx.box(
                            rx.text("Void Comment", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                            rx.text(JEViewState.void_comment, font_size="14px", font_weight="500", margin_top="4px", min_height="20px"),
                            flex="1.5",
                        ),
                        _field("Void Date", JEViewState.void_date),
                        spacing="4", width="100%",
                    ),
                    bg="#FFF8F8", border_radius="12px", border="1px solid #FECDD3",
                    padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px",
                ),
                rx.fragment(),
            ),

            # ── Line items ──
            rx.box(
                rx.hstack(
                    rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                    padding="14px 24px", border_bottom="1px solid #E1E5EE",
                ),
                rx.box(
                    rx.table.root(
                        rx.table.header(
                            rx.table.row(
                                rx.table.column_header_cell("#", width="40px", text_align="center"),
                                rx.table.column_header_cell("GL Account", min_width="200px"),
                                rx.table.column_header_cell("Name", min_width="160px"),
                                rx.table.column_header_cell("Debit (₹)", min_width="130px", text_align="right"),
                                rx.table.column_header_cell("Credit (₹)", min_width="130px", text_align="right"),
                            ),
                        ),
                        rx.table.body(
                            rx.foreach(JEViewState.lines, lambda line, idx: _view_line_row(line, idx)),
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
                        rx.text("Debit: ₹ ", JEViewState.total_debit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="160px",
                    ),
                    rx.box(
                        rx.text("Credit: ₹ ", JEViewState.total_credit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="160px",
                    ),
                    padding="12px 24px", border_top="2px solid #E1E5EE", bg="#F8FAFC",
                ),
                # Balance indicator
                rx.hstack(
                    rx.cond(
                        JEViewState.is_balanced,
                        rx.badge(rx.icon("check", size=12), " Balanced", color_scheme="green", size="2"),
                        rx.badge(JEViewState.balance_diff, color_scheme="red", size="2"),
                    ),
                    rx.spacer(),
                    rx.text(JEViewState.amount_words, font_size="12px", color="#5C6475", font_style="italic"),
                    padding="8px 24px", border_top="1px solid #E1E5EE",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE",
                box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
            ),

            # ── Cost Center details (only if present) ──
            rx.cond(
                JEViewState.has_cc,
                rx.box(
                    rx.hstack(
                        rx.text("COST CENTER ALLOCATION", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                        padding="14px 24px", border_bottom="1px solid #E1E5EE",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("#", width="40px", text_align="center"),
                                    rx.table.column_header_cell("Cost Center"),
                                    rx.table.column_header_cell("Allocation %", text_align="right"),
                                ),
                            ),
                            rx.table.body(
                                rx.foreach(JEViewState.cc_allocs, lambda a, i: _cc_row(a, i)),
                            ),
                            width="100%",
                        ),
                        padding="0 24px 16px",
                    ),
                    bg="white", border_radius="12px", border="1px solid #E1E5EE",
                    box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
                ),
                rx.fragment(),
            ),

            # ── Linked Transactions (only if present) ──
            rx.cond(
                JEViewState.has_linked_txns,
                rx.box(
                    rx.hstack(
                        rx.text("LINKED TRANSACTIONS", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                        padding="14px 24px", border_bottom="1px solid #E1E5EE",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("#", width="40px", text_align="center"),
                                    rx.table.column_header_cell("Sr No."),
                                    rx.table.column_header_cell("Type"),
                                    rx.table.column_header_cell("Date"),
                                    rx.table.column_header_cell("Amount", text_align="right"),
                                    rx.table.column_header_cell("Name"),
                                ),
                            ),
                            rx.table.body(
                                rx.foreach(JEViewState.linked_txns, lambda t, i: _linked_txn_row(t, i)),
                            ),
                            width="100%",
                        ),
                        padding="0 24px 16px",
                    ),
                    bg="white", border_radius="12px", border="1px solid #E1E5EE",
                    box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
                ),
                rx.fragment(),
            ),

            # ── Bottom actions ──
            rx.hstack(
                rx.link(rx.button("Back to List", variant="outline", size="2"), href="/je/list"),
                rx.spacer(),
                rx.button("Edit", on_click=JEViewState.go_edit, variant="outline", size="2"),
                rx.button("Copy", on_click=JEViewState.go_copy, variant="outline", color_scheme="green", size="2"),
                spacing="3",
            ),

            max_width="1200px", margin="0 auto", padding="24px 28px 60px",
        ),

        min_height="100vh", bg="#F4F6F9", on_mount=JEViewState.load_data,
    ))
