"""Transaction Mapping — link/unlink transactions across types, bidirectional."""
import json
import reflex as rx
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr

TYPE_MAP = {
    "Bill": "Expense Bill",
    "Invoice": "Invoice",
    "JE": "Journal Entry",
    "ICJE": "Inter-Company JE",
    "Bank Payment": "Bank Payment",
    "Bank Receipt": "Bank Receipt",
}
TYPE_LABELS = list(TYPE_MAP.keys())

LINKABLE_MAP = {
    "Bill": ["Bank Payment", "JE", "ICJE"],
    "Invoice": ["Bank Receipt", "JE", "ICJE"],
    "JE": ["Invoice", "Bill", "JE", "ICJE", "Bank Payment", "Bank Receipt"],
    "ICJE": ["Invoice", "Bill", "JE", "ICJE", "Bank Payment", "Bank Receipt"],
    "Bank Payment": ["Bill", "JE", "ICJE"],
    "Bank Receipt": ["Invoice", "JE", "ICJE"],
}


class MappingState(rx.State):
    entities: list[dict] = []
    entity_name: str = ""
    left_type: str = ""
    right_type_filter: str = ""

    left_txns: list[dict] = []
    right_txns: list[dict] = []
    left_sel: list[str] = []
    right_sel: list[str] = []

    message: str = ""

    def load_data(self):
        client = get_client()
        if not client: return
        self.entities = (client.table("entity").select("id, name").order("name").execute()).data or []

    @rx.var
    def entity_name_list(self) -> list[str]: return [e["name"] for e in self.entities]

    def set_entity_name(self, v: str):
        self.entity_name = v
        self.left_type = ""
        self.left_txns = []; self.right_txns = []
        self.left_sel = []; self.right_sel = []
        self.message = ""

    def set_left_type(self, v: str):
        self.left_type = v
        self.left_sel = []; self.right_sel = []
        self.right_type_filter = ""
        self.message = ""
        if v and self.entity_name:
            self._load_panels()

    def set_right_type_filter(self, v: str):
        self.right_type_filter = v

    def _fmt_date(self, raw) -> str:
        if not raw: return ""
        s = str(raw)
        if "-" in s and len(s) >= 10:
            p = s[:10].split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
        return s

    def _load_txns(self, db_type: str, entity_id: int, type_label: str = "") -> list[dict]:
        client = get_client()
        if not client: return []
        res = client.table("transactions_data").select(
            "sr_number, date, name, narration, debit, credit, linked_transaction_number"
        ).eq("transaction_type", db_type).eq("entity_id", entity_id).order("sr_number", desc=True).execute()
        groups: dict = {}
        for r in (res.data or []):
            sr = r["sr_number"]
            if sr not in groups:
                linked = r.get("linked_transaction_number") or []
                if isinstance(linked, str):
                    try: linked = json.loads(linked)
                    except: linked = []
                groups[sr] = {
                    "sr_number": sr, "date": self._fmt_date(r.get("date")),
                    "name": r.get("name", "") or "", "narration": r.get("narration", "") or "",
                    "amount": 0.0, "linked_json": json.dumps(linked),
                    "linked_count": str(len(linked)),
                    "has_links": "yes" if linked else "no",
                    "txn_type": type_label,
                }
            groups[sr]["amount"] += float(r.get("debit", 0) or 0) - float(r.get("credit", 0) or 0)
        for g in groups.values():
            g["amount_fmt"] = fmt_inr(abs(g["amount"]))
            g["is_positive"] = "yes" if g["amount"] >= 0 else "no"
            g["amount_str"] = str(round(g["amount"], 2))
        return list(groups.values())

    def _load_panels(self):
        if not self.entity_name or not self.left_type: return
        entity_id = next((e["id"] for e in self.entities if e["name"] == self.entity_name), None)
        if not entity_id: return
        db_type = TYPE_MAP.get(self.left_type, "")
        self.left_txns = self._load_txns(db_type, entity_id, self.left_type)
        right_labels = LINKABLE_MAP.get(self.left_type, [])
        all_right = []
        for rl in right_labels:
            db_rt = TYPE_MAP.get(rl, "")
            txns = self._load_txns(db_rt, entity_id, rl)
            all_right.extend(txns)
        self.right_txns = all_right

    def toggle_left(self, sr: str):
        if sr in self.left_sel:
            self.left_sel = [s for s in self.left_sel if s != sr]
        else:
            self.left_sel = self.left_sel + [sr]

    def toggle_right(self, sr: str):
        if sr in self.right_sel:
            self.right_sel = [s for s in self.right_sel if s != sr]
        else:
            self.right_sel = self.right_sel + [sr]

    @rx.var
    def right_labels(self) -> list[str]: return LINKABLE_MAP.get(self.left_type, [])
    @rx.var
    def filtered_right_txns(self) -> list[dict]:
        if not self.right_type_filter: return self.right_txns
        return [t for t in self.right_txns if t.get("txn_type") == self.right_type_filter]
    @rx.var
    def left_count(self) -> int: return len(self.left_txns)
    @rx.var
    def right_count(self) -> int: return len(self.filtered_right_txns)
    @rx.var
    def left_linked_count(self) -> int: return len([t for t in self.left_txns if t["has_links"] == "yes"])
    @rx.var
    def left_unlinked_count(self) -> int: return len([t for t in self.left_txns if t["has_links"] == "no"])
    @rx.var
    def left_sel_count(self) -> int: return len(self.left_sel)
    @rx.var
    def right_sel_count(self) -> int: return len(self.right_sel)
    @rx.var
    def left_sel_amt(self) -> float:
        return sum(float(t["amount_str"]) for t in self.left_txns if t["sr_number"] in self.left_sel)
    @rx.var
    def right_sel_amt(self) -> float:
        return sum(float(t["amount_str"]) for t in self.right_txns if t["sr_number"] in self.right_sel)
    @rx.var
    def left_sel_amt_fmt(self) -> str: return fmt_inr(self.left_sel_amt)
    @rx.var
    def right_sel_amt_fmt(self) -> str: return fmt_inr(self.right_sel_amt)
    @rx.var
    def total_sel_amt(self) -> float: return self.left_sel_amt + self.right_sel_amt
    @rx.var
    def total_sel_amt_fmt(self) -> str: return fmt_inr(self.total_sel_amt)
    @rx.var
    def can_link(self) -> bool: return len(self.left_sel) > 0 and len(self.right_sel) > 0
    @rx.var
    def has_selection(self) -> bool: return len(self.left_sel) > 0 or len(self.right_sel) > 0
    @rx.var
    def has_panels(self) -> bool: return bool(self.entity_name and self.left_type)

    def handle_link(self):
        if not self.left_sel or not self.right_sel: return
        client = get_client()
        if not client: return
        l_srs = list(self.left_sel); r_srs = list(self.right_sel)
        for sr in l_srs:
            res = client.table("transactions_data").select("id, linked_transaction_number").eq("sr_number", sr).limit(1).execute()
            if not res.data: continue
            existing = res.data[0].get("linked_transaction_number") or []
            if isinstance(existing, str):
                try: existing = json.loads(existing)
                except: existing = []
            updated = list(set(existing + r_srs))
            client.table("transactions_data").update({"linked_transaction_number": updated}).eq("sr_number", sr).execute()
        for sr in r_srs:
            res = client.table("transactions_data").select("id, linked_transaction_number").eq("sr_number", sr).limit(1).execute()
            if not res.data: continue
            existing = res.data[0].get("linked_transaction_number") or []
            if isinstance(existing, str):
                try: existing = json.loads(existing)
                except: existing = []
            updated = list(set(existing + l_srs))
            client.table("transactions_data").update({"linked_transaction_number": updated}).eq("sr_number", sr).execute()
        self.message = f"Linked {len(l_srs)} left x {len(r_srs)} right"
        self.left_sel = []; self.right_sel = []
        self._load_panels()

    def clear_selection(self):
        self.left_sel = []; self.right_sel = []


# ── Render ──

def _left_row(t: dict, index: int) -> rx.Component:
    is_sel = MappingState.left_sel.contains(t["sr_number"])
    has_links = t["has_links"] == "yes"
    is_pos = t["is_positive"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=is_sel, on_change=lambda v: MappingState.toggle_left(t["sr_number"])), width="30px", text_align="center"),
        rx.table.cell(rx.text(t["date"], font_size="11px"), min_width="70px"),
        rx.table.cell(rx.vstack(rx.hstack(rx.text(t["sr_number"], font_size="10px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.cond(has_links, rx.badge("Linked", color_scheme="yellow", size="1", variant="soft"), rx.fragment()), spacing="2"), rx.cond(has_links, rx.text(t["linked_count"], " linked", font_size="9px", color="#92400E"), rx.fragment()), spacing="1"), min_width="130px"),
        rx.table.cell(rx.text("₹ ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color=rx.cond(is_pos, "#30A46C", "#E5484D")), text_align="right", min_width="90px"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#6B7280", max_width="100px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="100px"),
        rx.table.cell(rx.text(t["narration"], font_size="11px", color="#6B7280", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="120px"),
        bg=rx.cond(is_sel, "#EEF1FE", "white"), _hover={"bg": rx.cond(is_sel, "#EEF1FE", "#F7F8FA")},
    )

def _right_row(t: dict, index: int) -> rx.Component:
    is_sel = MappingState.right_sel.contains(t["sr_number"])
    has_links = t["has_links"] == "yes"
    is_pos = t["is_positive"] == "yes"
    return rx.table.row(
        rx.table.cell(rx.checkbox(checked=is_sel, on_change=lambda v: MappingState.toggle_right(t["sr_number"])), width="30px", text_align="center"),
        rx.table.cell(rx.text(t["date"], font_size="11px"), min_width="70px"),
        rx.table.cell(rx.vstack(rx.hstack(rx.text(t["sr_number"], font_size="10px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.badge(t["txn_type"], color_scheme="green", size="1", variant="soft"), rx.cond(has_links, rx.badge("Linked", color_scheme="yellow", size="1", variant="soft"), rx.fragment()), spacing="2"), spacing="1"), min_width="140px"),
        rx.table.cell(rx.text("₹ ", t["amount_fmt"], font_size="11px", font_family="'JetBrains Mono', monospace", font_weight="600", color=rx.cond(is_pos, "#30A46C", "#E5484D")), text_align="right", min_width="90px"),
        rx.table.cell(rx.text(t["name"], font_size="11px", color="#6B7280", max_width="100px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="100px"),
        rx.table.cell(rx.text(t["narration"], font_size="11px", color="#6B7280", max_width="120px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), min_width="120px"),
        bg=rx.cond(is_sel, "#E9F9EF", "white"), _hover={"bg": rx.cond(is_sel, "#E9F9EF", "#F7F8FA")},
    )

def _type_pill(label: str) -> rx.Component:
    is_active = MappingState.right_type_filter == label
    return rx.button(label, on_click=MappingState.set_right_type_filter(label), size="1", variant=rx.cond(is_active, "solid", "outline"), color_scheme=rx.cond(is_active, "blue", "gray"))


def mapping_page() -> rx.Component:
    return layout(rx.box(
        rx.hstack(rx.hstack(rx.box(rx.text("TM", font_weight="700", font_size="11px", color="white"), width="38px", height="34px", border_radius="8px", bg="linear-gradient(135deg, #4F6EF7, #30A46C)", display="flex", align_items="center", justify_content="center"), rx.box(rx.heading("Transaction Mapping", size="4"), rx.text("Link related transactions", font_size="11px", color="#9CA3AF")), spacing="3"), rx.cond(MappingState.message != "", rx.badge(MappingState.message, color_scheme="green", size="2"), rx.fragment()), justify="between", padding="12px 32px", bg="white", border_bottom="1px solid #E2E5EB", position="sticky", top="0", z_index="100"),
        rx.box(
            # Header controls
            rx.box(rx.hstack(rx.box(rx.text("Entity *", font_size="11px", font_weight="600", color="#6B7280"), rx.select(MappingState.entity_name_list, value=MappingState.entity_name, placeholder="Select entity...", on_change=MappingState.set_entity_name, size="2", margin_top="4px", width="100%"), flex="1"), rx.box(rx.text("Left Side Type *", font_size="11px", font_weight="600", color="#6B7280"), rx.select(TYPE_LABELS, value=MappingState.left_type, placeholder="Select type...", on_change=MappingState.set_left_type, size="2", margin_top="4px", width="100%"), flex="1"), rx.cond(MappingState.has_panels, rx.box(rx.text("Right side linkable:", font_size="11px", color="#6B7280"), rx.text(MappingState.right_labels.join(", "), font_size="12px", font_weight="600", color="#30A46C", margin_top="4px"), flex="2"), rx.box(flex="2")), spacing="4", width="100%"), bg="white", border_radius="10px", border="1px solid #E2E5EB", padding="16px 24px", box_shadow="0 1px 2px rgba(0,0,0,0.05)", margin_bottom="16px"),
            # Empty state
            rx.cond(MappingState.has_panels, rx.fragment(), rx.box(rx.text("Select Entity & Transaction Type", font_size="16px", font_weight="600", margin_bottom="6px"), rx.text("Choose an entity, then a transaction type for the left panel.", font_size="13px", color="#9CA3AF"), text_align="center", padding="60px 40px", bg="white", border_radius="10px", border="1px solid #E2E5EB")),
            # Action bar + panels
            rx.cond(MappingState.has_panels, rx.vstack(
                rx.cond(MappingState.has_selection, rx.hstack(rx.text("Left: ₹ ", MappingState.left_sel_amt_fmt, font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600"), rx.text("+", font_size="12px", color="#9CA3AF"), rx.text("Right: ₹ ", MappingState.right_sel_amt_fmt, font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600"), rx.text("=", font_size="12px", color="#9CA3AF"), rx.text("₹ ", MappingState.total_sel_amt_fmt, font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="700"), rx.spacer(), rx.button("Clear", on_click=MappingState.clear_selection, variant="outline", size="2"), rx.button("Link Selected", on_click=MappingState.handle_link, color_scheme="green", size="2", disabled=rx.cond(MappingState.can_link, False, True)), spacing="3", padding="10px 16px", bg="#F0F2F6", border_radius="8px", border="1px solid #E2E5EB", margin_bottom="12px"), rx.fragment()),
                rx.hstack(
                    # LEFT
                    rx.box(rx.hstack(rx.text(MappingState.left_type, font_size="13px", font_weight="700", color="#4F6EF7"), rx.spacer(), rx.text(MappingState.left_count, " total", font_size="10px", color="#6B7280"), rx.badge(MappingState.left_linked_count, " linked", color_scheme="yellow", size="1"), rx.badge(MappingState.left_unlinked_count, " unlinked", color_scheme="gray", size="1"), spacing="2", padding="10px 14px", border_bottom="2px solid #4F6EF7"), rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("", width="30px"), rx.table.column_header_cell("Date", min_width="70px"), rx.table.column_header_cell("Txn No.", min_width="130px"), rx.table.column_header_cell("Amount", min_width="90px", text_align="right"), rx.table.column_header_cell("Name", min_width="100px"), rx.table.column_header_cell("Narration", min_width="120px"))), rx.table.body(rx.foreach(MappingState.left_txns, lambda t, idx: _left_row(t, idx))), width="100%"), overflow_x="auto", max_height="60vh", overflow_y="auto"), bg="white", border_radius="10px", border="1px solid #D4DAFA", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow="hidden", flex="1"),
                    # CENTER
                    rx.box(rx.box(width="2px", flex="1", bg="#E2E5EB", border_radius="2px"), rx.box(rx.text("🔗", font_size="14px"), width="32px", height="32px", border_radius="50%", bg=rx.cond(MappingState.can_link, "#30A46C", "#F0F2F6"), display="flex", align_items="center", justify_content="center"), rx.box(width="2px", flex="1", bg="#E2E5EB", border_radius="2px"), display="flex", flex_direction="column", align_items="center", justify_content="center", padding="0 6px", min_width="40px"),
                    # RIGHT
                    rx.box(rx.hstack(rx.text("Linkable", font_size="13px", font_weight="700", color="#30A46C"), rx.spacer(), rx.text(MappingState.right_count, " shown", font_size="10px", color="#6B7280"), spacing="2", padding="10px 14px", border_bottom="2px solid #30A46C"), rx.hstack(rx.button("All", on_click=MappingState.set_right_type_filter(""), size="1", variant=rx.cond(MappingState.right_type_filter == "", "solid", "outline"), color_scheme=rx.cond(MappingState.right_type_filter == "", "green", "gray")), rx.foreach(MappingState.right_labels, lambda label: _type_pill(label)), spacing="2", padding="8px 14px", flex_wrap="wrap"), rx.box(rx.table.root(rx.table.header(rx.table.row(rx.table.column_header_cell("", width="30px"), rx.table.column_header_cell("Date", min_width="70px"), rx.table.column_header_cell("Txn No.", min_width="140px"), rx.table.column_header_cell("Amount", min_width="90px", text_align="right"), rx.table.column_header_cell("Name", min_width="100px"), rx.table.column_header_cell("Narration", min_width="120px"))), rx.table.body(rx.foreach(MappingState.filtered_right_txns, lambda t, idx: _right_row(t, idx))), width="100%"), overflow_x="auto", max_height="60vh", overflow_y="auto"), bg="white", border_radius="10px", border="1px solid #BBF7D0", box_shadow="0 1px 2px rgba(0,0,0,0.05)", overflow="hidden", flex="1"),
                    spacing="0", width="100%",
                ),
                spacing="0", width="100%",
            ), rx.fragment()),
            padding="24px 28px 60px",
        ),
        min_height="100vh", bg="#F7F8FA", on_mount=MappingState.load_data,
    ))
