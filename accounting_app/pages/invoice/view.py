"""Sales Invoice View page — read-only view of a Sales Invoice."""
import json
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words


class InvViewState(rx.State):
    # Loaded identifier
    sr_number: str = ""

    # Header
    inv_date: str = ""
    entity_name: str = ""
    customer_name: str = ""
    period: str = ""
    narration: str = ""
    document_number: str = ""
    document_link: str = ""
    terms: str = ""
    gst_number: str = ""
    currency: str = "INR"
    exchange_rate: str = "1"
    cgst_rate: str = ""
    sgst_rate: str = ""
    igst_rate: str = ""
    tds_section: str = ""
    cost_center_name: str = ""
    is_draft: str = "No"

    # Void
    is_void: str = "No"
    void_comment: str = ""
    void_date: str = ""

    # Lines (revenue line items)
    lines: list[dict] = []

    # GL Impact rows (all rows including auto-generated)
    gl_rows: list[dict] = []

    # Invoice-level TDS/ded derived from GL rows
    inv_tds: float = 0.0
    inv_ded: float = 0.0
    inv_net: float = 0.0
    ded_rows: list[dict] = []
    show_gl_impact: bool = False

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
            self.load_message = "Error: No sr_number provided. Use /invoice/view?sr=..."
            return
        self.sr_number = sr
        self._load_inv_data(client, sr)

    def _load_inv_data(self, client, sr: str):
        res = client.table("transactions_data").select(
            "*, entity:entity_id(name), gl:gl_id(name)"
        ).eq("sr_number", sr).eq("transaction_type", "Invoice").execute()
        rows = res.data or []
        if not rows:
            self.load_message = f"Error: Invoice {sr} not found"
            return

        # Header from first row
        first = rows[0]
        entity_name = ""
        if first.get("entity") and isinstance(first["entity"], dict):
            entity_name = first["entity"].get("name", "")
        dt = str(first.get("date", ""))
        if "-" in dt:
            parts = dt.split("-")
            self.inv_date = f"{parts[2]}/{parts[1]}/{parts[0]}"
        else:
            self.inv_date = dt
        self.entity_name = entity_name
        self.customer_name = first.get("name", "") or ""
        self.period = first.get("period", "")
        self.narration = first.get("narration", "") or ""
        self.document_number = first.get("document_number", "") or ""
        self.document_link = first.get("document_link", "") or ""
        self.currency = first.get("currency", "INR") or "INR"
        er = first.get("exchange_rate", 1)
        self.exchange_rate = str(er) if er else "1"
        self.cgst_rate = str(first.get("cgst_rate", 0) or "")
        self.sgst_rate = str(first.get("sgst_rate", 0) or "")
        self.igst_rate = str(first.get("igst_rate", 0) or "")
        self.tds_section = first.get("tds_section", "") or ""
        self.terms = first.get("terms", "") or ""
        self.gst_number = first.get("gst_number", "") or ""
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
        self.cost_center_name = ", ".join(a.get("name", "") for a in self.cc_allocs) if self.cc_allocs else ""

        # Linked transactions
        linked = first.get("linked_transaction_number") or []
        if isinstance(linked, str):
            try:
                linked = json.loads(linked)
            except Exception:
                linked = []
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

        # Build GL impact rows (ALL rows with debit/credit)
        gl_rows = []
        for r in rows:
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            if dr > 0 or cr > 0:
                gl_rows.append({
                    "gl_name": gl_name,
                    "name": r.get("name", "") or "",
                    "debit": dr,
                    "credit": cr,
                    "debit_fmt": fmt_inr(dr) if dr > 0 else "",
                    "credit_fmt": fmt_inr(cr) if cr > 0 else "",
                    "has_debit": "yes" if dr > 0 else "no",
                    "has_credit": "yes" if cr > 0 else "no",
                })
        self.gl_rows = gl_rows

        # Build line items (revenue/credit rows, excluding auto-generated GST/TDS rows)
        gl_skip = {"GST Output CGST", "GST Output SGST", "GST Output IGST",
                    "TDS Receivable", "Other Deductions", "Discount Given"}
        lines = []
        for r in rows:
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            if gl_name in gl_skip:
                continue
            cr = float(r.get("credit", 0) or 0)
            base = float(r.get("amount_base_currency", 0) or 0)
            basic_inr = float(r.get("basic_amount_inr", 0) or 0)
            if cr <= 0 or basic_inr <= 0:
                continue
            cgst_r = float(r.get("cgst_rate", 0) or 0)
            sgst_r = float(r.get("sgst_rate", 0) or 0)
            igst_r = float(r.get("igst_rate", 0) or 0)
            gst_amt = basic_inr * (cgst_r + sgst_r + igst_r) / 100
            gross = basic_inr + gst_amt
            lines.append({
                "gl_name": gl_name,
                "base_amt": base,
                "basic_inr": basic_inr,
                "gst_amt": gst_amt,
                "gross_amt": gross,
                "base_fmt": fmt_inr(base),
                "basic_inr_fmt": fmt_inr(basic_inr),
                "gst_fmt": fmt_inr(gst_amt),
                "gross_fmt": fmt_inr(gross),
            })
        self.lines = lines

        # Derive invoice-level TDS, deductions, net from GL rows
        customer_name = self.customer_name
        line_gl_names = {l["gl_name"] for l in lines}
        self.inv_tds = sum(r["debit"] for r in gl_rows if r["gl_name"] == "TDS Receivable")
        self.inv_net = sum(r["debit"] for r in gl_rows if r["gl_name"] == customer_name)
        # Deductions: rows not in skip set, not customer, not revenue lines
        ded_skip = gl_skip | {customer_name} | line_gl_names
        ded_total = 0.0
        for r in gl_rows:
            if r["gl_name"] in ded_skip:
                continue
            if r["debit"] > 0:
                ded_total += r["debit"]
            elif r["credit"] > 0:
                ded_total -= r["credit"]
        self.inv_ded = ded_total

        # Build deduction detail rows
        ded_detail = []
        for r in rows:
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            if gl_name in ded_skip:
                continue
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            bi = float(r.get("basic_amount_inr", 0) or 0)
            if dr > 0:
                ded_detail.append({"gl_name": gl_name, "amount_fmt": fmt_inr(dr), "is_negative": "no"})
            elif cr > 0 and bi <= 0:
                ded_detail.append({"gl_name": gl_name, "amount_fmt": fmt_inr(cr), "is_negative": "yes"})
        self.ded_rows = ded_detail

        self.load_message = ""

    def toggle_gl_impact(self):
        self.show_gl_impact = not self.show_gl_impact

    def go_edit(self):
        return rx.redirect(f"/invoice/edit?sr={self.sr_number}")

    def go_copy(self):
        return rx.redirect(f"/invoice/add?copy={self.sr_number}")

    # ── Computed vars ──
    @rx.var
    def total_base(self) -> float:
        t = 0.0
        for l in self.lines:
            try:
                t += float(l["base_amt"]) if l["base_amt"] else 0
            except Exception:
                pass
        return t

    @rx.var
    def total_basic_inr(self) -> float:
        t = 0.0
        for l in self.lines:
            try:
                t += float(l["basic_inr"]) if l["basic_inr"] else 0
            except Exception:
                pass
        return t

    @rx.var
    def total_gst(self) -> float:
        t = 0.0
        for l in self.lines:
            try:
                t += float(l["gst_amt"]) if l["gst_amt"] else 0
            except Exception:
                pass
        return t

    @rx.var
    def total_gross(self) -> float:
        t = 0.0
        for l in self.lines:
            try:
                t += float(l["gross_amt"]) if l["gross_amt"] else 0
            except Exception:
                pass
        return t

    @rx.var
    def total_tds(self) -> float:
        return self.inv_tds

    @rx.var
    def total_ded(self) -> float:
        return self.inv_ded

    @rx.var
    def total_net(self) -> float:
        return self.inv_net

    @rx.var
    def total_base_fmt(self) -> str:
        return fmt_inr(self.total_base)

    @rx.var
    def total_basic_inr_fmt(self) -> str:
        return fmt_inr(self.total_basic_inr)

    @rx.var
    def total_gst_fmt(self) -> str:
        return fmt_inr(self.total_gst)

    @rx.var
    def total_gross_fmt(self) -> str:
        return fmt_inr(self.total_gross)

    @rx.var
    def total_tds_fmt(self) -> str:
        return fmt_inr(self.inv_tds) if self.inv_tds > 0 else ""

    @rx.var
    def total_ded_fmt(self) -> str:
        return fmt_inr(abs(self.inv_ded)) if abs(self.inv_ded) > 0.01 else ""

    @rx.var
    def has_deductions(self) -> bool:
        return len(self.ded_rows) > 0

    @rx.var
    def total_net_fmt(self) -> str:
        return fmt_inr(self.inv_net)

    @rx.var
    def net_amount_words(self) -> str:
        return num_to_words(self.inv_net)

    @rx.var
    def gl_total_debit(self) -> float:
        t = 0.0
        for r in self.gl_rows:
            try:
                t += float(r["debit"]) if r["debit"] else 0
            except Exception:
                pass
        return t

    @rx.var
    def gl_total_credit(self) -> float:
        t = 0.0
        for r in self.gl_rows:
            try:
                t += float(r["credit"]) if r["credit"] else 0
            except Exception:
                pass
        return t

    @rx.var
    def gl_total_debit_fmt(self) -> str:
        return fmt_inr(self.gl_total_debit)

    @rx.var
    def gl_total_credit_fmt(self) -> str:
        return fmt_inr(self.gl_total_credit)

    @rx.var
    def gl_is_balanced(self) -> bool:
        return abs(self.gl_total_debit - self.gl_total_credit) < 0.01 and self.gl_total_debit > 0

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

    @rx.var
    def has_gst_rates(self) -> bool:
        for v in [self.cgst_rate, self.sgst_rate, self.igst_rate]:
            try:
                if v and float(v) > 0:
                    return True
            except Exception:
                pass
        return False

    @rx.var
    def gst_rates_display(self) -> str:
        parts = []
        if self.cgst_rate and self.cgst_rate != "0":
            parts.append(f"CGST {self.cgst_rate}%")
        if self.sgst_rate and self.sgst_rate != "0":
            parts.append(f"SGST {self.sgst_rate}%")
        if self.igst_rate and self.igst_rate != "0":
            parts.append(f"IGST {self.igst_rate}%")
        return " + ".join(parts) if parts else "—"

    @rx.var
    def exchange_display(self) -> str:
        if self.currency.upper() == "INR":
            return "1.00"
        return self.exchange_rate


# ── Render helpers ──

ACCENT = "#059669"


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
        rx.table.cell(
            rx.text("\u20b9 ", line["base_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace"),
            text_align="right",
        ),
        rx.table.cell(
            rx.text("\u20b9 ", line["basic_inr_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace"),
            text_align="right",
        ),
        rx.table.cell(
            rx.text("\u20b9 ", line["gst_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace"),
            text_align="right",
        ),
        rx.table.cell(
            rx.text("\u20b9 ", line["gross_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace"),
            text_align="right",
        ),
    )


def _gl_impact_row(row: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(
            rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"),
            text_align="center",
        ),
        rx.table.cell(rx.text(row["gl_name"], font_size="13px", font_weight="500")),
        rx.table.cell(rx.text(row["name"], font_size="13px", color="#5C6475")),
        rx.table.cell(
            rx.cond(
                row["has_debit"] == "yes",
                rx.text("\u20b9 ", row["debit_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"),
                rx.text("\u2014", color="#CBD5E1"),
            ),
            text_align="right",
        ),
        rx.table.cell(
            rx.cond(
                row["has_credit"] == "yes",
                rx.text("\u20b9 ", row["credit_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"),
                rx.text("\u2014", color="#CBD5E1"),
            ),
            text_align="right",
        ),
    )


def _ded_detail_row(d: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(d["gl_name"], font_size="13px", font_weight="500")),
        rx.table.cell(rx.text("\u20b9 ", d["amount_fmt"], font_size="13px", font_family="'JetBrains Mono', monospace", font_weight="500"), text_align="right"),
        rx.table.cell(
            rx.cond(d["is_negative"] == "yes",
                rx.text("Credit", font_size="11px", color="#059669"),
                rx.text("Debit", font_size="11px", color="#DC2626"),
            ),
            width="80px",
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


def inv_view_page() -> rx.Component:
    return layout(rx.box(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.link(rx.icon_button(rx.icon("arrow-left", size=16), variant="ghost", size="1"), href="/invoice/list"),
                rx.box(
                    rx.text("SI", font_weight="700", font_size="11px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg=rx.cond(InvViewState.void_active, "#DC2626", ACCENT),
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.hstack(
                        rx.heading("View Sales Invoice", size="4"),
                        rx.cond(InvViewState.void_active, rx.badge("VOID", color_scheme="red", size="2"), rx.fragment()),
                        rx.cond(InvViewState.draft_active, rx.badge("DRAFT", color_scheme="yellow", size="2"), rx.fragment()),
                        spacing="2",
                    ),
                    rx.text(InvViewState.sr_number, font_size="11px", color="#94A3B8", font_family="'JetBrains Mono', monospace"),
                ),
                spacing="3",
            ),
            rx.hstack(
                rx.button("Edit", on_click=InvViewState.go_edit, variant="outline", size="2"),
                rx.button("Copy", on_click=InvViewState.go_copy, variant="outline", color_scheme="green", size="2"),
                spacing="2",
            ),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),

        rx.cond(
            InvViewState.load_message != "",
            rx.box(
                rx.badge(InvViewState.load_message, color_scheme="red", size="2"),
                padding="24px 28px",
            ),
            rx.fragment(),
        ),

        rx.box(
            # ── Header section ──
            rx.box(
                rx.text("SALES INVOICE HEADER", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em", margin_bottom="16px"),
                # Row 1: Date, Entity, Customer, Period
                rx.hstack(
                    _field("Date", InvViewState.inv_date),
                    _field("Entity", InvViewState.entity_name),
                    _field("Customer", InvViewState.customer_name),
                    _field("Period", InvViewState.period),
                    spacing="4", width="100%",
                ),
                # Row 2: Narration (wider)
                rx.hstack(
                    rx.box(
                        rx.text("Narration", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.text(InvViewState.narration, font_size="14px", font_weight="500", margin_top="4px", min_height="20px"),
                        flex="2",
                    ),
                    spacing="4", width="100%", margin_top="12px",
                ),
                # Row 3: Doc Number, Doc Link, Terms, GST No
                rx.hstack(
                    _field("Invoice Number", InvViewState.document_number),
                    rx.box(
                        rx.text("Document Link", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.cond(
                            InvViewState.has_doc_link,
                            rx.link(rx.text(InvViewState.document_link, font_size="14px", font_weight="500", color=ACCENT, text_decoration="underline", margin_top="4px"), href=InvViewState.document_link, is_external=True),
                            rx.text("\u2014", font_size="14px", color="#CBD5E1", margin_top="4px"),
                        ),
                        flex="1",
                    ),
                    _field("Terms", InvViewState.terms),
                    _field("GST No", InvViewState.gst_number),
                    spacing="4", width="100%", margin_top="12px",
                ),
                # Row 4: Currency, Exchange Rate, GST Rates, TDS Section, Cost Center
                rx.hstack(
                    _field("Currency", InvViewState.currency),
                    _field("Exchange Rate", InvViewState.exchange_display),
                    rx.box(
                        rx.text("GST Rates", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.hstack(
                            rx.cond(
                                InvViewState.cgst_rate != "",
                                rx.badge(rx.text("CGST ", InvViewState.cgst_rate, "%"), color_scheme="green", size="1", variant="soft"),
                                rx.fragment(),
                            ),
                            rx.cond(
                                InvViewState.sgst_rate != "",
                                rx.badge(rx.text("SGST ", InvViewState.sgst_rate, "%"), color_scheme="green", size="1", variant="soft"),
                                rx.fragment(),
                            ),
                            rx.cond(
                                InvViewState.igst_rate != "",
                                rx.badge(rx.text("IGST ", InvViewState.igst_rate, "%"), color_scheme="green", size="1", variant="soft"),
                                rx.fragment(),
                            ),
                            spacing="1", margin_top="4px",
                        ),
                        flex="1",
                    ),
                    _field("TDS Section", InvViewState.tds_section),
                    rx.box(
                        rx.text("Cost Center", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                        rx.text(InvViewState.cc_summary, font_size="14px", font_weight="500", margin_top="4px"),
                        flex="1",
                    ),
                    spacing="4", width="100%", margin_top="12px",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE",
                padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px",
            ),

            # ── Void section (only if void) ──
            rx.cond(
                InvViewState.void_active,
                rx.box(
                    rx.text("VOID INFORMATION", font_size="11px", font_weight="700", color="#DC2626", letter_spacing="0.08em", margin_bottom="16px"),
                    rx.hstack(
                        _field("Void Status", "Yes"),
                        rx.box(
                            rx.text("Void Comment", font_size="11px", font_weight="600", color="#94A3B8", text_transform="uppercase"),
                            rx.text(InvViewState.void_comment, font_size="14px", font_weight="500", margin_top="4px", min_height="20px"),
                            flex="1.5",
                        ),
                        _field("Void Date", InvViewState.void_date),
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
                                rx.table.column_header_cell("GL Account", min_width="180px"),
                                rx.table.column_header_cell("Base Amount", min_width="110px", text_align="right"),
                                rx.table.column_header_cell("Basic INR", min_width="110px", text_align="right"),
                                rx.table.column_header_cell("GST Amount", min_width="110px", text_align="right"),
                                rx.table.column_header_cell("Gross", min_width="110px", text_align="right"),
                            ),
                        ),
                        rx.table.body(
                            rx.foreach(InvViewState.lines, lambda line, idx: _view_line_row(line, idx)),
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
                        rx.text("Base: \u20b9 ", InvViewState.total_base_fmt, font_weight="600", font_size="12px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="120px",
                    ),
                    rx.box(
                        rx.text("GST: \u20b9 ", InvViewState.total_gst_fmt, font_weight="600", font_size="12px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="120px",
                    ),
                    rx.box(
                        rx.text("TDS: \u20b9 ", InvViewState.total_tds_fmt, font_weight="600", font_size="12px", font_family="'JetBrains Mono', monospace"),
                        text_align="right", min_width="100px",
                    ),
                    rx.cond(
                        InvViewState.has_deductions,
                        rx.box(
                            rx.text("Ded: \u20b9 ", InvViewState.total_ded_fmt, font_weight="600", font_size="12px", font_family="'JetBrains Mono', monospace", color="#DC2626"),
                            text_align="right", min_width="100px",
                        ),
                        rx.fragment(),
                    ),
                    rx.box(
                        rx.text("Net: \u20b9 ", InvViewState.total_net_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace", color=ACCENT),
                        text_align="right", min_width="140px",
                    ),
                    padding="12px 24px", border_top="2px solid #E1E5EE", bg="#F8FAFC",
                ),
                # Net amount in words
                rx.hstack(
                    rx.spacer(),
                    rx.text(InvViewState.net_amount_words, font_size="12px", color="#5C6475", font_style="italic"),
                    padding="8px 24px", border_top="1px solid #E1E5EE",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE",
                box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
            ),

            # ── Other Deductions (conditional) ──
            rx.cond(
                InvViewState.has_deductions,
                rx.box(
                    rx.hstack(
                        rx.text("OTHER DEDUCTIONS", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                        padding="14px 24px", border_bottom="1px solid #E1E5EE",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("GL Account"),
                                rx.table.column_header_cell("Amount (\u20b9)", text_align="right"),
                                rx.table.column_header_cell("Type", width="80px"),
                            )),
                            rx.table.body(
                                rx.foreach(InvViewState.ded_rows, lambda d, idx: _ded_detail_row(d, idx)),
                            ),
                            width="100%",
                        ),
                        padding="0 24px 16px",
                    ),
                    rx.hstack(
                        rx.text("Total Deductions:", font_weight="700", font_size="13px"),
                        rx.spacer(),
                        rx.text("\u20b9 ", InvViewState.total_ded_fmt, font_weight="700", font_family="'JetBrains Mono', monospace", color="#DC2626"),
                        padding="12px 24px", border_top="1px solid #E1E5EE", bg="#F8FAFC",
                    ),
                    bg="white", border_radius="12px", border="1px solid #E1E5EE",
                    box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
                ),
                rx.fragment(),
            ),

            # ── GL Impact (toggle) ──
            rx.box(
                rx.hstack(
                    rx.text("GL IMPACT", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                    rx.spacer(),
                    rx.button(
                        rx.cond(InvViewState.show_gl_impact, "Hide GL Entries", "Show GL Entries"),
                        on_click=InvViewState.toggle_gl_impact,
                        variant="ghost",
                        size="1",
                        color=ACCENT,
                    ),
                    padding="14px 24px", border_bottom="1px solid #E1E5EE",
                ),
                rx.cond(
                    InvViewState.show_gl_impact,
                    rx.box(
                        rx.box(
                            rx.table.root(
                                rx.table.header(
                                    rx.table.row(
                                        rx.table.column_header_cell("#", width="40px", text_align="center"),
                                        rx.table.column_header_cell("GL Account", min_width="200px"),
                                        rx.table.column_header_cell("Name", min_width="160px"),
                                        rx.table.column_header_cell("Debit (\u20b9)", min_width="130px", text_align="right"),
                                        rx.table.column_header_cell("Credit (\u20b9)", min_width="130px", text_align="right"),
                                    ),
                                ),
                                rx.table.body(
                                    rx.foreach(InvViewState.gl_rows, lambda row, idx: _gl_impact_row(row, idx)),
                                ),
                                width="100%",
                            ),
                            overflow_x="auto", padding="0 24px 16px",
                        ),
                        # GL totals
                        rx.hstack(
                            rx.text("Total:", font_weight="700", font_size="13px"),
                            rx.spacer(),
                            rx.box(
                                rx.text("Debit: \u20b9 ", InvViewState.gl_total_debit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"),
                                text_align="right", min_width="160px",
                            ),
                            rx.box(
                                rx.text("Credit: \u20b9 ", InvViewState.gl_total_credit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"),
                                text_align="right", min_width="160px",
                            ),
                            padding="12px 24px", border_top="2px solid #E1E5EE", bg="#F8FAFC",
                        ),
                        rx.hstack(
                            rx.cond(
                                InvViewState.gl_is_balanced,
                                rx.badge(rx.icon("check", size=12), " Balanced", color_scheme="green", size="2"),
                                rx.badge("Unbalanced", color_scheme="red", size="2"),
                            ),
                            padding="8px 24px", border_top="1px solid #E1E5EE",
                        ),
                    ),
                    rx.fragment(),
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE",
                box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="20px", overflow="hidden",
            ),

            # ── Cost Center details (only if present) ──
            rx.cond(
                InvViewState.has_cc,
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
                                rx.foreach(InvViewState.cc_allocs, lambda a, i: _cc_row(a, i)),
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
                InvViewState.has_linked_txns,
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
                                rx.foreach(InvViewState.linked_txns, lambda t, i: _linked_txn_row(t, i)),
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
                rx.link(rx.button("Back to List", variant="outline", size="2"), href="/invoice/list"),
                rx.spacer(),
                rx.button("Edit", on_click=InvViewState.go_edit, variant="outline", size="2"),
                rx.button("Copy", on_click=InvViewState.go_copy, variant="outline", color_scheme="green", size="2"),
                spacing="3",
            ),

            max_width="1200px", margin="0 auto", padding="24px 28px 60px",
        ),

        min_height="100vh", bg="#F4F6F9", on_mount=InvViewState.load_data,
    ))
