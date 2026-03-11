"""Expense Bill List — with TCS column, GL filter, view shows all GL entries."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class ExpListState(rx.State):
    bill_list: list[dict] = []
    view_lines: list[dict] = []
    viewing_sr: str = ""
    filter_entity: str = "All Entities"
    filter_period: str = "All Periods"
    filter_gl: str = "All GLs"
    filter_search: str = ""
    entity_names: list[str] = []
    period_list: list[str] = []
    gl_names: list[str] = []

    def _fmt_date(self, raw: str) -> str:
        if "-" in raw and len(raw) == 10:
            dp = raw.split("-"); return f"{dp[2]}/{dp[1]}/{dp[0]}"
        return raw

    def load_data(self):
        client = get_client()
        if not client: return
        self.entity_names = [e["name"] for e in (client.table("entity").select("id, name").order("name").execute().data or [])]
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.period_list = [f"{m}-{y}" for y in range(2024, 2028) for m in months]
        self.gl_names = [g["name"] for g in (client.table("gl").select("id, name").order("name").execute().data or [])]
        self._load_list()

    def _load_list(self):
        client = get_client()
        if not client: return
        res = client.table("transactions_data").select(
            "sr_number, date, entity_id, period, narration, document_number, document_link, is_draft, is_void, void_date, name, gl_id, gross_amount, cgst_amount, sgst_amount, igst_amount, tds_amount, tcs_amount, other_deduction, net_amount, entity:entity_id(name), gl:gl_id(name)"
        ).eq("transaction_type", "Expense Bill").order("sr_number", desc=True).execute()
        groups: dict = {}
        for r in (res.data or []):
            sr = r["sr_number"]
            if sr not in groups:
                ent = r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else ""
                vd = r.get("void_date"); vds = self._fmt_date(str(vd)) if vd else ""
                groups[sr] = {
                    "sr_number": sr, "date": self._fmt_date(str(r.get("date", ""))),
                    "entity_name": ent, "document_number": r.get("document_number", "") or "",
                    "vendor_name": r.get("name", "") or "",
                    "narration": r.get("narration", "") or "", "period": r.get("period", ""),
                    "document_link": r.get("document_link", "") or "",
                    "is_draft": "Yes" if r.get("is_draft") else "No",
                    "is_void": "Yes" if r.get("is_void") else "No",
                    "void_date": vds, "terms": "",
                    "gross": 0.0, "cgst": 0.0, "sgst": 0.0, "igst": 0.0, "tds": 0.0, "tcs": 0.0, "ded": 0.0, "net": 0.0,
                    "gl_set": set(),
                }
            groups[sr]["gl_set"].add((r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""))
            groups[sr]["gross"] += float(r.get("gross_amount", 0) or 0)
            groups[sr]["cgst"] += float(r.get("cgst_amount", 0) or 0)
            groups[sr]["sgst"] += float(r.get("sgst_amount", 0) or 0)
            groups[sr]["igst"] += float(r.get("igst_amount", 0) or 0)
            groups[sr]["tds"] += float(r.get("tds_amount", 0) or 0)
            groups[sr]["tcs"] += float(r.get("tcs_amount", 0) or 0)
            groups[sr]["ded"] += float(r.get("other_deduction", 0) or 0)
            groups[sr]["net"] += float(r.get("net_amount", 0) or 0)

        gl_terms: dict = {}
        gl_res = client.table("gl").select("name, terms").execute()
        for g in (gl_res.data or []):
            if g.get("terms"): gl_terms[g["name"]] = g["terms"]

        for g in groups.values():
            g["gross_fmt"] = fmt_inr(g["gross"]); g["cgst_fmt"] = fmt_inr(g["cgst"])
            g["sgst_fmt"] = fmt_inr(g["sgst"]); g["igst_fmt"] = fmt_inr(g["igst"])
            g["tds_fmt"] = fmt_inr(g["tds"]); g["tcs_fmt"] = fmt_inr(g["tcs"])
            g["ded_fmt"] = fmt_inr(g["ded"]); g["net_fmt"] = fmt_inr(g["net"])
            g["gl_list"] = ", ".join(sorted(g["gl_set"])) if g["gl_set"] else ""
            g["terms"] = gl_terms.get(g["vendor_name"], "")
            del g["gl_set"]
        self.bill_list = list(groups.values())

    def set_filter_entity(self, v: str): self.filter_entity = v
    def set_filter_period(self, v: str): self.filter_period = v
    def set_filter_gl(self, v: str): self.filter_gl = v
    def set_filter_search(self, v: str): self.filter_search = v
    def clear_filters(self):
        self.filter_entity = "All Entities"; self.filter_period = "All Periods"
        self.filter_gl = "All GLs"; self.filter_search = ""

    def view_bill(self, sr_number: str):
        if self.viewing_sr == sr_number: self.viewing_sr = ""; self.view_lines = []; return
        self.viewing_sr = sr_number
        client = get_client()
        if not client: return
        res = client.table("transactions_data").select("gl_id, name, debit, credit, gl:gl_id(name)").eq("sr_number", sr_number).eq("transaction_type", "Expense Bill").execute()
        lines = []
        for r in (res.data or []):
            gl_name = r["gl"]["name"] if r.get("gl") and isinstance(r["gl"], dict) else ""
            dr = float(r.get("debit", 0) or 0); cr = float(r.get("credit", 0) or 0)
            lines.append({"gl_name": gl_name, "dr_fmt": fmt_inr(dr) if dr > 0 else "", "cr_fmt": fmt_inr(cr) if cr > 0 else "", "has_dr": "yes" if dr > 0 else "no", "has_cr": "yes" if cr > 0 else "no"})
        self.view_lines = lines

    def close_view(self): self.viewing_sr = ""; self.view_lines = []
    def edit_bill(self, sr: str): return rx.redirect(f"/expense/edit?sr={sr}")
    def copy_bill(self, sr: str): return rx.redirect(f"/expense/add?copy={sr}")

    @rx.var
    def filtered_list(self) -> list[dict]:
        data = self.bill_list
        if self.filter_entity and self.filter_entity != "All Entities": data = [j for j in data if j["entity_name"] == self.filter_entity]
        if self.filter_period and self.filter_period != "All Periods": data = [j for j in data if j["period"] == self.filter_period]
        if self.filter_gl and self.filter_gl != "All GLs": data = [j for j in data if self.filter_gl in j["gl_list"]]
        if self.filter_search:
            s = self.filter_search.lower()
            data = [j for j in data if s in j["sr_number"].lower() or s in j["narration"].lower() or s in j["vendor_name"].lower() or s in j["document_number"].lower()]
        return data
    @rx.var
    def result_count(self) -> int: return len(self.filtered_list)
    @rx.var
    def entity_filter_options(self) -> list[str]: return ["All Entities"] + self.entity_names
    @rx.var
    def period_filter_options(self) -> list[str]: return ["All Periods"] + self.period_list
    @rx.var
    def gl_filter_options(self) -> list[str]: return ["All GLs"] + self.gl_names
    @rx.var
    def has_view(self) -> bool: return self.viewing_sr != ""


def _view_line_row(line: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(line["gl_name"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.cond(line["has_dr"] == "yes", rx.text("₹ ", line["dr_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.text("—", color="#D1D5DB")), text_align="right"),
        rx.table.cell(rx.cond(line["has_cr"] == "yes", rx.text("₹ ", line["cr_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.text("—", color="#D1D5DB")), text_align="right"),
    )

def _bill_row(b: dict, index: int) -> rx.Component:
    is_void = b["is_void"] == "Yes"; is_draft = b["is_draft"] == "Yes"
    is_active = ExpListState.viewing_sr == b["sr_number"]
    return rx.table.row(
        rx.table.cell(rx.text(b["date"], font_size="11px")),
        rx.table.cell(rx.text(b["sr_number"], font_size="11px", font_weight="600", font_family="'JetBrains Mono', monospace", color="#E5484D")),
        rx.table.cell(rx.text(b["entity_name"], font_size="11px", font_weight="500")),
        rx.table.cell(rx.text(b["document_number"], font_size="11px", color="#6B7280")),
        rx.table.cell(rx.text(b["vendor_name"], font_size="11px", color="#6B7280")),
        rx.table.cell(rx.text(b["narration"], font_size="11px", color="#6B7280", max_width="140px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.text(b["period"], font_size="11px")),
        rx.table.cell(rx.text("₹ ", b["ded_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text(b["terms"], font_size="11px", color="#6B7280")),
        rx.table.cell(rx.text("₹ ", b["gross_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500"), text_align="right"),
        rx.table.cell(rx.text("₹ ", b["cgst_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", b["sgst_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", b["igst_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", b["tds_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", b["tcs_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace"), text_align="right"),
        rx.table.cell(rx.text("₹ ", b["net_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color="#E5484D"), text_align="right"),
        rx.table.cell(rx.cond(is_draft, rx.badge("Yes", color_scheme="yellow", size="1"), rx.text("No", font_size="11px", color="#9CA3AF")), text_align="center"),
        rx.table.cell(rx.cond(is_void, rx.badge("VOID", color_scheme="red", size="1"), rx.text("—", color="#D1D5DB")), text_align="center"),
        rx.table.cell(rx.text(b["void_date"], font_size="11px", color="#6B7280")),
        rx.table.cell(rx.hstack(rx.button("View", on_click=ExpListState.view_bill(b["sr_number"]), variant=rx.cond(is_active, "solid", "outline"), color_scheme="blue", size="1"), rx.button("Edit", on_click=ExpListState.edit_bill(b["sr_number"]), variant="outline", size="1"), rx.button("Copy", on_click=ExpListState.copy_bill(b["sr_number"]), variant="outline", color_scheme="green", size="1"), spacing="1")),
        bg=rx.cond(is_active, "#FFF1F1", "white"), _hover={"bg": rx.cond(is_active, "#FFF1F1", "#F7F8FA")},
    )


def exp_list_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(rx.hstack(rx.box(rx.text("EB", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #E5484D, #F76B15)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Expense Bills", size="4"), rx.text(ExpListState.result_count, " bills", font_size="11px", color="#9CA3AF")), spacing="3"), rx.link(rx.button("+ New Expense Bill", color_scheme="red", size="2"), href="/expense/add"), justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100"),
        rx.box(
            rx.hstack(rx.input(value=ExpListState.filter_search, on_change=ExpListState.set_filter_search, placeholder="Search vendor, narration, doc no...", size="2", width="260px"), rx.select(ExpListState.entity_filter_options, value=ExpListState.filter_entity, on_change=ExpListState.set_filter_entity, size="2"), rx.select(ExpListState.period_filter_options, value=ExpListState.filter_period, on_change=ExpListState.set_filter_period, size="2"), rx.select(ExpListState.gl_filter_options, value=ExpListState.filter_gl, on_change=ExpListState.set_filter_gl, size="2"), rx.button("Clear", on_click=ExpListState.clear_filters, variant="outline", size="2"), spacing="3", margin_bottom="16px"),
            rx.box(rx.table.root(rx.table.header(rx.table.row(
                rx.table.column_header_cell("Date"), rx.table.column_header_cell("Expense #"), rx.table.column_header_cell("Entity"), rx.table.column_header_cell("Doc No."),
                rx.table.column_header_cell("Name"), rx.table.column_header_cell("Narration"), rx.table.column_header_cell("Period"),
                rx.table.column_header_cell("Other Ded.", text_align="right"), rx.table.column_header_cell("Terms"),
                rx.table.column_header_cell("Gross", text_align="right"), rx.table.column_header_cell("CGST", text_align="right"),
                rx.table.column_header_cell("SGST", text_align="right"), rx.table.column_header_cell("IGST", text_align="right"),
                rx.table.column_header_cell("TDS", text_align="right"), rx.table.column_header_cell("TCS", text_align="right"),
                rx.table.column_header_cell("Net Amt", text_align="right"),
                rx.table.column_header_cell("Draft?", text_align="center"), rx.table.column_header_cell("Void?", text_align="center"),
                rx.table.column_header_cell("Void Date"), rx.table.column_header_cell("Actions"),
            )), rx.table.body(rx.foreach(ExpListState.filtered_list, lambda b, idx: _bill_row(b, idx))), width="100%"), bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow_x="auto"),
            # View panel
            rx.cond(ExpListState.has_view, rx.box(
                rx.hstack(rx.hstack(rx.text("GL ENTRIES — ", font_size="11px", font_weight="700", color="#6B7280"), rx.text(ExpListState.viewing_sr, font_size="11px", font_weight="700", color="#E5484D", font_family="'JetBrains Mono', monospace"), spacing="1"), rx.button(rx.icon("x", size=14), on_click=ExpListState.close_view, variant="ghost", size="1"), justify="between", padding="12px 20px", border_bottom="2px solid #E5484D"),
                rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("#", width="40px", text_align="center"), rx.table.column_header_cell("GL Account"), rx.table.column_header_cell("Debit (₹)", text_align="right"), rx.table.column_header_cell("Credit (₹)", text_align="right"))), rx.table.body(rx.foreach(ExpListState.view_lines, lambda line, idx: _view_line_row(line, idx))), width="100%"), padding="0 20px 16px"),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_top="16px",
            ), rx.fragment()),
            padding="24px 28px 60px",
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=ExpListState.load_data,
    ))
