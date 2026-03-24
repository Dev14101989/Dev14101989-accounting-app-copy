"""Bank Excluded List — excluded transactions, can re-include to Clear."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr


class BankExcludedState(rx.State):
    items: list[dict] = []
    message: str = ""

    def _fmt_date(self, raw) -> str:
        if not raw: return ""
        s = str(raw)
        if "-" in s and len(s) >= 10:
            p = s[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return s

    def load_data(self):
        client = get_client()
        if not client: return
        res = client.table("bank_statement_import").select("*, entity:entity_id(name), bank_gl:bank_gl_id(name)").eq("status", "Excluded").order("id", desc=True).execute()
        self.items = [{
            "id": r["id"],
            "txn_ref": r.get("txn_ref", "") or "",
            "date": self._fmt_date(r.get("txn_date")),
            "entity_name": r["entity"]["name"] if r.get("entity") and isinstance(r["entity"], dict) else "",
            "bank_name": r["bank_gl"]["name"] if r.get("bank_gl") and isinstance(r["bank_gl"], dict) else "",
            "narration": r.get("narration", "") or "",
            "amount": str(r.get("amount", 0)),
            "amount_fmt": fmt_inr(float(r.get("amount", 0))),
            "selected": "no",
        } for r in (res.data or [])]

    @rx.var
    def item_count(self) -> int: return len(self.items)
    @rx.var
    def selected_count(self) -> int: return len([i for i in self.items if i["selected"] == "yes"])

    def toggle_select(self, item_id: int):
        self.items = [{**i, "selected": "yes" if i["selected"] == "no" else "no"} if i["id"] == item_id else i for i in self.items]

    def select_all(self, v: bool):
        val = "yes" if v else "no"
        self.items = [{**i, "selected": val} for i in self.items]

    @rx.var
    def all_selected(self) -> bool:
        return len(self.items) > 0 and all(i["selected"] == "yes" for i in self.items)

    def include_item(self, item_id: int):
        """Move back to Pending (Clear stage)."""
        client = get_client()
        if not client: return
        try:
            client.table("bank_statement_import").update({"status": "Pending"}).eq("id", item_id).execute()
            self.items = [i for i in self.items if i["id"] != item_id]
            self.message = "Included — moved to Clear"
        except Exception as e:
            self.message = f"Error: {str(e)[:80]}"

    def bulk_include(self):
        selected = [i for i in self.items if i["selected"] == "yes"]
        for item in selected:
            self.include_item(item["id"])
        self.message = f"{len(selected)} transactions included"


def _excluded_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=item["selected"] == "yes", on_change=lambda v: BankExcludedState.toggle_select(item["id"])), text_align="center", width="35px"),
        rx.table.cell(rx.text(item["txn_ref"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500")),
        rx.table.cell(rx.text(item["date"], font_size="11px")),
        rx.table.cell(rx.text(item["entity_name"], font_size="11px", font_weight="500")),
        rx.table.cell(rx.text(item["bank_name"], font_size="11px", color="#5C6475")),
        rx.table.cell(rx.text(item["narration"], font_size="11px", color="#5C6475", max_width="250px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        rx.table.cell(rx.text("₹ ", item["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="700"), text_align="right"),
        rx.table.cell(rx.button("Include", on_click=BankExcludedState.include_item(item["id"]), size="1", color_scheme="green"), text_align="center"),
    )


def bank_excluded_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(rx.box(rx.text("EX", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #DC2626, #F76B15)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Excluded Transactions", size="4"), rx.text(BankExcludedState.item_count, " excluded", font_size="11px", color="#94A3B8")), spacing="3"),
            rx.hstack(
                rx.cond(BankExcludedState.selected_count > 0, rx.hstack(rx.text(BankExcludedState.selected_count, " selected", font_size="12px"), rx.button("Include Selected", on_click=BankExcludedState.bulk_include, size="2", color_scheme="green"), spacing="2"), rx.fragment()),
                rx.cond(BankExcludedState.message != "", rx.badge(BankExcludedState.message, color_scheme="green", size="2"), rx.fragment()),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(
            rx.box(
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell(rx.checkbox(checked=BankExcludedState.all_selected, on_change=BankExcludedState.select_all), width="35px"),
                        rx.table.column_header_cell("Txn Ref"),
                        rx.table.column_header_cell("Date"),
                        rx.table.column_header_cell("Entity"),
                        rx.table.column_header_cell("Bank Name"),
                        rx.table.column_header_cell("Narration"),
                        rx.table.column_header_cell("Amount", text_align="right"),
                        rx.table.column_header_cell("Action", text_align="center", width="80px"),
                    )),
                    rx.table.body(rx.foreach(BankExcludedState.items, lambda item, idx: _excluded_row(item, idx))),
                    width="100%",
                ),
                bg="white", border_radius="12px", border="1px solid #E1E5EE", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)", overflow_x="auto",
            ),
            padding="24px 28px 60px",
        ),
        min_height="100vh", bg="#F4F6F9", on_mount=BankExcludedState.load_data,
    ))
