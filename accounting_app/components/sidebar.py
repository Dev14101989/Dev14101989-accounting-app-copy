"""
Sidebar — collapsible to icon-only (60px) or full (250px), with collapsible sections.
"""
import reflex as rx


class SidebarState(rx.State):
    open_sections: list[str] = ["Accounting Entries", "Banking", "Accounting", "GL View", "Reports"]
    is_collapsed: bool = False

    def toggle_section(self, title: str):
        if title in self.open_sections:
            self.open_sections = [s for s in self.open_sections if s != title]
        else:
            self.open_sections = self.open_sections + [title]

    def toggle_sidebar(self):
        self.is_collapsed = not self.is_collapsed


NAV_SECTIONS = [
    {"title": "Accounting Entries", "icon": "book-open", "items": [
        {"label": "Journal Entries", "href": "/je/list"},
        {"label": "Inter-Company JE", "href": "/icje/list"},
        {"label": "Sales Invoices", "href": "/invoice/list"},
        {"label": "Expense Bills", "href": "/expense/list"},
    ]},
    {"title": "Banking", "icon": "landmark", "items": [
        {"label": "Upload Statement", "href": "/banking/upload"},
        {"label": "Add Transaction", "href": "/banking/add"},
        {"label": "Clear Transactions", "href": "/banking/clear"},
        {"label": "Approve Transactions", "href": "/banking/approve"},
        {"label": "Transaction List", "href": "/banking/list"},
        {"label": "Excluded List", "href": "/banking/excluded"},
    ]},
    {"title": "Accounting", "icon": "link", "items": [
        {"label": "Transaction Mapping", "href": "/accounting/mapping"},
        {"label": "Mark Void", "href": "/accounting/void"},
    ]},
    {"title": "GL View", "icon": "search", "items": [
        {"label": "GL Ledger", "href": "/gl-view"},
    ]},
    {"title": "Reports", "icon": "bar-chart-3", "items": [
        {"label": "Trial Balance", "href": "/reports/trial-balance"},
    ]},
    {"title": "Masters", "icon": "settings", "items": [
        {"label": "Chart of Accounts", "href": "/masters/chart-of-accounts"},
        {"label": "Entities", "href": "/masters/entities"},
        {"label": "Cost Centers", "href": "/masters/cost-centers"},
        {"label": "TDS Sections", "href": "/masters/tds-sections"},
        {"label": "GL Types", "href": "/masters/gl-types"},
        {"label": "GL SubTypes", "href": "/masters/gl-subtypes"},
        {"label": "GL Type Display Map", "href": "/masters/gl-type-map"},
        {"label": "GL SubType Display Map", "href": "/masters/gl-subtype-map"},
        {"label": "User Management", "href": "/masters/users"},
        {"label": "User Roles", "href": "/masters/user-roles"},
        {"label": "Date Closed", "href": "/masters/date-closed"},
        {"label": "Period Closed", "href": "/masters/period-closed"},
    ]},
]


def nav_item(item: dict) -> rx.Component:
    return rx.link(
        rx.text(
            item["label"], font_size="13px", color="#1A1D23",
            _hover={"color": "#4F6EF7"},
            padding="6px 16px 6px 36px", width="100%", cursor="pointer",
        ),
        href=item["href"], width="100%", text_decoration="none",
    )


def nav_section_expanded(section: dict) -> rx.Component:
    """Full section with title + collapsible items."""
    title = section["title"]
    is_open = SidebarState.open_sections.contains(title)
    return rx.box(
        rx.hstack(
            rx.icon(section["icon"], size=16, color="#6B7280"),
            rx.text(title, font_size="11px", font_weight="700", color="#6B7280", text_transform="uppercase", letter_spacing="0.05em"),
            rx.spacer(),
            rx.cond(is_open, rx.icon("chevron-down", size=14, color="#9CA3AF"), rx.icon("chevron-right", size=14, color="#9CA3AF")),
            spacing="2", padding="10px 16px", cursor="pointer",
            _hover={"bg": "#F7F8FA"}, border_radius="6px",
            on_click=SidebarState.toggle_section(title),
        ),
        rx.cond(is_open,
            rx.vstack(*[nav_item(item) for item in section["items"]], spacing="0", width="100%"),
            rx.fragment(),
        ),
        width="100%", margin_bottom="4px",
    )


def nav_section_collapsed(section: dict) -> rx.Component:
    """Icon-only with tooltip showing section title."""
    return rx.tooltip(
        rx.box(
            rx.icon(section["icon"], size=18, color="#6B7280"),
            width="100%", padding="12px 0",
            display="flex", align_items="center", justify_content="center",
            cursor="pointer", border_radius="6px",
            _hover={"bg": "#F7F8FA"},
            on_click=SidebarState.toggle_sidebar,
        ),
        content=section["title"],
        side="right",
    )


def sidebar() -> rx.Component:
    return rx.box(
        # ── Expanded sidebar ──
        rx.cond(SidebarState.is_collapsed,
            # COLLAPSED (60px)
            rx.box(
                # Logo icon
                rx.box(
                    rx.box(
                        rx.text("AC", font_weight="700", font_size="11px", color="white"),
                        width="34px", height="30px", border_radius="8px",
                        bg="linear-gradient(135deg, #4F6EF7, #6E56CF)",
                        display="flex", align_items="center", justify_content="center",
                    ),
                    padding="16px 0", display="flex", justify_content="center",
                    border_bottom="1px solid #E2E5EB",
                ),
                # Section icons
                rx.box(
                    *[nav_section_collapsed(s) for s in NAV_SECTIONS],
                    padding_top="8px", padding_x="6px",
                    overflow_y="auto", flex="1",
                ),
                # Expand button
                rx.box(
                    rx.icon_button(
                        rx.icon("chevron-right", size=16),
                        on_click=SidebarState.toggle_sidebar,
                        variant="ghost", size="2", color_scheme="gray",
                    ),
                    padding="12px 0", display="flex", justify_content="center",
                    border_top="1px solid #E2E5EB",
                ),
                width="60px", height="100vh", bg="white",
                border_right="1px solid #E2E5EB",
                display="flex", flex_direction="column",
                position="fixed", left="0", top="0", z_index="50",
                box_shadow="1px 0 2px rgba(0,0,0,0.05)",
            ),
            # EXPANDED (250px)
            rx.box(
                # Logo + title
                rx.hstack(
                    rx.box(
                        rx.text("AC", font_weight="700", font_size="11px", color="white"),
                        width="34px", height="30px", border_radius="8px",
                        bg="linear-gradient(135deg, #4F6EF7, #6E56CF)",
                        display="flex", align_items="center", justify_content="center",
                    ),
                    rx.box(
                        rx.text("Accounting", font_size="15px", font_weight="700", color="#1A1D23"),
                        rx.text("Software", font_size="11px", color="#9CA3AF"),
                    ),
                    spacing="3", padding="16px", border_bottom="1px solid #E2E5EB",
                ),
                # Sections
                rx.box(
                    *[nav_section_expanded(s) for s in NAV_SECTIONS],
                    padding_top="8px", padding_x="6px",
                    overflow_y="auto", flex="1",
                ),
                # Collapse button
                rx.box(
                    rx.hstack(
                        rx.icon_button(
                            rx.icon("chevron-left", size=16),
                            on_click=SidebarState.toggle_sidebar,
                            variant="ghost", size="2", color_scheme="gray",
                        ),
                        rx.text("Collapse", font_size="11px", color="#9CA3AF"),
                        spacing="2", justify="center",
                    ),
                    padding="12px 16px", border_top="1px solid #E2E5EB",
                ),
                width="250px", height="100vh", bg="white",
                border_right="1px solid #E2E5EB",
                display="flex", flex_direction="column",
                position="fixed", left="0", top="0", z_index="50",
                box_shadow="1px 0 2px rgba(0,0,0,0.05)",
            ),
        ),
    )


def layout(page_content: rx.Component) -> rx.Component:
    return rx.hstack(
        sidebar(),
        rx.box(
            page_content,
            margin_left=rx.cond(SidebarState.is_collapsed, "60px", "250px"),
            width=rx.cond(SidebarState.is_collapsed, "calc(100% - 60px)", "calc(100% - 250px)"),
            min_height="100vh",
            bg="#F7F8FA",
            transition="margin-left 0.2s, width 0.2s",
        ),
        spacing="0",
        width="100%",
        font_family="'DM Sans', sans-serif",
    )
