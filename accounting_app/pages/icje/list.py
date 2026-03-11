"""ICJE List page — same columns as JE List, view shows subsidiary per line."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class ICJEListState(rx.State):
    je_list: list[dict] = []
    view_lines: list[dict] = []
    viewing_sr: str = ""

    filter_entity: str = "All Entities"
    filter_period: str = "All Periods"
    filter_search: str = ""

    entity_names: list[str] = []
    period_list: list[str] = []

    def load_data(self):
        client = get_client()
        if not client: return
        res = client.table("entity").select("id, name").order("name").execute()
        self.entity_names = [e["name"] for e in (res.data or [])]
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.period_list = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        self._load_list()

    def _load_list(self):
        client = get_client()
        if not client: return
        res = client.table("transactions_data").select(
            "sr_number, date, entity_id, period, narration, document_number, document_link, is_draft, is_void, void_date, name, debit, credit, entity:entity_id(name)"
        ).eq("transaction_type", "Inter-Company JE").order("sr_number", desc=True).execute()
        rows = res.data or []
        groups: dict = {}
        for r in rows:
            sr = r["sr_number"]
            if sr not in groups:
                entity_name = ""
                if r.get("entity") and isinstance(r["entity"], dict):
                    entity_name = r["entity"].get("name", "")
                raw_date = str(r.get("date", ""))
                display_date = raw_date
                if "-" in raw_date and len(raw_date) == 10:
                    dp = raw_date.split("-")
                    display_date = f"{dp[2]}/{dp[1]}/{dp[0]}"
                vd = r.get("void_date")
                void_date_str = ""
                if vd:
                    vd_s = str(vd)
                    if "-" in vd_s and len(vd_s) == 10:
                        vp = vd_s.split("-")
                        void_date_str = f"{vp[2]}/{vp[1]}/{vp[0]}"
                groups[sr] = {
                    "sr_number": sr, "document_number": r.get("document_number", "") or "",
                    "date": display_date, "period": r.get("period", ""),
                    "entity_name": entity_name, "narration": r.get("narration", "") or "",
                    "document_link": r.get("document_link", "") or "",
                    "is_draft": "Yes" if r.get("is_draft") else "No",
                    "is_void": "Yes" if r.get("is_void") else "No",
                    "void_date": void_date_str, "amount": 0.0,
                    "first_name": "",
                }
            groups[sr]["amount"] += float(r.get("debit", 0) or 0)
            ln = r.get("name", "") or ""
            if ln and not groups[sr]["first_name"]:
                groups[sr]["first_name"] = ln
        for g in groups.values():
            g["amount_fmt"] = fmt_inr(g["amount"])
        self.je_list = list(groups.values())

    def set_filter_entity(self, v: str): self.filter_entity = v
    def set_filter_period(self, v: str): self.filter_period = v
    def set_filter_search(self, v: str): self.filter_search = v
    def clear_filters(self):
        self.filter_entity = "All Entities"
        self.filter_period = "All Periods"
        self.filter_search = ""

    def view_je(self, sr_number: str):
        if self.viewing_sr == sr_number:
            self.viewing_sr = ""
            self.view_lines = []
            return
        self.viewing_sr = sr_number
        client = get_client()
        if not client: return
        res = client.table("transactions_data").select(
            "gl_id, name, debit, credit, subsidiary_entity_id, gl:gl_id(name), subsidiary:subsidiary_entity_id(name)"
        ).eq("sr_number", sr_number).eq("transaction_type", "Inter-Company JE").execute()
        lines = []
        for r in (res.data or []):
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            sub_name = r["subsidiary"]["name"] if r.get("subsidiary") and isinstance(r["subsidiary"], dict) else ""
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            lines.append({
                "subsidiary_name": sub_name,
                "gl_name": gl_name,
                "name": r.get("name", "") or "",
                "debit_fmt": fmt_inr(dr) if dr > 0 else "",
                "credit_fmt": fmt_inr(cr) if cr > 0 else "",
                "has_debit": "yes" if dr > 0 else "no",
                "has_credit": "yes" if cr > 0 else "no",
            })
        self.view_lines = lines

    def close_view(self):
        self.viewing_sr = ""
        self.view_lines = []

    def edit_je(self, sr_number: str):
        return rx.redirect(f"/icje/edit?sr={sr_number}")

    def copy_je(self, sr_number: str):
        return rx.window_alert(f"Copy of {sr_number} — navigate to ICJE Add to complete.")

    @rx.var
    def filtered_list(self) -> list[dict]:
        data = self.je_list
        if self.filter_entity and self.filter_entity != "All Entities":
            data = [j for j in data if j["entity_name"] == self.filter_entity]
        if self.filter_period and self.filter_period != "All Periods":
            data = [j for j in data if j["period"] == self.filter_period]
        if self.filter_search:
            s = self.filter_search.lower()
            data = [j for j in data if s in j["sr_number"].lower() or s in j["narration"].lower() or s in j["document_number"].lower() or s in j["first_name"].lower()]
        return data

    @rx.var
    def result_count(self) -> int: return len(self.filtered_list)
    @rx.var
    def entity_filter_options(self) -> list[str]: return ["All Entities"] + self.entity_names
    @rx.var
    def period_filter_options(self) -> list[str]: return ["All Periods"] + self.period_list
    @rx.var
    def has_view(self) -> bool: return self.viewing_sr != ""


def _view_line_row(line: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(line["subsidiary_name"], font_size="12px", font_weight="500", color="#6E56CF")),
        rx.table.cell(rx.text(line["gl_name"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.text(line["name"], font_size="12px", color="#6B7280")),
        rx.table.cell(rx.cond(line["has_debit"] == "yes", rx.text("₹ ", line["debit_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.text("—", color="#D1D5DB")), text_align="right"),
        rx.table.cell(rx.cond(line["has_credit"] == "yes", rx.text("₹ ", line["credit_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.text("—", color="#D1D5DB")), text_align="right"),
    )

def _je_row(je: dict, index: int) -> rx.Component:
    is_void = je["is_void"] == "Yes"
    is_draft = je["is_draft"] == "Yes"
    has_link = je["document_link"] != ""
    is_active = ICJEListState.viewing_sr == je["sr_number"]
    return rx.table.row(
        rx.table.cell(rx.text(je["sr_number"], font_size="12px", font_weight="600", font_family="'JetBrains Mono', monospace", color="#6E56CF")),
        rx.table.cell(rx.text(je["document_number"], font_size="12px", color="#6B7280")),
        rx.table.cell(rx.text(je["date"], font_size="12px")),
        rx.table.cell(rx.text(je["period"], font_size="12px")),
        rx.table.cell(rx.text(je["entity_name"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.text(je["first_name"], font_size="12px", color="#6B7280")),
        rx.table.cell(rx.text("₹ ", je["amount_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
        rx.table.cell(rx.text(je["narration"], font_size="12px", color="#6B7280", max_width="180px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.cond(is_draft, rx.badge("Yes", color_scheme="yellow", size="1"), rx.text("No", font_size="12px", color="#9CA3AF")), text_align="center"),
        rx.table.cell(rx.cond(is_void, rx.badge("VOID", color_scheme="red", size="1"), rx.text("—", color="#D1D5DB")), text_align="center"),
        rx.table.cell(rx.text(je["void_date"], font_size="12px", color="#6B7280")),
        rx.table.cell(rx.cond(has_link, rx.text("Link", font_size="12px", color="#4F6EF7", text_decoration="underline"), rx.text("—", color="#D1D5DB")), text_align="center"),
        rx.table.cell(rx.hstack(
            rx.button("View", on_click=ICJEListState.view_je(je["sr_number"]), variant=rx.cond(is_active, "solid", "outline"), color_scheme="blue", size="1"),
            rx.button("Edit", on_click=ICJEListState.edit_je(je["sr_number"]), variant="outline", size="1"),
            rx.button("Copy", on_click=ICJEListState.copy_je(je["sr_number"]), variant="outline", color_scheme="green", size="1"),
            spacing="2",
        )),
        bg=rx.cond(is_active, "#F3F0FF", "white"),
        _hover={"bg": rx.cond(is_active, "#F3F0FF", "#F7F8FA")},
    )


def icje_list_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("IC", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #6E56CF, #9E77ED)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Inter-Company JEs", size="4"), rx.text(ICJEListState.result_count, " entries", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.link(rx.button("+ New ICJE", color_scheme="violet", size="2"), href="/icje/add"),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.hstack(
                rx.input(value=ICJEListState.filter_search, on_change=ICJEListState.set_filter_search, placeholder="Search sr no, narration, doc no, name...", size="2", width="280px"),
                rx.select(ICJEListState.entity_filter_options, value=ICJEListState.filter_entity, on_change=ICJEListState.set_filter_entity, size="2"),
                rx.select(ICJEListState.period_filter_options, value=ICJEListState.filter_period, on_change=ICJEListState.set_filter_period, size="2"),
                rx.button("Clear", on_click=ICJEListState.clear_filters, variant="outline", size="2"),
                spacing="3", margin_bottom="16px",
            ),
            rx.box(
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell("Sr No."), rx.table.column_header_cell("Doc No."),
                        rx.table.column_header_cell("Date"), rx.table.column_header_cell("Period"),
                        rx.table.column_header_cell("Entity"), rx.table.column_header_cell("Name"),
                        rx.table.column_header_cell("Amount (₹)", text_align="right"),
                        rx.table.column_header_cell("Narration"),
                        rx.table.column_header_cell("Draft?", text_align="center"),
                        rx.table.column_header_cell("Void?", text_align="center"),
                        rx.table.column_header_cell("Void Date"),
                        rx.table.column_header_cell("Doc Link", text_align="center"),
                        rx.table.column_header_cell("Actions"),
                    )),
                    rx.table.body(rx.foreach(ICJEListState.filtered_list, lambda je, idx: _je_row(je, idx))),
                    width="100%",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow_x="auto",
            ),
            # View panel
            rx.cond(
                ICJEListState.has_view,
                rx.box(
                    rx.hstack(
                        rx.hstack(rx.text("LINE ITEMS — ", font_size="11px", font_weight="700", color="#6B7280"), rx.text(ICJEListState.viewing_sr, font_size="11px", font_weight="700", color="#6E56CF", font_family="'JetBrains Mono', monospace"), spacing="1"),
                        rx.button(rx.icon("x", size=14), on_click=ICJEListState.close_view, variant="ghost", size="1"),
                        justify="between", padding="12px 20px", border_bottom="2px solid #6E56CF",
                    ),
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("#", width="40px", text_align="center"),
                                rx.table.column_header_cell("Subsidiary"),
                                rx.table.column_header_cell("GL Account"),
                                rx.table.column_header_cell("Name"),
                                rx.table.column_header_cell("Debit (₹)", text_align="right"),
                                rx.table.column_header_cell("Credit (₹)", text_align="right"),
                            )),
                            rx.table.body(rx.foreach(ICJEListState.view_lines, lambda line, idx: _view_line_row(line, idx))),
                            width="100%",
                        ),
                        padding="0 20px 16px",
                    ),
                    bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_top="16px",
                ),
                rx.fragment(),
            ),
            padding="24px 28px 60px",
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=ICJEListState.load_data,
    ))
