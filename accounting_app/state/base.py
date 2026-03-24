"""
Base state — shared across all pages.
Handles: current user, entity list, GL list, common lookups.
"""
import reflex as rx
from typing import Optional
from accounting_app.state.supabase_client import get_client


class AppState(rx.State):
    """Global app state available to all pages."""

    # Current user
    current_user_id: int = 0
    current_user_name: str = ""
    current_user_role: str = ""

    # Common lookup data (loaded once, used everywhere)
    entities: list[dict] = []
    cost_centers: list[dict] = []
    gl_accounts: list[dict] = []
    tds_sections: list[dict] = []
    periods: list[str] = []

    # Sidebar
    sidebar_open: bool = True

    def toggle_sidebar(self):
        self.sidebar_open = not self.sidebar_open

    def load_lookups(self):
        """Load all dropdown data from Supabase. Call once on app init."""
        client = get_client()
        if not client:
            return

        # Entities
        res = client.table("entity").select("id, name").order("name").execute()
        self.entities = res.data or []

        # Cost Centers
        res = client.table("cost_center").select("id, name").order("name").execute()
        self.cost_centers = res.data or []

        # GL Accounts
        res = client.table("gl").select("id, name, gl_type_1, gl_type_2, gl_subtype_1, terms, gst_number").order("name").execute()
        self.gl_accounts = res.data or []

        # TDS Sections
        res = client.table("tds_section").select("id, name").order("name").execute()
        self.tds_sections = res.data or []

        # Generate periods (Apr-2024 to Mar-2027)
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = []
        for year in range(2024, 2028):
            for m in months:
                self.periods.append(f"{m}-{year}")

    @rx.var
    def entity_names(self) -> list[str]:
        return [e["name"] for e in self.entities]

    @rx.var
    def gl_names(self) -> list[str]:
        return [g["name"] for g in self.gl_accounts]

    @rx.var
    def cost_center_names(self) -> list[str]:
        return [c["name"] for c in self.cost_centers]

    @rx.var
    def tds_section_names(self) -> list[str]:
        return [t["name"] for t in self.tds_sections]

    @rx.var
    def debtor_gl_names(self) -> list[str]:
        """GL accounts where gl_type_2 = Sundry Debtors (for Invoice customer dropdown)."""
        return [g["name"] for g in self.gl_accounts if g.get("gl_type_2") == "Sundry Debtors"]

    @rx.var
    def creditor_gl_names(self) -> list[str]:
        """GL accounts where gl_type_2 = Sundry Creditors (for Expense Bill vendor dropdown)."""
        return [g["name"] for g in self.gl_accounts if g.get("gl_type_2") == "Sundry Creditors"]

    @rx.var
    def bank_gl_names(self) -> list[str]:
        """GL accounts where subtype = Bank (for Banking pages)."""
        return [g["name"] for g in self.gl_accounts if g.get("gl_subtype_1") == "Bank"]
