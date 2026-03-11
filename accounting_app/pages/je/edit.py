"""JE Edit page — edit existing Journal Entry + void section."""
import reflex as rx
from datetime import date as date_type
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words


class JEEditState(rx.State):
    # Lookups
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    cost_centers: list[dict] = []
    periods: list[str] = []

    # Loaded JE identifier
    sr_number: str = ""

    # Header
    je_date: str = ""
    entity_name: str = ""
    period: str = ""
    narration: str = ""
    document_number: str = ""
    document_link: str = ""

    # Void
    is_void: str = "No"
    void_comment: str = ""
    void_date: str = ""

    # Lines
    lines: list[dict] = []
    next_line_id: int = 100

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
        # Lookups
        res = client.table("entity").select("id, name").order("name").execute()
        self.entities = res.data or []
        res = client.table("gl").select("id, name").order("name").execute()
        self.gl_accounts = res.data or []
        res = client.table("cost_center").select("id, name").order("name").execute()
        self.cost_centers = res.data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]

        # Get sr_number from URL params
        params = self.router.page.params
        sr = params.get("sr", "")
        if not sr:
            self.save_message = "Error: No sr_number provided. Use /je/edit?sr=JE202506001"
            return
        self.sr_number = sr
        self._load_je_data(client, sr)

    def _load_je_data(self, client, sr: str):
        """Load existing JE from Supabase."""
        res = client.table("transactions_data").select(
            "*, entity:entity_id(name), gl:gl_id(name)"
        ).eq("sr_number", sr).eq("transaction_type", "Journal Entry").execute()
        rows = res.data or []
        if not rows:
            self.save_message = f"Error: JE {sr} not found"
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
            self.cc_allocs = [{"name": "", "pct": ""}]

        # Lines
        line_id = 1
        lines = []
        for r in rows:
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            lines.append({
                "id": line_id,
                "gl_name": gl_name,
                "name": r.get("name", "") or "",
                "debit": str(dr) if dr else "",
                "credit": str(cr) if cr else "",
            })
            line_id += 1
        self.lines = lines
        self.next_line_id = line_id
        self.save_message = ""

    # ── Header setters ──
    def set_je_date(self, v: str): self.je_date = v
    def set_entity_name(self, v: str): self.entity_name = v
    def set_period(self, v: str): self.period = v
    def set_narration(self, v: str): self.narration = v
    def set_document_number(self, v: str): self.document_number = v
    def set_document_link(self, v: str): self.document_link = v

    # Void
    def set_is_void(self, v: str):
        self.is_void = v
        if v == "Yes":
            today = date_type.today()
            self.void_date = today.strftime("%d/%m/%Y")
        else:
            self.void_date = ""
            self.void_comment = ""

    def set_void_comment(self, v: str): self.void_comment = v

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

    # ── Cost center ──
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
    def is_balanced(self) -> bool:
        return abs(self.total_debit - self.total_credit) < 0.01 and self.total_debit > 0

    @rx.var
    def balance_diff(self) -> str:
        d = self.total_debit - self.total_credit
        return "Balanced" if abs(d) < 0.01 else f"Difference: ₹ {fmt_inr(abs(d))}"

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
        return f"{len(self.cc_allocs)} center(s) · 100%" if self.cc_is_valid else "Set allocation..."

    @rx.var
    def can_save(self) -> bool:
        return bool(self.je_date and self.entity_name and self.period and self.is_balanced)

    @rx.var
    def line_count(self) -> int: return len(self.lines)

    @rx.var
    def void_active(self) -> bool: return self.is_void == "Yes"

    # ── Save ──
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

        # Map entity → id
        entity_id = None
        for e in self.entities:
            if e["name"] == self.entity_name:
                entity_id = e["id"]
                break
        if not entity_id:
            self.save_message = "Error: Invalid entity"
            self.is_saving = False
            return

        # Parse date
        try:
            parts = self.je_date.split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
        except:
            self.save_message = "Error: Invalid date"
            self.is_saving = False
            return

        # Void date
        db_void_date = None
        if self.is_void == "Yes" and self.void_date:
            try:
                vp = self.void_date.split("/")
                db_void_date = f"{vp[2]}-{vp[1]}-{vp[0]}"
            except:
                pass

        # Cost center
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
                if i < 23:
                    cc_flat[f"cs_{i+1}_pct"] = float(a["pct"])

        # Delete old lines and insert new ones
        try:
            client.table("transactions_data").delete().eq("sr_number", self.sr_number).eq("transaction_type", "Journal Entry").execute()
        except Exception as e:
            self.save_message = f"Error deleting old lines: {str(e)[:80]}"
            self.is_saving = False
            return

        rows = []
        for l in self.lines:
            dr = float(l["debit"]) if l["debit"] else 0
            cr = float(l["credit"]) if l["credit"] else 0
            if dr == 0 and cr == 0:
                continue
            gl_id = None
            for g in self.gl_accounts:
                if g["name"] == l["gl_name"]:
                    gl_id = g["id"]
                    break
            if not gl_id:
                continue
            row = {
                "sr_number": self.sr_number,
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
                "is_void": self.is_void == "Yes",
                "void_comment": self.void_comment or None,
                "void_date": db_void_date,
                "cost_center_allocation": cc_json,
                **cc_flat,
            }
            rows.append(row)

        if not rows:
            self.save_message = "Error: No valid lines"
            self.is_saving = False
            return

        try:
            client.table("transactions_data").insert(rows).execute()
            draft = " (Draft)" if as_draft else ""
            void = " [VOID]" if self.is_void == "Yes" else ""
            self.save_message = f"Updated {self.sr_number}{draft}{void} — {len(rows)} lines"
        except Exception as e:
            self.save_message = f"Error: {str(e)[:100]}"
        self.is_saving = False

    def save_final(self): self.save_je(as_draft=False)
    def save_draft(self): self.save_je(as_draft=True)


# ── Render helpers ──

def _edit_line_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center", width="40px"),
        rx.table.cell(
            rx.select(JEEditState.gl_name_list, value=item["gl_name"], placeholder="Select GL...", on_change=lambda val: JEEditState.update_line_gl(item["id"], val), size="2", width="100%"),
            min_width="200px",
        ),
        rx.table.cell(rx.input(value=item["name"], placeholder="Party name...", on_change=lambda val: JEEditState.update_line_name(item["id"], val), size="2"), min_width="160px"),
        rx.table.cell(rx.input(value=item["debit"], placeholder="0.00", on_change=lambda val: JEEditState.update_line_debit(item["id"], val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="130px"),
        rx.table.cell(rx.input(value=item["credit"], placeholder="0.00", on_change=lambda val: JEEditState.update_line_credit(item["id"], val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="130px"),
        rx.table.cell(
            rx.cond(JEEditState.line_count > 1, rx.icon_button(rx.icon("x", size=14), on_click=JEEditState.remove_line(item["id"]), variant="ghost", color_scheme="red", size="1"), rx.fragment()),
            text_align="center", width="40px",
        ),
    )


def _edit_cc_row(alloc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(JEEditState.cc_name_list, value=alloc["name"], placeholder="Select...", on_change=lambda val: JEEditState.update_cc_name(index, val), size="2", width="100%")),
        rx.table.cell(rx.input(value=alloc["pct"], placeholder="0", on_change=lambda val: JEEditState.update_cc_pct(index, val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=JEEditState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px", text_align="center"),
    )


def je_edit_page() -> rx.Component:
    return layout(rx.box(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.link(rx.icon_button(rx.icon("arrow-left", size=16), variant="ghost", size="1"), href="/je/list"),
                rx.box(
                    rx.text("JE", font_weight="700", font_size="11px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg=rx.cond(JEEditState.void_active, "#E5484D", "linear-gradient(135deg, #4F6EF7, #6E56CF)"),
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.hstack(
                        rx.heading("Edit Journal Entry", size="4"),
                        rx.cond(JEEditState.void_active, rx.badge("VOID", color_scheme="red", size="2"), rx.fragment()),
                        spacing="2",
                    ),
                    rx.text(JEEditState.sr_number, font_size="11px", color="#9CA3AF", font_family="'JetBrains Mono', monospace"),
                ),
                spacing="3",
            ),
            rx.cond(
                JEEditState.save_message != "",
                rx.badge(JEEditState.save_message, color_scheme=rx.cond(JEEditState.save_message.contains("Error"), "red", "green"), size="2"),
                rx.fragment(),
            ),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),

        rx.box(
            # ── Header ──
            rx.box(
                rx.text("JOURNAL ENTRY HEADER", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(
                    rx.box(rx.text("Date", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEEditState.je_date, on_change=JEEditState.set_je_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("Entity *", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.select(JEEditState.entity_name_list, value=JEEditState.entity_name, placeholder="Select entity...", on_change=JEEditState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Period *", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.select(JEEditState.periods, value=JEEditState.period, placeholder="Select period...", on_change=JEEditState.set_period, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEEditState.narration, on_change=JEEditState.set_narration, placeholder="Purpose...", size="2", margin_top="4px"), flex="1.5"),
                    spacing="4", width="100%",
                ),
                rx.hstack(
                    rx.box(rx.text("Document Number", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEEditState.document_number, on_change=JEEditState.set_document_number, size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("Document Link", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEEditState.document_link, on_change=JEEditState.set_document_link, size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("Cost Center", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.button(JEEditState.cc_summary, on_click=JEEditState.open_cc_modal, variant=rx.cond(JEEditState.cc_is_valid, "solid", "outline"), color_scheme=rx.cond(JEEditState.cc_is_valid, "green", "gray"), size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(flex="1.5"),
                    spacing="4", width="100%", margin_top="12px",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px",
            ),

            # ── Void section ──
            rx.box(
                rx.text("VOID INFORMATION", font_size="11px", font_weight="700", color=rx.cond(JEEditState.void_active, "#E5484D", "#6B7280"), letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(
                    rx.box(rx.text("Is Void?", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.select(["No", "Yes"], value=JEEditState.is_void, on_change=JEEditState.set_is_void, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Void Comment", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEEditState.void_comment, on_change=JEEditState.set_void_comment, placeholder=rx.cond(JEEditState.void_active, "Reason for voiding...", "N/A"), size="2", margin_top="4px", disabled=rx.cond(JEEditState.void_active, False, True)), flex="1.5"),
                    rx.box(rx.text("Void Date", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEEditState.void_date, size="2", margin_top="4px", disabled=True, style={"font_family": "'JetBrains Mono', monospace"}), flex="1"),
                    spacing="4", width="100%",
                ),
                bg=rx.cond(JEEditState.void_active, "#FFF8F8", "white"),
                border_radius="10px", border=rx.cond(JEEditState.void_active, "1px solid #FECDD3", "1px solid #E2E5EB"),
                padding="20px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px",
            ),

            # ── Line items ──
            rx.box(
                rx.hstack(
                    rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em"),
                    rx.button("+ Add Line", on_click=JEEditState.add_line, variant="ghost", color_scheme="blue", size="1"),
                    justify="between", padding="14px 24px", border_bottom="1px solid #E2E5EB",
                ),
                rx.box(
                    rx.table.root(
                        rx.table.header(rx.table.row(
                            rx.table.column_header_cell("#", width="40px", text_align="center"),
                            rx.table.column_header_cell("GL Account *", min_width="200px"),
                            rx.table.column_header_cell("Name", min_width="160px"),
                            rx.table.column_header_cell("Debit (₹)", min_width="130px", text_align="right"),
                            rx.table.column_header_cell("Credit (₹)", min_width="130px", text_align="right"),
                            rx.table.column_header_cell("", width="40px"),
                        )),
                        rx.table.body(rx.foreach(JEEditState.lines, lambda item, idx: _edit_line_row(item, idx))),
                        width="100%",
                    ),
                    overflow_x="auto", padding="0 24px 16px",
                ),
                rx.hstack(
                    rx.text("Total:", font_weight="700", font_size="13px"),
                    rx.spacer(),
                    rx.box(rx.text("Debit: ₹ ", JEEditState.total_debit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"), text_align="right", min_width="160px"),
                    rx.box(rx.text("Credit: ₹ ", JEEditState.total_credit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"), text_align="right", min_width="160px"),
                    rx.box(width="40px"),
                    padding="12px 24px", border_top="2px solid #E2E5EB", bg="#F7F8FA",
                ),
                rx.hstack(
                    rx.cond(JEEditState.is_balanced, rx.badge(rx.icon("check", size=12), " Balanced", color_scheme="green", size="2"), rx.badge(JEEditState.balance_diff, color_scheme="red", size="2")),
                    rx.spacer(),
                    rx.text(JEEditState.amount_words, font_size="12px", color="#6B7280", font_style="italic"),
                    padding="8px 24px", border_top="1px solid #E2E5EB",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px", overflow="hidden",
            ),

            # ── Actions ──
            rx.hstack(
                rx.link(rx.button("Back to List", variant="outline", size="2"), href="/je/list"),
                rx.spacer(),
                rx.button("Save as Draft", on_click=JEEditState.save_draft, variant="outline", size="2", disabled=rx.cond(JEEditState.can_save, False, True)),
                rx.button("Save", on_click=JEEditState.save_final, size="2", color_scheme="blue", disabled=rx.cond(JEEditState.can_save, False, True)),
                spacing="3",
            ),

            max_width="1200px", margin="0 auto", padding="24px 28px 60px",
        ),

        # CC Modal
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Cost Center Allocation"),
                rx.alert_dialog.description(rx.box(
                    rx.table.root(
                        rx.table.header(rx.table.row(
                            rx.table.column_header_cell("Cost Center"),
                            rx.table.column_header_cell("%", width="100px", text_align="right"),
                            rx.table.column_header_cell("", width="40px"),
                        )),
                        rx.table.body(rx.foreach(JEEditState.cc_allocs, lambda a, i: _edit_cc_row(a, i))),
                        width="100%",
                    ),
                    rx.hstack(
                        rx.button("+ Add Row", on_click=JEEditState.add_cc_row, variant="ghost", size="1", color_scheme="blue"),
                        rx.spacer(),
                        rx.text("Total: ", JEEditState.cc_total_pct, "%", font_weight="700", font_size="13px", color=rx.cond(JEEditState.cc_is_valid, "#30A46C", "#E5484D"), font_family="'JetBrains Mono', monospace"),
                        margin_top="12px",
                    ),
                )),
                rx.hstack(
                    rx.button("Cancel", on_click=JEEditState.close_cc_modal, variant="outline", size="2"),
                    rx.button("Save", on_click=JEEditState.close_cc_modal, size="2", color_scheme="green", disabled=rx.cond(JEEditState.cc_is_valid, False, True)),
                    spacing="3", justify="end", margin_top="16px",
                ),
                on_escape_key_down=JEEditState.close_cc_modal,
            ),
            open=JEEditState.show_cc_modal,
            on_open_change=lambda v: JEEditState.close_cc_modal(),
        ),

        min_height="100vh", bg="#F7F8FA", on_mount=JEEditState.load_data,
    ))
