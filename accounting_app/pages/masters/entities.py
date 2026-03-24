"""Master: Entities — modal add/edit with GST, PAN, close settings."""
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout


class EntitiesState(rx.State):
    items: list[dict] = []
    filter_text: str = ""
    sort_asc: bool = True

    # Modal state
    show_modal: bool = False
    editing_id: int = 0  # 0 = new entity
    form_name: str = ""
    form_gst_no: str = ""
    form_pan_no: str = ""
    form_closed_date: str = ""
    form_closed_period: str = ""
    modal_message: str = ""

    def load_data(self):
        client = get_client()
        if client:
            res = client.table("entity").select("id, name, gst_no, pan_no, closed_date, closed_period").order("name").execute()
            items = []
            for r in (res.data or []):
                cd = r.get("closed_date") or ""
                # Convert YYYY-MM-DD to DD/MM/YYYY for display
                if cd and "-" in cd and len(cd) == 10:
                    p = cd.split("-")
                    cd = f"{p[2]}/{p[1]}/{p[0]}"
                items.append({
                    "id": r["id"],
                    "name": r.get("name", "") or "",
                    "gst_no": r.get("gst_no", "") or "",
                    "pan_no": r.get("pan_no", "") or "",
                    "closed_date": cd,
                    "closed_period": r.get("closed_period", "") or "",
                })
            self.items = items

    def open_add_modal(self):
        self.editing_id = 0
        self.form_name = ""
        self.form_gst_no = ""
        self.form_pan_no = ""
        self.form_closed_date = ""
        self.form_closed_period = ""
        self.modal_message = ""
        self.show_modal = True

    def open_edit_modal(self, item_id: int):
        item = next((i for i in self.items if i["id"] == item_id), None)
        if not item:
            return
        self.editing_id = item_id
        self.form_name = item["name"]
        self.form_gst_no = item["gst_no"]
        self.form_pan_no = item["pan_no"]
        self.form_closed_date = item["closed_date"]
        self.form_closed_period = item["closed_period"]
        self.modal_message = ""
        self.show_modal = True

    def close_modal(self):
        self.show_modal = False
        self.modal_message = ""

    def set_form_name(self, v: str): self.form_name = v
    def set_form_gst_no(self, v: str): self.form_gst_no = v
    def set_form_pan_no(self, v: str): self.form_pan_no = v
    def set_form_closed_date(self, v: str): self.form_closed_date = v
    def set_form_closed_period(self, v: str): self.form_closed_period = v
    def clear_closed_date(self): self.form_closed_date = ""
    def clear_closed_period(self): self.form_closed_period = ""

    def save_entity(self):
        name = self.form_name.strip()
        if not name:
            self.modal_message = "Entity name is required."
            return

        # Convert DD/MM/YYYY to YYYY-MM-DD for DB
        db_closed_date = None
        if self.form_closed_date.strip():
            try:
                p = self.form_closed_date.strip().split("/")
                db_closed_date = f"{p[2]}-{p[1]}-{p[0]}"
            except Exception:
                self.modal_message = "Invalid date format. Use DD/MM/YYYY."
                return

        data = {
            "name": name,
            "gst_no": self.form_gst_no.strip() or None,
            "pan_no": self.form_pan_no.strip() or None,
            "closed_date": db_closed_date,
            "closed_period": self.form_closed_period.strip() or None,
        }

        client = get_client()
        if not client:
            self.modal_message = "No database connection."
            return

        try:
            if self.editing_id == 0:
                # Insert new entity
                client.table("entity").insert(data).execute()
            else:
                # Update existing entity
                client.table("entity").update(data).eq("id", self.editing_id).execute()
            self.show_modal = False
            self.modal_message = ""
            self.load_data()
        except Exception as e:
            self.modal_message = f"Error: {str(e)[:100]}"

    def set_filter(self, value: str):
        self.filter_text = value

    def toggle_sort(self):
        self.sort_asc = not self.sort_asc

    @rx.var
    def periods_list(self) -> list[str]:
        months = ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
        return [f"{m}-{y}" for y in range(2024, 2028) for m in months]

    @rx.var
    def filtered_items(self) -> list[dict]:
        data = self.items
        if self.filter_text:
            ft = self.filter_text.lower()
            data = [i for i in data if ft in i["name"].lower() or ft in i.get("gst_no", "").lower() or ft in i.get("pan_no", "").lower()]
        return sorted(data, key=lambda i: i["name"].lower(), reverse=not self.sort_asc)

    @rx.var
    def modal_title(self) -> str:
        return "Edit Entity" if self.editing_id > 0 else "Add New Entity"


def _entity_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(item["name"], font_size="13px", font_weight="500")),
        rx.table.cell(rx.text(item["gst_no"], font_size="12px", color="#5C6475")),
        rx.table.cell(rx.text(item["pan_no"], font_size="12px", color="#5C6475")),
        rx.table.cell(rx.text(item["closed_date"], font_size="12px", color="#5C6475")),
        rx.table.cell(rx.text(item["closed_period"], font_size="12px", color="#5C6475")),
        rx.table.cell(
            rx.button("Edit", on_click=EntitiesState.open_edit_modal(item["id"]), size="1", variant="outline"),
            text_align="center",
        ),
    )


def entities_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("EN", font_weight="700", font_size="10px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #7C3AED, #4361EE)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("Entities", size="4"), rx.text(EntitiesState.filtered_items.length(), " entities", font_size="11px", color="#94A3B8")),
                spacing="3",
            ),
            rx.button("+ Add New", on_click=EntitiesState.open_add_modal, size="2", color_scheme="green"),
            justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E1E5EE", position="sticky", top="0", z_index="100",
        ),
        rx.box(rx.box(
            rx.input(placeholder="Filter by name, GST, PAN...", value=EntitiesState.filter_text, on_change=EntitiesState.set_filter, width="350px", margin_bottom="16px"),
            rx.table.root(
                rx.table.header(rx.table.row(
                    rx.table.column_header_cell("#", width="50px", text_align="center"),
                    rx.table.column_header_cell(rx.hstack(rx.text("Name"), rx.icon("arrow-up-down", size=12, cursor="pointer", on_click=EntitiesState.toggle_sort), spacing="2")),
                    rx.table.column_header_cell("GST No"),
                    rx.table.column_header_cell("PAN No"),
                    rx.table.column_header_cell("Closed Date"),
                    rx.table.column_header_cell("Closed Period"),
                    rx.table.column_header_cell("Action", width="80px", text_align="center"),
                )),
                rx.table.body(rx.foreach(EntitiesState.filtered_items, lambda item, idx: _entity_row(item, idx))),
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE", padding="20px", box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
        ), max_width="1100px", margin="0 auto", padding="24px"),

        # ── Add/Edit Modal ──
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title(EntitiesState.modal_title),
                rx.alert_dialog.description(rx.box(
                    rx.cond(EntitiesState.modal_message != "", rx.box(rx.text(EntitiesState.modal_message, color="#DC2626", font_size="12px"), margin_bottom="12px"), rx.fragment()),
                    rx.vstack(
                        rx.box(
                            rx.hstack(rx.text("Entity Name", font_size="11px", font_weight="600", color="#5C6475"), rx.text(" *", color="#DC2626", font_weight="700"), spacing="0"),
                            rx.input(value=EntitiesState.form_name, on_change=EntitiesState.set_form_name, placeholder="e.g. Beacon Consulting LLP", size="2", margin_top="4px", width="100%"),
                        ),
                        rx.hstack(
                            rx.box(
                                rx.text("GST No", font_size="11px", font_weight="600", color="#5C6475"),
                                rx.input(value=EntitiesState.form_gst_no, on_change=EntitiesState.set_form_gst_no, placeholder="e.g. 27AABCU9603R1ZM", size="2", margin_top="4px", width="100%"),
                                flex="1",
                            ),
                            rx.box(
                                rx.text("PAN No", font_size="11px", font_weight="600", color="#5C6475"),
                                rx.input(value=EntitiesState.form_pan_no, on_change=EntitiesState.set_form_pan_no, placeholder="e.g. AABCU9603R", size="2", margin_top="4px", width="100%"),
                                flex="1",
                            ),
                            spacing="4", width="100%",
                        ),
                        rx.hstack(
                            rx.box(
                                rx.text("Closed Date", font_size="11px", font_weight="600", color="#5C6475"),
                                rx.hstack(
                                    rx.input(value=EntitiesState.form_closed_date, on_change=EntitiesState.set_form_closed_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px", flex="1"),
                                    rx.cond(
                                        EntitiesState.form_closed_date != "",
                                        rx.icon_button(rx.icon("x", size=12), on_click=EntitiesState.clear_closed_date, variant="ghost", size="1", color_scheme="red", margin_top="4px"),
                                        rx.fragment(),
                                    ),
                                    spacing="1", width="100%",
                                ),
                                flex="1",
                            ),
                            rx.box(
                                rx.text("Closed Period", font_size="11px", font_weight="600", color="#5C6475"),
                                rx.hstack(
                                    rx.select(EntitiesState.periods_list, value=EntitiesState.form_closed_period, on_change=EntitiesState.set_form_closed_period, placeholder="Select period...", size="2", margin_top="4px", flex="1"),
                                    rx.cond(
                                        EntitiesState.form_closed_period != "",
                                        rx.icon_button(rx.icon("x", size=12), on_click=EntitiesState.clear_closed_period, variant="ghost", size="1", color_scheme="red", margin_top="4px"),
                                        rx.fragment(),
                                    ),
                                    spacing="1", width="100%",
                                ),
                                flex="1",
                            ),
                            spacing="4", width="100%",
                        ),
                        spacing="3", width="100%",
                    ),
                )),
                rx.hstack(
                    rx.button("Cancel", on_click=EntitiesState.close_modal, variant="outline", size="2"),
                    rx.button("Save", on_click=EntitiesState.save_entity, size="2", color_scheme="blue"),
                    spacing="3", justify="end", margin_top="16px",
                ),
                on_escape_key_down=EntitiesState.close_modal,
                max_width="520px",
            ),
            open=EntitiesState.show_modal,
            on_open_change=lambda v: EntitiesState.close_modal(),
        ),

        min_height="100vh", bg="#F4F6F9", on_mount=EntitiesState.load_data,
    ))
