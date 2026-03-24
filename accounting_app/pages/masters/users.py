"""Master: User Management — name + role dropdown, with add new."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class UsersState(rx.State):
    items: list[dict] = []
    roles: list[str] = []
    role_map: dict = {}
    editing_ids: list[int] = []
    filter_text: str = ""
    sort_asc: bool = True

    def load_data(self):
        client = get_client()
        if client:
            res = client.table("app_user").select("id, name, role_id").order("name").execute()
            self.items = res.data or []
            res2 = client.table("user_role").select("id, name").order("name").execute()
            roles_data = res2.data or []
            self.roles = [r["name"] for r in roles_data]
            self.role_map = {r["id"]: r["name"] for r in roles_data}

    def start_edit(self, item_id: int):
        if item_id not in self.editing_ids:
            self.editing_ids = self.editing_ids + [item_id]

    def cancel_edit(self, item_id: int):
        self.editing_ids = [i for i in self.editing_ids if i != item_id]
        self.load_data()

    def update_name(self, item_id: int, val: str):
        self.items = [{**i, "name": val} if i["id"] == item_id else i for i in self.items]

    def update_role(self, item_id: int, role_name: str):
        # Find role_id from name
        role_id = None
        for rid, rname in self.role_map.items():
            if rname == role_name:
                role_id = rid
                break
        self.items = [{**i, "role_id": role_id, "_role_name": role_name} if i["id"] == item_id else i for i in self.items]

    def save_row(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item or not item["name"].strip():
            return rx.window_alert("User name cannot be empty.")
        client = get_client()
        if client:
            client.table("app_user").update({
                "name": item["name"].strip(),
                "role_id": item.get("role_id"),
            }).eq("id", item_id).execute()
        self.editing_ids = [i for i in self.editing_ids if i != item_id]

    def add_new(self):
        client = get_client()
        if client:
            import time; res = client.table("app_user").insert({"name": f"New User {int(time.time()) % 100000}", "role_id": None}).execute()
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
        # Enrich with role name
        data = [{**i, "_role_name": self.role_map.get(i.get("role_id"), "") or ""} for i in data]
        if self.filter_text:
            ft = self.filter_text.lower()
            data = [i for i in data if ft in i["name"].lower() or ft in i.get("_role_name", "").lower()]
        return sorted(data, key=lambda i: i["name"].lower(), reverse=not self.sort_asc)

    @rx.var
    def edit_count(self) -> int:
        return len(self.editing_ids)


def user_row(item: dict, index: int) -> rx.Component:
    is_editing = UsersState.editing_ids.contains(item["id"])
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        # Name
        rx.table.cell(rx.cond(
            is_editing,
            rx.input(value=item["name"], on_change=lambda val: UsersState.update_name(item["id"], val), placeholder="User name...", font_weight="500", font_size="13px"),
            rx.text(item["name"], font_size="13px", font_weight="500"),
        )),
        # Role
        rx.table.cell(rx.cond(
            is_editing,
            rx.select(
                UsersState.roles,
                placeholder="Select role...",
                value=item["_role_name"],
                on_change=lambda val: UsersState.update_role(item["id"], val),
                size="2",
            ),
            rx.cond(
                item["_role_name"],
                rx.badge(item["_role_name"], color_scheme="blue"),
                rx.text("—", color="#94A3B8"),
            ),
        )),
        # Action
        rx.table.cell(rx.cond(
            is_editing,
            rx.hstack(
                rx.button("Save", on_click=UsersState.save_row(item["id"]), size="1", color_scheme="blue"),
                rx.button("Cancel", on_click=UsersState.cancel_edit(item["id"]), size="1", variant="outline"),
                spacing="2",
            ),
            rx.button("Edit", on_click=UsersState.start_edit(item["id"]), size="1", variant="outline"),
        ), text_align="center"),
    )


def users_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("UM", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #7C3AED, #4361EE)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("User Management", size="4"), rx.text(UsersState.filtered_items.length(), " users", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            rx.hstack(
                rx.cond(UsersState.edit_count > 0, rx.badge(UsersState.edit_count, " editing", color_scheme="yellow"), rx.fragment()),
                rx.button("+ Add New", on_click=UsersState.add_new, size="2", color_scheme="green"),
                spacing="3",
            ),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter by name or role...", value=UsersState.filter_text, on_change=UsersState.set_filter, width="300px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=UsersState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("Role", width="200px"),
                    rx.table.column_header_cell("Action", width="140px", text_align="center"),
                )),
                rx.table.body(rx.foreach(UsersState.filtered_items, lambda item, idx: user_row(item, idx))),
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
        ), max_width="900px", margin="0 auto", padding="24px"),
        min_height="100vh", bg="#F4F6F9", on_mount=UsersState.load_data,
    ))
