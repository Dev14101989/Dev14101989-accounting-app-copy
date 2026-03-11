"""Trial Balance — GL-wise Debit/Credit balances as of a date, multi-entity."""
import json
import reflex as rx
from datetime import datetime
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class TBState(rx.State):
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    selected_entities: list[str] = []
    as_on_date: str = ""

    tb_rows: list[dict] = []
    total_dr: float = 0.0
    total_cr: float = 0.0
    show_entity_picker: bool = False
    filter_search: str = ""
    message: str = ""

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []
        self.gl_accounts = (client.table("gl").select("id, name, gl_type_1, gl_type_2, gl_subtype_1, gl_subtype_2").order("name").execute()).data or []
        self.as_on_date = "30/06/2025"

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]
    @rx.var
    def entity_display(self) -> str:
        n = len(self.selected_entities)
        if n == 0: return "Select entities..."
        if n == len(self.entities): return "All Entities"
        return f"{n} entit{'ies' if n > 1 else 'y'} selected"
    @rx.var
    def can_view(self) -> bool: return bool(self.selected_entities and self.as_on_date)
    @rx.var
    def row_count(self) -> int: return len(self.tb_rows)
    @rx.var
    def total_dr_fmt(self) -> str: return fmt_inr(self.total_dr)
    @rx.var
    def total_cr_fmt(self) -> str: return fmt_inr(self.total_cr)
    @rx.var
    def is_balanced(self) -> bool: return abs(self.total_dr - self.total_cr) < 0.01
    @rx.var
    def diff_fmt(self) -> str: return fmt_inr(abs(self.total_dr - self.total_cr))

    def set_as_on_date(self, v: str): self.as_on_date = v
    def set_filter_search(self, v: str): self.filter_search = v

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

    def _fmt_db_date(self, raw: str) -> str:
        if "-" in raw and len(raw) >= 10:
            p = raw[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return raw

    def load_tb(self):
        if not self.can_view: return
        client = get_client()
        if not client: return

        entity_ids = [e["id"] for e in self.entities if e["name"] in self.selected_entities]
        if not entity_ids: return

        as_on_d = self._parse_date(self.as_on_date)
        if not as_on_d: self.message = "Invalid date"; return

        # Fetch ALL transactions for selected entities up to as_on_date
        res = client.table("transactions_data").select(
            "gl_id, debit, credit, date"
        ).in_("entity_id", entity_ids).order("date").execute()
        all_rows = res.data or []

        # Sum Dr−Cr per gl_id, only for dates <= as_on_date
        bal_map: dict = {}
        for r in all_rows:
            rd = self._parse_date(self._fmt_db_date(str(r.get("date", ""))))
            if not rd or rd > as_on_d: continue
            gl_id = r.get("gl_id")
            if not gl_id: continue
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            bal_map[gl_id] = bal_map.get(gl_id, 0) + dr - cr

        # Build rows from GL master, only non-zero
        gl_map = {g["id"]: g for g in self.gl_accounts}
        rows = []
        for gl_id, bal in bal_map.items():
            if abs(bal) < 0.01: continue
            g = gl_map.get(gl_id, {})
            if not g: continue
            dr_val = bal if bal > 0 else 0
            cr_val = abs(bal) if bal < 0 else 0
            rows.append({
                "gl_name": g.get("name", ""),
                "t1": g.get("gl_type_1", "") or "",
                "t2": g.get("gl_type_2", "") or "",
                "s1": g.get("gl_subtype_1", "") or "",
                "s2": g.get("gl_subtype_2", "") or "",
                "dr_val": dr_val,
                "cr_val": cr_val,
                "dr_fmt": fmt_inr(dr_val) if dr_val > 0 else "",
                "cr_fmt": fmt_inr(cr_val) if cr_val > 0 else "",
                "has_dr": "yes" if dr_val > 0 else "no",
                "has_cr": "yes" if cr_val > 0 else "no",
            })
        rows.sort(key=lambda r: r["gl_name"])
        self.tb_rows = rows
        self.total_dr = sum(r["dr_val"] for r in rows)
        self.total_cr = sum(r["cr_val"] for r in rows)
        self.message = f"{len(rows)} GL accounts"

    def nav_gl_view(self, gl_name: str):
        """Navigate to GL View for this GL."""
        return rx.redirect(f"/gl-view")

    @rx.var
    def filtered_rows(self) -> list[dict]:
        if not self.filter_search: return self.tb_rows
        s = self.filter_search.lower()
        return [r for r in self.tb_rows if s in r["gl_name"].lower() or s in r["t1"].lower() or s in r["t2"].lower() or s in r["s1"].lower() or s in r["s2"].lower()]


# ── Render ──

def _entity_check(name: str) -> rx.Component:
    is_sel = TBState.selected_entities.contains(name)
    return rx.hstack(
        rx.checkbox(checked=is_sel, on_change=lambda v: TBState.toggle_entity(name)),
        rx.text(name, font_size="12px"),
        spacing="2", padding="4px 12px", cursor="pointer",
        bg=rx.cond(is_sel, "#EEF1FE", "white"),
    )

def _tb_row(row: dict, index: int) -> rx.Component:
    has_dr = row["has_dr"] == "yes"
    has_cr = row["has_cr"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.link(row["gl_name"], on_click=TBState.nav_gl_view(row["gl_name"]), font_size="11px", font_weight="500", color="#4F6EF7", text_decoration="underline", cursor="pointer"), min_width="160px"),
        rx.table.cell(rx.text(row["t1"], font_size="11px", color="#6B7280"), min_width="90px"),
        rx.table.cell(rx.text(row["t2"], font_size="11px", color="#6B7280"), min_width="100px"),
        rx.table.cell(rx.text(row["s1"], font_size="11px", color="#6B7280"), min_width="90px"),
        rx.table.cell(rx.cond(row["s2"] != "", rx.text(row["s2"], font_size="11px", color="#6B7280"), rx.text("—", color="#D1D5DB")), min_width="100px"),
        rx.table.cell(rx.cond(has_dr, rx.text("₹ ", row["dr_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#4F6EF7"), rx.text("—", color="#D1D5DB")), text_align="right", min_width="110px", bg=rx.cond(has_dr, "#FAFBFF", "white")),
        rx.table.cell(rx.cond(has_cr, rx.text("₹ ", row["cr_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#30A46C"), rx.text("—", color="#D1D5DB")), text_align="right", min_width="110px", bg=rx.cond(has_cr, "#F0FFF4", "white")),
    )


def trial_balance_page() -> rx.Component:
    return layout(rx.box(
        # Top bar
        rx.hstack(
            rx.hstack(rx.box(rx.text("TB", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4F6EF7, #30A46C)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Trial Balance", size="4"), rx.text("GL-wise Debit / Credit balances", font_size="11px", color="#9CA3AF")), spacing="3"),
            rx.hstack(
                rx.cond(TBState.row_count > 0,
                    rx.cond(TBState.is_balanced,
                        rx.badge("✓ Balanced", color_scheme="green", size="2"),
                        rx.badge("Difference: ₹ ", TBState.diff_fmt, color_scheme="red", size="2"),
                    ), rx.fragment(),
                ),
                rx.cond(TBState.message != "", rx.badge(TBState.message, color_scheme="blue", size="2"), rx.fragment()),
                spacing="2",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            # Filters
            rx.box(
                rx.hstack(
                    rx.box(rx.text("Entity *", font_size="11px", font_weight="600", color="#6B7280"), rx.button(TBState.entity_display, on_click=TBState.toggle_entity_picker, variant="outline", size="2", margin_top="4px", width="100%"), flex="1.5"),
                    rx.box(rx.text("As On Date *", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=TBState.as_on_date, on_change=TBState.set_as_on_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("", font_size="11px"), rx.button("Generate", on_click=TBState.load_tb, size="2", color_scheme="blue", margin_top="18px", disabled=rx.cond(TBState.can_view, False, True)), flex="0.5"),
                    rx.box(rx.text("Search", font_size="11px", font_weight="600", color="#6B7280"), rx.input(value=TBState.filter_search, on_change=TBState.set_filter_search, placeholder="Filter GL name, type...", size="2", margin_top="4px"), flex="1.5"),
                    spacing="4", width="100%",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="16px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="16px",
            ),

            # Entity picker
            rx.alert_dialog.root(rx.alert_dialog.content(
                rx.alert_dialog.title("Select Entities"),
                rx.alert_dialog.description(rx.box(
                    rx.hstack(rx.button(rx.cond(TBState.selected_entities.length() == TBState.entity_name_list.length(), "Deselect All", "Select All"), on_click=TBState.select_all_entities, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text(TBState.selected_entities.length(), " selected", font_size="11px", color="#6B7280"), spacing="2", padding="8px 0", border_bottom="1px solid #E2E5EB", margin_bottom="8px"),
                    rx.vstack(rx.foreach(TBState.entity_name_list, lambda name: _entity_check(name)), spacing="1", max_height="300px", overflow_y="auto"),
                )),
                rx.hstack(rx.button("Done", on_click=TBState.close_entity_picker, size="2", color_scheme="blue"), justify="end", margin_top="16px"),
            ), open=TBState.show_entity_picker, on_open_change=lambda v: TBState.close_entity_picker()),

            # Table
            rx.cond(TBState.row_count > 0,
                rx.box(
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("GL Name", min_width="160px"),
                                rx.table.column_header_cell("GL Type 1", min_width="90px"),
                                rx.table.column_header_cell("GL Type 2", min_width="100px"),
                                rx.table.column_header_cell("GL SubType 1", min_width="90px"),
                                rx.table.column_header_cell("GL SubType 2", min_width="100px"),
                                rx.table.column_header_cell(rx.text("Debit (₹)", color="#4F6EF7"), min_width="110px", text_align="right"),
                                rx.table.column_header_cell(rx.text("Credit (₹)", color="#30A46C"), min_width="110px", text_align="right"),
                            )),
                            rx.table.body(rx.foreach(TBState.filtered_rows, lambda row, idx: _tb_row(row, idx))),
                            width="100%",
                        ),
                        overflow_x="auto",
                    ),
                    # Total footer
                    rx.hstack(
                        rx.spacer(),
                        rx.text("Total Dr: ", font_size="12px", font_weight="600"),
                        rx.text("₹ ", TBState.total_dr_fmt, font_size="14px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#4F6EF7"),
                        rx.text("Total Cr: ", font_size="12px", font_weight="600", margin_left="20px"),
                        rx.text("₹ ", TBState.total_cr_fmt, font_size="14px", font_weight="700", font_family="'JetBrains Mono', monospace", color="#30A46C"),
                        rx.cond(TBState.is_balanced, rx.badge("✓ Balanced", color_scheme="green", size="2", margin_left="12px"), rx.badge("Diff: ₹ ", TBState.diff_fmt, color_scheme="red", size="2", margin_left="12px")),
                        padding="12px 20px", border_top="2px solid #1A1D23",
                    ),
                    bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow="hidden",
                ),
                # Empty state
                rx.cond(TBState.can_view,
                    rx.box(rx.text("Click 'Generate' to load Trial Balance", font_size="13px", color="#9CA3AF"), text_align="center", padding="40px", bg="white", border_radius="10px", border="1px solid #E2E5EB"),
                    rx.box(rx.text("Select Entities & Date", font_size="16px", font_weight="600", margin_bottom="6px"), rx.text("Choose entities and as-on date to generate Trial Balance.", font_size="13px", color="#9CA3AF"), text_align="center", padding="60px 40px", bg="white", border_radius="10px", border="1px solid #E2E5EB"),
                ),
            ),
            max_width="1400px", margin="0 auto", padding="20px 24px 60px",
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=TBState.load_data,
    ))
