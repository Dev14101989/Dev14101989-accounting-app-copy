"""Master: Chart of Accounts — multi-column with add new + per-row edit."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class ChartOfAccountsState(rx.State):
    items: list[dict] = []
    editing_ids: list[int] = []
    filter_text: str = ""
    sort_asc: bool = True
    gl_type_1_opts: list[str] = []
    gl_type_2_opts: list[str] = []
    gl_type_3_opts: list[str] = []
    gl_type_4_opts: list[str] = []
    gl_subtype_1_opts: list[str] = []
    gl_subtype_2_opts: list[str] = []
    gl_subtype_3_opts: list[str] = []
    gl_subtype_4_opts: list[str] = []

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("gl").select(
            "id, name, gl_type_1, gl_type_2, gl_type_3, gl_type_4, gl_subtype_1, gl_subtype_2, gl_subtype_3, gl_subtype_4"
        ).order("name").execute()
        self.items = res.data or []
        for attr, table in [
            ("gl_type_1_opts", "gl_type_1"), ("gl_type_2_opts", "gl_type_2"),
            ("gl_type_3_opts", "gl_type_3"), ("gl_type_4_opts", "gl_type_4"),
            ("gl_subtype_1_opts", "gl_subtype_1"), ("gl_subtype_2_opts", "gl_subtype_2"),
            ("gl_subtype_3_opts", "gl_subtype_3"), ("gl_subtype_4_opts", "gl_subtype_4"),
        ]:
            try:
                r = client.table(table).select("name").order("name").execute()
                setattr(self, attr, [row["name"] for row in (r.data or [])])
            except Exception:
                setattr(self, attr, [])

    def start_edit(self, item_id: int):
        if item_id not in self.editing_ids:
            self.editing_ids = self.editing_ids + [item_id]

    def cancel_edit(self, item_id: int):
        self.editing_ids = [i for i in self.editing_ids if i != item_id]
        self.load_data()

    def update_field(self, item_id: int, field: str, val: str):
        self.items = [{**i, field: val} if i["id"] == item_id else i for i in self.items]

    def save_row(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item or not item.get("name", "").strip():
            return rx.window_alert("Account name cannot be empty.")
        client = get_client()
        if client:
            update_data = {"name": item["name"].strip()}
            for k in ["gl_type_1","gl_type_2","gl_type_3","gl_type_4","gl_subtype_1","gl_subtype_2","gl_subtype_3","gl_subtype_4"]:
                update_data[k] = item.get(k) or None
            client.table("gl").update(update_data).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def add_new(self):
        client = get_client()
        if client:
            import time
            placeholder = f"New Account {int(time.time()) % 100000}"
            res = client.table("gl").insert({"name": placeholder}).execute()
            if res.data:
                new_id = res.data[0]["id"]
                self.items = [res.data[0]] + self.items
                self.editing_ids = self.editing_ids + [new_id]

    def set_filter(self, value: str):
        self.filter_text = value

    def toggle_sort(self):
        self.sort_asc = not self.sort_asc

    @rx.var
    def filtered_items(self) -> list[dict]:
        data = self.items
        if self.filter_text:
            ft = self.filter_text.lower()
            data = [i for i in data if any(ft in str(i.get(k, "")).lower() for k in ["name","gl_type_1","gl_type_2","gl_subtype_1","gl_subtype_2"])]
        return sorted(data, key=lambda i: str(i.get("name", "")).lower(), reverse=not self.sort_asc)

    @rx.var
    def edit_count(self) -> int:
        return len(self.editing_ids)


def _make_cell_name(item: dict, is_editing):
    return rx.table.cell(rx.cond(
        is_editing,
        rx.input(value=item["name"], on_change=lambda v: ChartOfAccountsState.update_field(item["id"], "name", v), placeholder="Account name...", font_size="12px"),
        rx.text(item["name"], font_size="12px", font_weight="500"),
    ))

def _make_cell_select(item: dict, key: str, opts, is_editing):
    return rx.table.cell(rx.cond(
        is_editing,
        rx.select(opts, placeholder="—", value=item[key], on_change=lambda v: ChartOfAccountsState.update_field(item["id"], key, v), size="1"),
        rx.cond(item[key], rx.text(item[key], font_size="12px", color="#1A1D23"), rx.text("—", font_size="12px", color="#D1D5DB")),
    ))

def coa_row(item: dict, index: int) -> rx.Component:
    is_editing = ChartOfAccountsState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="monospace"), text_align="center"),
        _make_cell_name(item, is_editing),
        _make_cell_select(item, "gl_type_1", ChartOfAccountsState.gl_type_1_opts, is_editing),
        _make_cell_select(item, "gl_type_2", ChartOfAccountsState.gl_type_2_opts, is_editing),
        _make_cell_select(item, "gl_type_3", ChartOfAccountsState.gl_type_3_opts, is_editing),
        _make_cell_select(item, "gl_subtype_1", ChartOfAccountsState.gl_subtype_1_opts, is_editing),
        _make_cell_select(item, "gl_subtype_2", ChartOfAccountsState.gl_subtype_2_opts, is_editing),
        _make_cell_select(item, "gl_subtype_3", ChartOfAccountsState.gl_subtype_3_opts, is_editing),
        _make_cell_select(item, "gl_subtype_4", ChartOfAccountsState.gl_subtype_4_opts, is_editing),
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=ChartOfAccountsState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=ChartOfAccountsState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=ChartOfAccountsState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def chart_of_accounts_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("CoA", font_weight="700", font_size="9px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #6E56CF, #4F6EF7)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Chart of Accounts", size="4"), rx.text(ChartOfAccountsState.filtered_items.length(), " accounts", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(ChartOfAccountsState.edit_count > 0, rx.badge(ChartOfAccountsState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
                rx.button("+ Add New", on_click=ChartOfAccountsState.add_new, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter...", value=ChartOfAccountsState.filter_text, on_change=ChartOfAccountsState.set_filter, width="400px", margin_bottom="16px"),
            rx.box(
                rx.table.root(
                    rx.table.header(rx.table.row(
                        rx.table.column_header_cell("#", width="40px", text_align="center"),
                        rx.table.column_header_cell(rx.hstack(rx.text("Name *"), rx.icon("arrow-up-down", size=10, cursor="pointer", on_click=ChartOfAccountsState.toggle_sort), spacing="1")),
                        rx.table.column_header_cell("Type 1 *"),
                        rx.table.column_header_cell("Type 2"),
                        rx.table.column_header_cell("Type 3"),
                        rx.table.column_header_cell("Subtype 1 *"),
                        rx.table.column_header_cell("Subtype 2"),
                        rx.table.column_header_cell("Subtype 3"),
                        rx.table.column_header_cell("Subtype 4"),
                        rx.table.column_header_cell("Action", width="130px", text_align="center"),
                    )),
                    rx.table.body(rx.foreach(ChartOfAccountsState.filtered_items, lambda item, idx: coa_row(item, idx))),
                    width="100%",
                ),
                overflow_x="auto",
            ),
            bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="20px", box_shadow="0 1px 2px rgba(0,0,0,0.05)",
        ), max_width="1500px", margin="0 auto", padding="24px"),
        min_height="100vh", bg="#F7F8FA", on_mount=ChartOfAccountsState.load_data,
    ))
