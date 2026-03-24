"""GL View — T-Account ledger with multi-entity, date range, opening/closing balance."""
import json
import reflex as rx
from datetime import datetime
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class GLViewState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    selected_entities: list[str] = []
    gl_name: str = ""
    start_date: str = ""
    end_date: str = ""

    # Computed data
    t_rows: list[dict] = []  # Combined Dr/Cr rows for T-account
    open_bal: float = 0.0
    close_bal: float = 0.0
    total_dr: float = 0.0
    total_cr: float = 0.0
    grand_dr: float = 0.0
    grand_cr: float = 0.0
    show_entity_picker: bool = False
    message: str = ""

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name").order("name").execute()).data or []
        self.start_date = "01/04/2025"
        self.end_date = "31/03/2026"

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def gl_name_list(self) -> list[str]: return [g["name"] for g in self.gl_accounts]
    @rx.var
    def entity_display(self) -> str:
        n = len(self.selected_entities)
        if n == 0: return "Select entities..."
        if n == len(self.entities): return "All Entities"
        return f"{n} entit{'ies' if n > 1 else 'y'} selected"
    @rx.var
    def can_view(self) -> bool: return bool(self.selected_entities and self.gl_name and self.start_date and self.end_date)
    @rx.var
    def row_count(self) -> int: return len(self.t_rows)
    @rx.var
    def open_bal_fmt(self) -> str: return fmt_inr(abs(self.open_bal))
    @rx.var
    def close_bal_fmt(self) -> str: return fmt_inr(abs(self.close_bal))
    @rx.var
    def total_dr_fmt(self) -> str: return fmt_inr(self.total_dr)
    @rx.var
    def total_cr_fmt(self) -> str: return fmt_inr(self.total_cr)
    @rx.var
    def grand_dr_fmt(self) -> str: return fmt_inr(self.grand_dr)
    @rx.var
    def grand_cr_fmt(self) -> str: return fmt_inr(self.grand_cr)
    @rx.var
    def ob_on_dr(self) -> bool: return self.open_bal >= 0
    @rx.var
    def cb_on_dr(self) -> bool: return self.close_bal >= 0

    def set_gl_name(self, v: str): self.gl_name = v
    def set_start_date(self, v: str): self.start_date = v
    def set_end_date(self, v: str): self.end_date = v

    def toggle_entity_picker(self): self.show_entity_picker = not self.show_entity_picker
    def close_entity_picker(self): self.show_entity_picker = False

    def toggle_entity(self, name: str):
        if name in self.selected_entities:
            self.selected_entities = [e for e in self.selected_entities if e != name]
        else:
            self.selected_entities = self.selected_entities + [name]

    def select_all_entities(self):
        if len(self.selected_entities) == len(self.entities):
            self.selected_entities = []
        else:
            self.selected_entities = [e["name"] for e in self.entities]

    def _parse_date(self, d: str):
        try:
            parts = d.split("/")
            return datetime(int(parts[2]), int(parts[1]), int(parts[0]))
        except: return None

    def _txn_type_label(self, db_type: str) -> str:
        m = {"Journal Entry": "JE", "Inter-Company JE": "ICJE", "Invoice": "Invoice", "Expense Bill": "Bill", "Bank Payment": "Bank Payment", "Bank Receipt": "Bank Receipt"}
        return m.get(db_type, db_type)

    def _edit_route(self, db_type: str, sr: str) -> str:
        m = {"Journal Entry": f"/je/edit?sr={sr}", "Inter-Company JE": f"/icje/edit?sr={sr}", "Invoice": f"/invoice/edit?sr={sr}", "Expense Bill": f"/expense/edit?sr={sr}", "Bank Payment": f"/banking/list", "Bank Receipt": f"/banking/list"}
        return m.get(db_type, f"/je/edit?sr={sr}")

    def load_ledger(self):
        if not self.can_view: return
        client = get_client()
        if not client: return

        gl_id = next((g["id"] for g in self.gl_accounts if g["name"] == self.gl_name), None)
        if not gl_id: self.message = "GL not found"; return

        entity_ids = [e["id"] for e in self.entities if e["name"] in self.selected_entities]
        if not entity_ids: return

        start_d = self._parse_date(self.start_date)
        end_d = self._parse_date(self.end_date)
        if not start_d or not end_d: self.message = "Invalid dates"; return

        # Fetch all rows for this GL + entities
        res = client.table("transactions_data").select(
            "sr_number, transaction_type, date, name, narration, debit, credit, entity:entity_id(name)"
        ).eq("gl_id", gl_id).in_("entity_id", entity_ids).order("date").execute()
        all_rows = res.data or []

        # Compute opening balance (before start_date)
        ob = 0.0
        in_range_dr = []
        in_range_cr = []

        for r in all_rows:
            rd = self._parse_date(self._fmt_db_date(str(r.get("date", ""))))
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            ent = r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else ""

            if rd and rd < start_d:
                ob += dr - cr
            elif rd and rd >= start_d and rd <= end_d:
                txn_type = r.get("transaction_type", "")
                sr = r.get("sr_number", "")
                display_date = self._fmt_db_date(str(r.get("date", "")))
                row_data = {
                    "entity": ent, "date": display_date,
                    "desc": sr, "desc_label": self._txn_type_label(txn_type),
                    "name": r.get("name", "") or "",
                    "edit_route": self._edit_route(txn_type, sr),
                }
                if dr > 0:
                    in_range_dr.append({**row_data, "amount_fmt": fmt_inr(dr)})
                if cr > 0:
                    in_range_cr.append({**row_data, "amount_fmt": fmt_inr(cr)})

        t_dr = sum(float(r.get("debit", 0) or 0) for r in all_rows if self._in_range(r, start_d, end_d))
        t_cr = sum(float(r.get("credit", 0) or 0) for r in all_rows if self._in_range(r, start_d, end_d))
        cb = ob + t_dr - t_cr

        self.open_bal = ob
        self.close_bal = cb
        self.total_dr = t_dr
        self.total_cr = t_cr

        ob_amt = abs(ob)
        cb_amt = abs(cb)
        ob_dr = ob >= 0
        cb_dr = cb >= 0

        self.grand_dr = t_dr + (ob_amt if ob_dr else 0) + (cb_amt if not cb_dr else 0)
        self.grand_cr = t_cr + (ob_amt if not ob_dr else 0) + (cb_amt if cb_dr else 0)

        # Build combined T-rows: zip Dr and Cr, fill shorter side with empty
        max_len = max(len(in_range_dr), len(in_range_cr))
        empty = {"entity": "", "date": "", "desc": "", "desc_label": "", "name": "", "amount_fmt": "", "edit_route": "", "has_data": "no"}
        combined = []
        for i in range(max_len):
            d = {**in_range_dr[i], "has_data": "yes"} if i < len(in_range_dr) else {**empty}
            c = {**in_range_cr[i], "has_data": "yes"} if i < len(in_range_cr) else {**empty}
            combined.append({
                "dr_entity": d["entity"], "dr_date": d["date"], "dr_desc": d["desc"],
                "dr_label": d["desc_label"], "dr_name": d["name"], "dr_amt": d["amount_fmt"],
                "dr_route": d["edit_route"], "dr_has": d["has_data"],
                "cr_entity": c["entity"], "cr_date": c["date"], "cr_desc": c["desc"],
                "cr_label": c["desc_label"], "cr_name": c["name"], "cr_amt": c["amount_fmt"],
                "cr_route": c["edit_route"], "cr_has": c["has_data"],
            })
        self.t_rows = combined
        self.message = f"{len(in_range_dr)} Dr + {len(in_range_cr)} Cr entries"

    def _fmt_db_date(self, raw: str) -> str:
        if "-" in raw and len(raw) >= 10:
            p = raw[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return raw

    def _in_range(self, r, start_d, end_d) -> bool:
        rd = self._parse_date(self._fmt_db_date(str(r.get("date", ""))))
        return rd is not None and rd >= start_d and rd <= end_d

    def nav_to_edit(self, route: str):
        if route: return rx.redirect(route)


# ── Render ──

def _entity_check(name: str) -> rx.Component:
    is_sel = GLViewState.selected_entities.contains(name)
    return rx.hstack(
        rx.checkbox(checked=is_sel, on_change=lambda v: GLViewState.toggle_entity(name)),
        rx.text(name, font_size="12px"),
        spacing="2", padding="4px 12px", cursor="pointer",
        bg=rx.cond(is_sel, "#EEF2FF", "white"),
        _hover={"bg": rx.cond(is_sel, "#EEF2FF", "#F8FAFC")},
    )

def _t_row(row: dict, index: int) -> rx.Component:
    dr_has = row["dr_has"] == "yes"
    cr_has = row["cr_has"] == "yes"
    return rx.table.row(
        # Dr side
        rx.table.cell(rx.cond(dr_has, rx.text(row["dr_entity"], font_size="11px", font_weight="500"), rx.text("")), min_width="110px"),
        rx.table.cell(rx.cond(dr_has, rx.text(row["dr_date"], font_size="11px", font_family="'JetBrains Mono', monospace"), rx.text("")), min_width="75px"),
        rx.table.cell(rx.cond(dr_has, rx.vstack(rx.link(row["dr_desc"], href=row["dr_route"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500", color="#4361EE", text_decoration="underline"), rx.text(row["dr_label"], font_size="8px", color="#94A3B8"), spacing="0"), rx.text("")), min_width="120px"),
        rx.table.cell(rx.cond(dr_has, rx.text(row["dr_name"], font_size="11px", color="#5C6475", max_width="110px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), rx.text("")), min_width="110px"),
        rx.table.cell(rx.cond(dr_has, rx.text("₹ ", row["dr_amt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600"), rx.text("")), text_align="right", min_width="100px", border_right="3px solid #0F1117"),
        # Cr side
        rx.table.cell(rx.cond(cr_has, rx.text(row["cr_entity"], font_size="11px", font_weight="500"), rx.text("")), min_width="110px"),
        rx.table.cell(rx.cond(cr_has, rx.text(row["cr_date"], font_size="11px", font_family="'JetBrains Mono', monospace"), rx.text("")), min_width="75px"),
        rx.table.cell(rx.cond(cr_has, rx.vstack(rx.link(row["cr_desc"], href=row["cr_route"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500", color="#059669", text_decoration="underline"), rx.text(row["cr_label"], font_size="8px", color="#94A3B8"), spacing="0"), rx.text("")), min_width="120px"),
        rx.table.cell(rx.cond(cr_has, rx.text(row["cr_name"], font_size="11px", color="#5C6475", max_width="110px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), rx.text("")), min_width="110px"),
        rx.table.cell(rx.cond(cr_has, rx.text("₹ ", row["cr_amt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600"), rx.text("")), text_align="right", min_width="100px"),
    )


def gl_view_page() -> rx.Component:
    return layout(rx.box(
        # Top bar
        rx.hstack(
            rx.hstack(rx.box(rx.text("GL", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4361EE, #7C3AED)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("GL View", size="4"), rx.text("General Ledger — T-Account", font_size="11px", color="#94A3B8")), spacing="3"),
            rx.cond(GLViewState.message != "", rx.badge(GLViewState.message, color_scheme="blue", size="2"), rx.fragment()),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            # Filters
            rx.box(
                rx.hstack(
                    rx.box(
                        rx.text("Entity *", font_size="11px", font_weight="600", color="#5C6475"),
                        rx.button(GLViewState.entity_display, on_click=GLViewState.toggle_entity_picker, variant="outline", size="2", margin_top="4px", width="100%"),
                        flex="1.5",
                    ),
                    rx.box(rx.text("GL Account *", font_size="11px", font_weight="600", color="#5C6475"), rx.select(GLViewState.gl_name_list, value=GLViewState.gl_name, placeholder="Select GL...", on_change=GLViewState.set_gl_name, size="2", margin_top="4px", width="100%"), flex="1.5"),
                    rx.box(rx.text("Start Date *", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=GLViewState.start_date, on_change=GLViewState.set_start_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("End Date *", font_size="11px", font_weight="600", color="#5C6475"), rx.input(value=GLViewState.end_date, on_change=GLViewState.set_end_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("", font_size="11px"), rx.button("View Ledger", on_click=GLViewState.load_ledger, size="2", color_scheme="blue", margin_top="18px", disabled=rx.cond(GLViewState.can_view, False, True)), flex="0.7"),
                    spacing="4", width="100%",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px 24px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", margin_bottom="16px",
            ),

            # Entity picker modal
            rx.alert_dialog.root(rx.alert_dialog.content(
                rx.alert_dialog.title("Select Entities"),
                rx.alert_dialog.description(rx.box(
                    rx.hstack(rx.button(rx.cond(GLViewState.selected_entities.length() == GLViewState.entity_name_list.length(), "Deselect All", "Select All"), on_click=GLViewState.select_all_entities, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text(GLViewState.selected_entities.length(), " selected", font_size="11px", color="#5C6475"), spacing="2", padding="8px 0", border_bottom="1px solid #E1E5EE", margin_bottom="8px"),
                    rx.vstack(rx.foreach(GLViewState.entity_name_list, lambda name: _entity_check(name)), spacing="1", max_height="300px", overflow_y="auto"),
                )),
                rx.hstack(rx.button("Done", on_click=GLViewState.close_entity_picker, size="2", color_scheme="blue"), justify="end", margin_top="16px"),
                max_width="480px",
            ), open=GLViewState.show_entity_picker, on_open_change=lambda v: GLViewState.close_entity_picker()),

            # Summary cards
            rx.cond(GLViewState.row_count > 0,
                rx.hstack(
                    rx.box(rx.text("Opening Balance", font_size="10px", color="#5C6475"), rx.text("₹ ", GLViewState.open_bal_fmt, font_size="16px", font_weight="700", font_family="'JetBrains Mono', monospace"), rx.cond(GLViewState.ob_on_dr, rx.badge("Dr", color_scheme="blue", size="1"), rx.badge("Cr", color_scheme="green", size="1")), padding="12px 16px", bg="white", border_radius="8px", border="1px solid #E1E5EE", flex="1", text_align="center"),
                    rx.box(rx.text("Total Debit", font_size="10px", color="#5C6475"), rx.text("₹ ", GLViewState.total_dr_fmt, font_size="16px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#4361EE"), padding="12px 16px", bg="white", border_radius="8px", border="1px solid #E1E5EE", flex="1", text_align="center"),
                    rx.box(rx.text("Total Credit", font_size="10px", color="#5C6475"), rx.text("₹ ", GLViewState.total_cr_fmt, font_size="16px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#059669"), padding="12px 16px", bg="white", border_radius="8px", border="1px solid #E1E5EE", flex="1", text_align="center"),
                    rx.box(rx.text("Closing Balance", font_size="10px", color="#5C6475"), rx.text("₹ ", GLViewState.close_bal_fmt, font_size="16px", font_weight="700", font_family="'JetBrains Mono', monospace"), rx.cond(GLViewState.cb_on_dr, rx.badge("Dr", color_scheme="blue", size="1"), rx.badge("Cr", color_scheme="green", size="1")), padding="12px 16px", bg="white", border_radius="8px", border="1px solid #E1E5EE", flex="1", text_align="center"),
                    spacing="3", margin_bottom="16px",
                ),
                rx.fragment(),
            ),

            # T-Account table
            rx.cond(GLViewState.row_count > 0,
                rx.box(
                    rx.hstack(
                        rx.text(GLViewState.gl_name, font_size="14px", font_weight="700"),
                        rx.spacer(),
                        rx.text(GLViewState.start_date, " — ", GLViewState.end_date, font_size="11px", color="#5C6475", font_family="'JetBrains Mono', monospace"),
                        padding="12px 20px", border_bottom="1px solid #E1E5EE",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                # Dr headers (blue)
                                rx.table.column_header_cell(rx.text("Entity", color="#4361EE", font_size="9px", font_weight="700"), min_width="110px"),
                                rx.table.column_header_cell(rx.text("Date", color="#4361EE", font_size="9px", font_weight="700"), min_width="75px"),
                                rx.table.column_header_cell(rx.text("Description", color="#4361EE", font_size="9px", font_weight="700"), min_width="120px"),
                                rx.table.column_header_cell(rx.text("Name", color="#4361EE", font_size="9px", font_weight="700"), min_width="110px"),
                                rx.table.column_header_cell(rx.text("Amount", color="#4361EE", font_size="9px", font_weight="700"), min_width="100px", text_align="right"),
                                # Cr headers (green)
                                rx.table.column_header_cell(rx.text("Entity", color="#059669", font_size="9px", font_weight="700"), min_width="110px"),
                                rx.table.column_header_cell(rx.text("Date", color="#059669", font_size="9px", font_weight="700"), min_width="75px"),
                                rx.table.column_header_cell(rx.text("Description", color="#059669", font_size="9px", font_weight="700"), min_width="120px"),
                                rx.table.column_header_cell(rx.text("Name", color="#059669", font_size="9px", font_weight="700"), min_width="110px"),
                                rx.table.column_header_cell(rx.text("Amount", color="#059669", font_size="9px", font_weight="700"), min_width="100px", text_align="right"),
                            )),
                            rx.table.body(
                                # Opening Balance row
                                rx.table.row(
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.ob_on_dr, rx.text(GLViewState.start_date, font_size="11px", font_family="'JetBrains Mono', monospace"), rx.text("")), min_width="75px"),
                                    rx.table.cell(rx.cond(GLViewState.ob_on_dr, rx.text("Opening Balance", font_size="11px", font_weight="700", font_style="italic", color="#4361EE"), rx.text("")), min_width="120px"),
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.ob_on_dr, rx.text("₹ ", GLViewState.open_bal_fmt, font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="700", color="#4361EE"), rx.text("")), text_align="right", min_width="100px", border_right="3px solid #0F1117"),
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.ob_on_dr, rx.text(""), rx.text(GLViewState.start_date, font_size="11px", font_family="'JetBrains Mono', monospace")), min_width="75px"),
                                    rx.table.cell(rx.cond(GLViewState.ob_on_dr, rx.text(""), rx.text("Opening Balance", font_size="11px", font_weight="700", font_style="italic", color="#059669")), min_width="120px"),
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.ob_on_dr, rx.text(""), rx.text("₹ ", GLViewState.open_bal_fmt, font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="700", color="#059669")), text_align="right", min_width="100px"),
                                    bg="#FAFBFC",
                                ),
                                # Data rows
                                rx.foreach(GLViewState.t_rows, lambda row, idx: _t_row(row, idx)),
                                # Closing Balance row
                                rx.table.row(
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.cb_on_dr, rx.text(GLViewState.end_date, font_size="11px", font_family="'JetBrains Mono', monospace"), rx.text("")), min_width="75px"),
                                    rx.table.cell(rx.cond(GLViewState.cb_on_dr, rx.text("Closing Balance", font_size="11px", font_weight="700", font_style="italic", color="#4361EE"), rx.text("")), min_width="120px"),
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.cb_on_dr, rx.text("₹ ", GLViewState.close_bal_fmt, font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="700", color="#4361EE"), rx.text("")), text_align="right", min_width="100px", border_right="3px solid #0F1117"),
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.cb_on_dr, rx.text(""), rx.text(GLViewState.end_date, font_size="11px", font_family="'JetBrains Mono', monospace")), min_width="75px"),
                                    rx.table.cell(rx.cond(GLViewState.cb_on_dr, rx.text(""), rx.text("Closing Balance", font_size="11px", font_weight="700", font_style="italic", color="#059669")), min_width="120px"),
                                    rx.table.cell(rx.text(""), min_width="110px"),
                                    rx.table.cell(rx.cond(GLViewState.cb_on_dr, rx.text(""), rx.text("₹ ", GLViewState.close_bal_fmt, font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="700", color="#059669")), text_align="right", min_width="100px"),
                                    bg="#FAFBFC",
                                ),
                                # Grand total row
                                rx.table.row(
                                    rx.table.cell(rx.text(""), col_span=3),
                                    rx.table.cell(rx.text("TOTAL", font_size="11px", font_weight="700"), min_width="110px"),
                                    rx.table.cell(rx.text("₹ ", GLViewState.grand_dr_fmt, font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="700", color="#4361EE"), text_align="right", min_width="100px", border_right="3px solid #0F1117"),
                                    rx.table.cell(rx.text(""), col_span=3),
                                    rx.table.cell(rx.text("TOTAL", font_size="11px", font_weight="700"), min_width="110px"),
                                    rx.table.cell(rx.text("₹ ", GLViewState.grand_cr_fmt, font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="700", color="#059669"), text_align="right", min_width="100px"),
                                    bg="#F0F2F6", border_top="2px solid #0F1117",
                                ),
                            ),
                            width="100%",
                        ),
                        overflow_x="auto",
                    ),
                    bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow="hidden",
                ),
                # Empty state
                rx.cond(GLViewState.can_view, rx.box(rx.text("Click 'View Ledger' to load data", font_size="13px", color="#94A3B8"), text_align="center", padding="40px", bg="white", border_radius="12px", border="1px solid #E1E5EE"), rx.box(rx.text("Select filters to view ledger", font_size="16px", font_weight="600", margin_bottom="6px"), rx.text("Choose entities, GL account, and date range.", font_size="13px", color="#94A3B8"), text_align="center", padding="60px 40px", bg="white", border_radius="12px", border="1px solid #E1E5EE")),
            ),
            max_width="1600px", margin="0 auto", padding="20px 24px 60px",
        ),
        min_height="100vh", bg="#F4F6F9", on_mount=GLViewState.load_data,
    ))
