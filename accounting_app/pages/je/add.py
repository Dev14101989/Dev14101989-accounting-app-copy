"""JE Add page — create new Journal Entry with dynamic line items."""
import json
import reflex as rx
from datetime import date as date_type
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr, num_to_words

# Linkable transaction types for JE (from mapping.py LINKABLE_MAP)
JE_LINKABLE = ["Invoice", "Bill", "JE", "ICJE", "Bank Payment", "Bank Receipt"]
JE_LINKABLE_DB = {
    "Invoice": "Invoice", "Bill": "Expense Bill", "JE": "Journal Entry",
    "ICJE": "Inter-Company JE", "Bank Payment": "Bank Payment", "Bank Receipt": "Bank Receipt",
}


class JEAddState(rx.State):
    # Lookups
    entities: list[dict] = []
    gl_accounts: list[dict] = []
    cost_centers: list[dict] = []
    periods: list[str] = []

    # Header
    je_date: str = ""
    entity_name: str = ""
    period: str = ""
    narration: str = ""
    document_number: str = ""
    document_link: str = ""

    # Lines
    lines: list[dict] = []
    next_line_id: int = 3

    # Cost center
    cc_allocs: list[dict] = []
    show_cc_modal: bool = False

    # Linked transactions
    linked_txn_srs: list[str] = []
    show_linked_modal: bool = False
    linkable_txns: list[dict] = []
    linked_type_filter: str = ""
    linked_search: str = ""

    # Save state
    save_message: str = ""
    is_saving: bool = False

    def load_data(self):
        client = get_client()
        if not client:
            return
        res = client.table("entity").select("id, name").order("name").execute()
        self.entities = res.data or []
        res = client.table("gl").select("id, name, gl_subtype_1").order("name").execute()
        self.gl_accounts = res.data or []
        res = client.table("cost_center").select("id, name").order("name").execute()
        self.cost_centers = res.data or []
        months = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
        self.periods = [f"{m}-{y}" for y in range(2024, 2028) for m in months]

        # Check for copy param
        params = self.router.page.params
        copy_sr = params.get("copy", "")
        if copy_sr:
            self._load_copy_data(client, copy_sr)
        else:
            today = date_type.today()
            self.je_date = today.strftime("%d/%m/%Y")
            self.lines = [
                {"id": 1, "gl_name": "", "name": "", "debit": "", "credit": ""},
                {"id": 2, "gl_name": "", "name": "", "debit": "", "credit": ""},
            ]
            self.next_line_id = 3
            self.cc_allocs = [{"name": "", "pct": ""}]
        self.save_message = ""

    def _load_copy_data(self, client, sr: str):
        """Load JE data for copying — all fields except date (uses today) and status (fresh)."""
        res = client.table("transactions_data").select(
            "*, entity:entity_id(name), gl:gl_id(name)"
        ).eq("sr_number", sr).eq("transaction_type", "Journal Entry").execute()
        rows = res.data or []
        if not rows:
            self.save_message = f"Error: JE {sr} not found for copying"
            return

        first = rows[0]
        entity_name = ""
        if first.get("entity") and isinstance(first["entity"], dict):
            entity_name = first["entity"].get("name", "")

        today = date_type.today()
        self.je_date = today.strftime("%d/%m/%Y")
        self.entity_name = entity_name
        self.period = first.get("period", "")
        self.narration = first.get("narration", "") or ""
        self.document_number = first.get("document_number", "") or ""
        self.document_link = first.get("document_link", "") or ""

        cc = first.get("cost_center_allocation")
        if cc and isinstance(cc, list):
            self.cc_allocs = [{"name": a.get("name", ""), "pct": str(a.get("pct", ""))} for a in cc]
        else:
            self.cc_allocs = [{"name": "", "pct": ""}]

        line_id = 1
        lines = []
        for r in rows:
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            dr = float(r.get("debit", 0) or 0)
            cr = float(r.get("credit", 0) or 0)
            lines.append({
                "id": line_id, "gl_name": gl_name,
                "name": r.get("name", "") or "",
                "debit": str(dr) if dr else "", "credit": str(cr) if cr else "",
            })
            line_id += 1
        self.lines = lines
        self.next_line_id = line_id

    # ── Header setters ──
    def set_je_date(self, v: str): self.je_date = v
    def set_entity_name(self, v: str): self.entity_name = v
    def set_period(self, v: str): self.period = v
    def set_narration(self, v: str): self.narration = v
    def set_document_number(self, v: str): self.document_number = v
    def set_document_link(self, v: str): self.document_link = v

    # ── Line item methods ──
    def add_line(self):
        self.lines = self.lines + [{"id": self.next_line_id, "gl_name": "", "name": "", "debit": "", "credit": ""}]
        self.next_line_id += 1

    def remove_line(self, line_id: int):
        if len(self.lines) > 1:
            self.lines = [l for l in self.lines if l["id"] != line_id]

    def update_line_gl(self, line_id: int, val: str):
        self.lines = [{**l, "gl_name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_name(self, line_id: int, val: str):
        self.lines = [{**l, "name": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_debit(self, line_id: int, val: str):
        self.lines = [{**l, "debit": val} if l["id"] == line_id else l for l in self.lines]

    def update_line_credit(self, line_id: int, val: str):
        self.lines = [{**l, "credit": val} if l["id"] == line_id else l for l in self.lines]

    # ── Cost center methods ──
    def open_cc_modal(self): self.show_cc_modal = True
    def close_cc_modal(self): self.show_cc_modal = False
    def add_cc_row(self):
        self.cc_allocs = self.cc_allocs + [{"name": "", "pct": ""}]
    def remove_cc_row(self, idx: int):
        self.cc_allocs = [a for i, a in enumerate(self.cc_allocs) if i != idx]
    def update_cc_name(self, idx: int, val: str):
        self.cc_allocs = [{**a, "name": val} if i == idx else a for i, a in enumerate(self.cc_allocs)]
    def update_cc_pct(self, idx: int, val: str):
        self.cc_allocs = [{**a, "pct": val} if i == idx else a for i, a in enumerate(self.cc_allocs)]

    # ── Linked transaction methods ──
    def open_linked_modal(self):
        if not self.entity_name:
            self.save_message = "Please select an entity first"
            return
        self._load_linkable_txns()
        self.linked_type_filter = ""
        self.linked_search = ""
        self.show_linked_modal = True

    def close_linked_modal(self):
        self.show_linked_modal = False

    def _load_linkable_txns(self):
        client = get_client()
        if not client:
            return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if not entity_id:
            return
        all_txns = []
        for label, db_type in JE_LINKABLE_DB.items():
            res = client.table("transactions_data").select(
                "sr_number, date, name, narration, debit, credit"
            ).eq("transaction_type", db_type).eq("entity_id", entity_id).order("sr_number", desc=True).execute()
            groups: dict = {}
            for r in (res.data or []):
                sr = r["sr_number"]
                if sr not in groups:
                    raw_date = str(r.get("date", ""))
                    if "-" in raw_date and len(raw_date) == 10:
                        dp = raw_date.split("-")
                        display_date = f"{dp[2]}/{dp[1]}/{dp[0]}"
                    else:
                        display_date = raw_date
                    groups[sr] = {
                        "sr_number": sr, "date": display_date,
                        "name": r.get("name", "") or "", "narration": r.get("narration", "") or "",
                        "amount": 0.0, "txn_type": label,
                        "selected": "yes" if sr in self.linked_txn_srs else "no",
                    }
                groups[sr]["amount"] += float(r.get("debit", 0) or 0)
            for g in groups.values():
                g["amount_fmt"] = fmt_inr(g["amount"])
            all_txns.extend(groups.values())
        self.linkable_txns = all_txns

    def toggle_linked_txn(self, sr: str):
        if sr in self.linked_txn_srs:
            self.linked_txn_srs = [s for s in self.linked_txn_srs if s != sr]
        else:
            self.linked_txn_srs = self.linked_txn_srs + [sr]
        # Update selected flag in linkable_txns
        self.linkable_txns = [
            {**t, "selected": "yes" if t["sr_number"] in self.linked_txn_srs else "no"}
            for t in self.linkable_txns
        ]

    def set_linked_type_filter(self, v: str):
        self.linked_type_filter = v

    def set_linked_search(self, v: str):
        self.linked_search = v

    # ── Computed vars ──
    @rx.var
    def gl_name_list(self) -> list[str]:
        return [g["name"] for g in self.gl_accounts]

    @rx.var
    def ap_ar_name_list(self) -> list[str]:
        return [g["name"] for g in self.gl_accounts if g.get("gl_subtype_1") in ("Debtor", "Creditor")]

    @rx.var
    def entity_name_list(self) -> list[str]:
        return [e["name"] for e in self.entities]

    @rx.var
    def cc_name_list(self) -> list[str]:
        return [c["name"] for c in self.cost_centers]

    @rx.var
    def total_debit(self) -> float:
        total = 0.0
        for l in self.lines:
            try: total += float(l["debit"]) if l["debit"] else 0
            except (ValueError, TypeError): pass
        return total

    @rx.var
    def total_credit(self) -> float:
        total = 0.0
        for l in self.lines:
            try: total += float(l["credit"]) if l["credit"] else 0
            except (ValueError, TypeError): pass
        return total

    @rx.var
    def total_debit_fmt(self) -> str: return fmt_inr(self.total_debit)
    @rx.var
    def total_credit_fmt(self) -> str: return fmt_inr(self.total_credit)

    @rx.var
    def is_balanced(self) -> bool:
        return abs(self.total_debit - self.total_credit) < 0.01 and self.total_debit > 0

    @rx.var
    def balance_diff(self) -> str:
        diff = self.total_debit - self.total_credit
        return "Balanced" if abs(diff) < 0.01 else f"Difference: \u20b9 {fmt_inr(abs(diff))}"

    @rx.var
    def amount_words(self) -> str: return num_to_words(self.total_debit)

    @rx.var
    def cc_total_pct(self) -> float:
        total = 0.0
        for a in self.cc_allocs:
            try: total += float(a["pct"]) if a["pct"] else 0
            except (ValueError, TypeError): pass
        return total

    @rx.var
    def cc_is_valid(self) -> bool:
        if not self.cc_allocs: return False
        return abs(self.cc_total_pct - 100) < 0.01 and all(a["name"] and a["pct"] for a in self.cc_allocs)

    @rx.var
    def cc_summary(self) -> str:
        return f"{len(self.cc_allocs)} center(s) \u00b7 100%" if self.cc_is_valid else "Set allocation..."

    @rx.var
    def can_save(self) -> bool:
        return bool(self.je_date and self.entity_name and self.period and self.is_balanced and self.cc_is_valid)

    @rx.var
    def line_count(self) -> int: return len(self.lines)

    @rx.var
    def linked_count(self) -> int: return len(self.linked_txn_srs)

    @rx.var
    def linked_summary(self) -> str:
        n = len(self.linked_txn_srs)
        return f"{n} linked" if n > 0 else "Link transactions..."

    @rx.var
    def has_linked(self) -> bool: return len(self.linked_txn_srs) > 0

    @rx.var
    def filtered_linkable_txns(self) -> list[dict]:
        data = self.linkable_txns
        if self.linked_type_filter:
            data = [t for t in data if t["txn_type"] == self.linked_type_filter]
        if self.linked_search:
            s = self.linked_search.lower()
            data = [t for t in data if s in t["sr_number"].lower() or s in t["name"].lower() or s in t["narration"].lower()]
        return data

    @rx.var
    def linkable_type_labels(self) -> list[str]:
        return list(JE_LINKABLE)

    # ── Save ──
    def _generate_sr_number(self, client, entity_id: int) -> str:
        from datetime import datetime as dt
        try:
            parts = self.je_date.split("/")
            month = parts[1]; year = parts[2]
        except (IndexError, ValueError):
            now = dt.now(); month = f"{now.month:02d}"; year = str(now.year)
        eid = f"{entity_id:02d}"
        prefix = f"JE-{eid}-{year}{month}"
        res = client.table("transactions_data").select("sr_number").like("sr_number", f"{prefix}%").order("sr_number", desc=True).limit(1).execute()
        seq = int(res.data[0]["sr_number"][-3:]) + 1 if res.data else 1
        return f"{prefix}{seq:03d}"

    def save_je(self, as_draft: bool = False):
        if self.is_saving:
            return
        self.is_saving = True
        self.save_message = ""
        client = get_client()
        if not client:
            self.save_message = "Error: No database connection"
            self.is_saving = False
            return

        entity_id = None
        for e in self.entities:
            if e["name"] == self.entity_name:
                entity_id = e["id"]
                break
        if not entity_id:
            self.save_message = "Error: Please select an entity"
            self.is_saving = False
            return

        sr_number = self._generate_sr_number(client, entity_id)

        try:
            parts = self.je_date.split("/")
            db_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
        except (IndexError, ValueError):
            self.save_message = "Error: Invalid date format (use DD/MM/YYYY)"
            self.is_saving = False
            return

        cc_json = None
        cc_flat = {}
        if self.cc_is_valid:
            cc_json = []
            for i, a in enumerate(self.cc_allocs):
                cc_id = None
                for c in self.cost_centers:
                    if c["name"] == a["name"]:
                        cc_id = c["id"]
                        break
                cc_json.append({"id": cc_id, "name": a["name"], "pct": float(a["pct"])})
                if cc_id and i < 23:
                    cc_flat[f"cs_{i+1}_pct"] = float(a["pct"])

        # Linked transactions
        linked_json = list(self.linked_txn_srs) if self.linked_txn_srs else None

        rows = []
        for l in self.lines:
            dr = float(l["debit"]) if l["debit"] else 0
            cr = float(l["credit"]) if l["credit"] else 0
            if dr == 0 and cr == 0:
                continue
            gl_id = None
            for g in self.gl_accounts:
                if g["name"] == l["gl_name"]:
                    gl_id = g["id"]
                    break
            if not gl_id:
                continue
            row = {
                "sr_number": sr_number,
                "transaction_type": "Journal Entry",
                "date": db_date,
                "entity_id": entity_id,
                "period": self.period,
                "narration": self.narration or None,
                "document_number": self.document_number or None,
                "document_link": self.document_link or None,
                "is_draft": as_draft,
                "gl_id": gl_id,
                "name": l["name"] or None,
                "debit": dr,
                "credit": cr,
                "cost_center_allocation": cc_json,
                "linked_transaction_number": linked_json,
                **cc_flat,
            }
            rows.append(row)

        if not rows:
            self.save_message = "Error: No valid line items"
            self.is_saving = False
            return

        try:
            client.table("transactions_data").insert(rows).execute()
            # Bidirectional linking: add this JE's sr_number to each linked transaction
            if self.linked_txn_srs:
                for linked_sr in self.linked_txn_srs:
                    res = client.table("transactions_data").select("id, linked_transaction_number").eq("sr_number", linked_sr).limit(1).execute()
                    if not res.data:
                        continue
                    existing = res.data[0].get("linked_transaction_number") or []
                    if isinstance(existing, str):
                        try: existing = json.loads(existing)
                        except: existing = []
                    updated = list(set(existing + [sr_number]))
                    client.table("transactions_data").update({"linked_transaction_number": updated}).eq("sr_number", linked_sr).execute()
            self.is_saving = False
            return rx.redirect(f"/je/list?saved={sr_number}")
        except Exception as e:
            self.save_message = f"Error: {str(e)[:100]}"
            self.is_saving = False

    def save_final(self):
        return self.save_je(as_draft=False)

    def save_draft(self):
        return self.save_je(as_draft=True)


# ── Render helpers ──

def _line_row(item: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#9CA3AF", font_family="'JetBrains Mono', monospace"), text_align="center", width="40px"),
        rx.table.cell(rx.select(JEAddState.gl_name_list, value=item["gl_name"], placeholder="Select GL...", on_change=lambda val: JEAddState.update_line_gl(item["id"], val), size="2", width="100%"), min_width="200px"),
        rx.table.cell(rx.select(JEAddState.ap_ar_name_list, value=item["name"], placeholder="Select name...", on_change=lambda val: JEAddState.update_line_name(item["id"], val), size="2", width="100%"), min_width="160px"),
        rx.table.cell(rx.input(value=item["debit"], placeholder="0.00", on_change=lambda val: JEAddState.update_line_debit(item["id"], val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="130px"),
        rx.table.cell(rx.input(value=item["credit"], placeholder="0.00", on_change=lambda val: JEAddState.update_line_credit(item["id"], val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), min_width="130px"),
        rx.table.cell(rx.cond(JEAddState.line_count > 1, rx.icon_button(rx.icon("x", size=14), on_click=JEAddState.remove_line(item["id"]), variant="ghost", color_scheme="red", size="1"), rx.fragment()), text_align="center", width="40px"),
    )


def _cc_row(alloc: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.select(JEAddState.cc_name_list, value=alloc["name"], placeholder="Select...", on_change=lambda val: JEAddState.update_cc_name(index, val), size="2", width="100%")),
        rx.table.cell(rx.input(value=alloc["pct"], placeholder="0", on_change=lambda val: JEAddState.update_cc_pct(index, val), type="number", size="2", style={"text_align": "right", "font_family": "'JetBrains Mono', monospace"}), width="100px"),
        rx.table.cell(rx.icon_button(rx.icon("x", size=14), on_click=JEAddState.remove_cc_row(index), variant="ghost", color_scheme="red", size="1"), width="40px", text_align="center"),
    )


def _linked_txn_row(t: dict) -> rx.Component:
    is_sel = t["selected"] == "yes"
    return rx.table.row(
        rx.table.cell(
            rx.hstack(
                rx.cond(is_sel, rx.icon("square-check", size=14, color="#4F6EF7"), rx.icon("square", size=14, color="#D1D5DB")),
                spacing="0",
            ),
            width="30px", text_align="center",
        ),
        rx.table.cell(rx.text(t["sr_number"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="500")),
        rx.table.cell(rx.badge(t["txn_type"], color_scheme="blue", size="1", variant="soft")),
        rx.table.cell(rx.text(t["date"], font_size="11px")),
        rx.table.cell(rx.text("\u20b9 ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600"), text_align="right"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#6B7280", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap")),
        on_click=JEAddState.toggle_linked_txn(t["sr_number"]),
        cursor="pointer",
        bg=rx.cond(is_sel, "#EEF1FE", "white"),
        _hover={"bg": rx.cond(is_sel, "#EEF1FE", "#F7F8FA")},
    )


def _linked_type_pill(label: str) -> rx.Component:
    is_active = JEAddState.linked_type_filter == label
    return rx.button(
        label, on_click=JEAddState.set_linked_type_filter(label),
        size="1", variant=rx.cond(is_active, "solid", "outline"),
        color_scheme=rx.cond(is_active, "blue", "gray"),
    )


def je_add_page() -> rx.Component:
    return layout(rx.box(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.box(rx.text("JE", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4F6EF7, #6E56CF)", display="flex", align_items="center", justify_content="center"),
                rx.box(rx.heading("New Journal Entry", size="4"), rx.text("transaction_type: Journal Entry", font_size="11px", color="#9CA3AF")),
                spacing="3",
            ),
            rx.cond(JEAddState.save_message != "", rx.badge(JEAddState.save_message, color_scheme=rx.cond(JEAddState.save_message.contains("Error"), "red", "green"), size="2"), rx.fragment()),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100",
        ),

        rx.box(
            # ── Header section ──
            rx.box(
                rx.text("JOURNAL ENTRY HEADER", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em", margin_bottom="16px"),
                rx.hstack(
                    rx.box(rx.text("Date", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEAddState.je_date, on_change=JEAddState.set_je_date, placeholder="DD/MM/YYYY", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.hstack(rx.text("Entity", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.select(JEAddState.entity_name_list, value=JEAddState.entity_name, placeholder="Select entity...", on_change=JEAddState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.hstack(rx.text("Period", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.select(JEAddState.periods, value=JEAddState.period, placeholder="Select period...", on_change=JEAddState.set_period, size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(rx.text("Narration", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEAddState.narration, on_change=JEAddState.set_narration, placeholder="Purpose of entry...", size="2", margin_top="4px"), flex="1.5"),
                    spacing="4", width="100%",
                ),
                rx.hstack(
                    rx.box(rx.text("Document Number", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEAddState.document_number, on_change=JEAddState.set_document_number, placeholder="e.g. DOC-001", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.text("Document Link", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.input(value=JEAddState.document_link, on_change=JEAddState.set_document_link, placeholder="URL or reference...", size="2", margin_top="4px"), flex="1"),
                    rx.box(rx.hstack(rx.text("Cost Center", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"), rx.text(" *", color="#E5484D", font_weight="700"), spacing="0"), rx.button(JEAddState.cc_summary, on_click=JEAddState.open_cc_modal, variant=rx.cond(JEAddState.cc_is_valid, "solid", "outline"), color_scheme=rx.cond(JEAddState.cc_is_valid, "green", "gray"), size="2", margin_top="4px", width="100%"), flex="1"),
                    rx.box(
                        rx.text("Linked Transaction", font_size="11px", font_weight="600", color="#6B7280", text_transform="uppercase"),
                        rx.button(
                            JEAddState.linked_summary,
                            on_click=JEAddState.open_linked_modal,
                            variant=rx.cond(JEAddState.has_linked, "solid", "outline"),
                            color_scheme=rx.cond(JEAddState.has_linked, "blue", "gray"),
                            size="2", margin_top="4px", width="100%",
                        ),
                        flex="1",
                    ),
                    spacing="4", width="100%", margin_top="12px",
                ),
                bg="white", border_radius="10px", border="1px solid #E2E5EB",
                padding="20px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px",
            ),

            # ── Line items ──
            rx.box(
                rx.hstack(rx.text("LINE ITEMS", font_size="11px", font_weight="700", color="#6B7280", letter_spacing="0.08em"), rx.button("+ Add Line", on_click=JEAddState.add_line, variant="ghost", color_scheme="blue", size="1"), justify="between", padding="14px 24px", border_bottom="1px solid #E2E5EB"),
                rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("#", width="40px", text_align="center"), rx.table.column_header_cell("GL Account *", min_width="200px"), rx.table.column_header_cell("Name", min_width="160px"), rx.table.column_header_cell("Debit (\u20b9)", min_width="130px", text_align="right"), rx.table.column_header_cell("Credit (\u20b9)", min_width="130px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(JEAddState.lines, lambda item, idx: _line_row(item, idx))), width="100%"), overflow_x="auto", overflow_y="auto", max_height="50vh", padding="0 24px 16px"),
                rx.hstack(rx.text("Total:", font_weight="700", font_size="13px"), rx.spacer(), rx.box(rx.text("Debit: \u20b9 ", JEAddState.total_debit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"), text_align="right", min_width="160px"), rx.box(rx.text("Credit: \u20b9 ", JEAddState.total_credit_fmt, font_weight="700", font_size="13px", font_family="'JetBrains Mono', monospace"), text_align="right", min_width="160px"), rx.box(width="40px"), padding="12px 24px", border_top="2px solid #E2E5EB", bg="#F7F8FA"),
                rx.hstack(rx.cond(JEAddState.is_balanced, rx.badge(rx.icon("check", size=12), " Balanced", color_scheme="green", size="2"), rx.badge(JEAddState.balance_diff, color_scheme="red", size="2")), rx.spacer(), rx.text(JEAddState.amount_words, font_size="12px", color="#6B7280", font_style="italic"), padding="8px 24px", border_top="1px solid #E2E5EB"),
                bg="white", border_radius="10px", border="1px solid #E2E5EB", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="20px", overflow="hidden",
            ),

            # ── Action buttons ──
            rx.hstack(rx.spacer(), rx.button("Save as Draft", on_click=JEAddState.save_draft, variant="outline", size="2", disabled=rx.cond(JEAddState.can_save, False, True)), rx.button("Save", on_click=JEAddState.save_final, size="2", color_scheme="blue", disabled=rx.cond(JEAddState.can_save, False, True)), spacing="3"),
            max_width="1200px", margin="0 auto", padding="24px 28px 60px",
        ),

        # ── Cost Center Modal ──
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Cost Center Allocation"),
                rx.alert_dialog.description(rx.box(
                    rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("Cost Center"), rx.table.column_header_cell("%", width="100px", text_align="right"), rx.table.column_header_cell("", width="40px"))), rx.table.body(rx.foreach(JEAddState.cc_allocs, lambda alloc, idx: _cc_row(alloc, idx))), width="100%"),
                    rx.hstack(rx.button("+ Add Row", on_click=JEAddState.add_cc_row, variant="ghost", size="1", color_scheme="blue"), rx.spacer(), rx.text("Total: ", JEAddState.cc_total_pct, "%", font_weight="700", font_size="13px", color=rx.cond(JEAddState.cc_is_valid, "#30A46C", "#E5484D"), font_family="'JetBrains Mono', monospace"), margin_top="12px"),
                )),
                rx.hstack(rx.button("Cancel", on_click=JEAddState.close_cc_modal, variant="outline", size="2"), rx.button("Save", on_click=JEAddState.close_cc_modal, size="2", color_scheme="green", disabled=rx.cond(JEAddState.cc_is_valid, False, True)), spacing="3", justify="end", margin_top="16px"),
                on_escape_key_down=JEAddState.close_cc_modal,
            ),
            open=JEAddState.show_cc_modal,
            on_open_change=lambda v: JEAddState.close_cc_modal(),
        ),

        # ── Linked Transaction Modal ──
        rx.alert_dialog.root(
            rx.alert_dialog.content(
                rx.alert_dialog.title("Linked Transactions"),
                rx.alert_dialog.description(rx.box(
                    # Type filter pills
                    rx.hstack(
                        rx.button("All", on_click=JEAddState.set_linked_type_filter(""), size="1", variant=rx.cond(JEAddState.linked_type_filter == "", "solid", "outline"), color_scheme=rx.cond(JEAddState.linked_type_filter == "", "blue", "gray")),
                        rx.foreach(JEAddState.linkable_type_labels, lambda label: _linked_type_pill(label)),
                        spacing="2", flex_wrap="wrap", margin_bottom="8px",
                    ),
                    # Search
                    rx.input(value=JEAddState.linked_search, on_change=JEAddState.set_linked_search, placeholder="Search sr no, name, narration...", size="2", margin_bottom="8px", width="100%"),
                    # Selected count
                    rx.text(JEAddState.linked_count, " transaction(s) selected", font_size="11px", color="#9CA3AF", margin_bottom="4px"),
                    # Transaction table
                    rx.box(
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("", width="30px"),
                                rx.table.column_header_cell("Sr No."),
                                rx.table.column_header_cell("Type"),
                                rx.table.column_header_cell("Date"),
                                rx.table.column_header_cell("Amount", text_align="right"),
                                rx.table.column_header_cell("Name"),
                            )),
                            rx.table.body(rx.foreach(JEAddState.filtered_linkable_txns, _linked_txn_row)),
                            width="100%",
                        ),
                        max_height="300px", overflow_y="auto",
                        border="1px solid #E5E7EB", border_radius="6px",
                    ),
                )),
                rx.hstack(
                    rx.button("Done", on_click=JEAddState.close_linked_modal, color_scheme="blue", size="2"),
                    spacing="3", justify="end", margin_top="16px",
                ),
                on_escape_key_down=JEAddState.close_linked_modal,
                max_width="700px",
            ),
            open=JEAddState.show_linked_modal,
            on_open_change=lambda v: JEAddState.close_linked_modal(),
        ),

        min_height="100vh", bg="#F7F8FA", on_mount=JEAddState.load_data,
    ))
