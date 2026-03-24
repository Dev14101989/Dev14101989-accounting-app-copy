"""ICJE List page — view, filter, sort all Inter-Company Journal Entries."""
import json
import reflex as rx
from functools import cmp_to_key
from accounting_app.state.supabase_client import get_client
from accounting_app.components.sidebar import layout
from accounting_app.components.formatters import fmt_inr
from accounting_app.state.close_utils import get_all_close_settings, is_date_locked, is_period_locked


# ── Column definitions ──
COL_KEYS = [
    "sr_number", "document_number", "date", "period", "entity_name",
    "first_name", "amount", "narration", "is_draft", "is_void",
    "void_date", "document_link", "first_gl_name", "linked_count",
]
COL_LABELS = {
    "sr_number": "Sr No.", "document_number": "Doc No.", "date": "Date",
    "period": "Period", "entity_name": "Entity", "first_name": "Name",
    "amount": "Amount (₹)", "narration": "Narration", "is_draft": "Draft?",
    "is_void": "Void?", "void_date": "Void Date", "document_link": "Doc Link",
    "first_gl_name": "GLs", "linked_count": "Linked",
}


def _sort_value(j: dict, col: str):
    if col == "amount":
        return j.get("amount", 0.0)
    if col in ("date", "void_date"):
        d = j.get(col, "")
        if "/" in d and len(d) == 10:
            p = d.split("/")
            return f"{p[2]}{p[1]}{p[0]}"
        return d
    return str(j.get(col, "")).lower()


def _date_to_sortable(d: str) -> str:
    if "/" in d and len(d) == 10:
        p = d.split("/")
        return f"{p[2]}{p[1]}{p[0]}"
    return d


class ICJEListState(rx.State):
    je_list: list[dict] = []

    # Inline view
    view_lines: list[dict] = []
    viewing_sr: str = ""

    # Global search
    filter_search: str = ""

    # Per-column multi-select filters
    applied_filters: dict = {}

    # Range filters
    date_range_from: str = ""
    date_range_to: str = ""
    amount_range_min: str = ""
    amount_range_max: str = ""
    void_date_range_from: str = ""
    void_date_range_to: str = ""

    # Sort
    sort_keys: list[dict] = []

    # Filter modal state
    filter_modal_open: bool = False
    filter_modal_col: str = ""
    filter_modal_selected: list[str] = []
    filter_modal_search: str = ""
    filter_modal_range_from: str = ""
    filter_modal_range_to: str = ""

    # Toast
    toast_message: str = ""

    def load_data(self):
        client = get_client()
        if not client:
            return
        params = self.router.page.params
        saved = params.get("saved", "")
        if saved:
            self.toast_message = f"{saved} saved successfully"
        self._load_jes()

    def _load_jes(self):
        client = get_client()
        if not client:
            return
        res = client.table("transactions_data").select(
            "sr_number, date, entity_id, period, narration, document_number, document_link, is_draft, is_void, void_date, gl_id, name, debit, credit, linked_transaction_number, subsidiary_entity_id, entity:entity_id(name), gl:gl_id(name), subsidiary:subsidiary_entity_id(name)"
        ).eq("transaction_type", "Inter-Company JE").order("sr_number", desc=True).execute()
        rows = res.data or []
        close_settings = get_all_close_settings(client)

        groups: dict = {}
        for r in rows:
            sr = r["sr_number"]
            if sr not in groups:
                entity_name = ""
                if r.get("entity") and isinstance(r["entity"], dict):
                    entity_name = r["entity"].get("name", "")
                raw_date = str(r.get("date", ""))
                if "-" in raw_date and len(raw_date) == 10:
                    dp = raw_date.split("-")
                    display_date = f"{dp[2]}/{dp[1]}/{dp[0]}"
                else:
                    display_date = raw_date
                vd = r.get("void_date")
                void_date_str = ""
                if vd:
                    vd_s = str(vd)
                    if "-" in vd_s and len(vd_s) == 10:
                        vp = vd_s.split("-")
                        void_date_str = f"{vp[2]}/{vp[1]}/{vp[0]}"
                    else:
                        void_date_str = vd_s
                linked = r.get("linked_transaction_number") or []
                if isinstance(linked, str):
                    try: linked = json.loads(linked)
                    except: linked = []
                lc = len(linked) if linked else 0
                groups[sr] = {
                    "sr_number": sr,
                    "document_number": r.get("document_number", "") or "",
                    "date": display_date,
                    "period": r.get("period", ""),
                    "entity_id": r.get("entity_id"),
                    "entity_name": entity_name,
                    "narration": r.get("narration", "") or "",
                    "document_link": r.get("document_link", "") or "",
                    "is_draft": "Yes" if r.get("is_draft") else "No",
                    "is_void": "Yes" if r.get("is_void") else "No",
                    "void_date": void_date_str,
                    "amount": 0.0,
                    "first_name": "",
                    "names_collected": False,
                    "first_gl_name": "",
                    "all_gl_names": [],
                    "all_entities": [],
                    "linked_count": str(lc) if lc > 0 else "",
                    "has_links": "yes" if lc > 0 else "no",
                }
            groups[sr]["amount"] += float(r.get("debit", 0) or 0)
            line_name = r.get("name", "") or ""
            if line_name and not groups[sr]["names_collected"]:
                groups[sr]["first_name"] = line_name
                groups[sr]["names_collected"] = True
            gl_name = ""
            if r.get("gl") and isinstance(r["gl"], dict):
                gl_name = r["gl"].get("name", "")
            if gl_name:
                if not groups[sr]["first_gl_name"]:
                    groups[sr]["first_gl_name"] = gl_name
                if gl_name not in groups[sr]["all_gl_names"]:
                    groups[sr]["all_gl_names"].append(gl_name)
            # Collect subsidiary entity names for entity filter
            sub_name = ""
            if r.get("subsidiary") and isinstance(r["subsidiary"], dict):
                sub_name = r["subsidiary"].get("name", "")
            if sub_name and sub_name not in groups[sr]["all_entities"]:
                groups[sr]["all_entities"].append(sub_name)
            # Also include the main entity
            if groups[sr]["entity_name"] and groups[sr]["entity_name"] not in groups[sr]["all_entities"]:
                groups[sr]["all_entities"].append(groups[sr]["entity_name"])

        for g in groups.values():
            g["amount_fmt"] = fmt_inr(g["amount"])
            g["all_gl_names"] = ", ".join(g["all_gl_names"])
            g["all_entities"] = ", ".join(g["all_entities"])
            del g["names_collected"]
            eid = g.get("entity_id")
            cs = close_settings.get(eid, {}) if eid else {}
            dl = is_date_locked(g["date"], cs.get("closed_date", "")) if cs.get("closed_date") else False
            pl = is_period_locked(g["period"], cs.get("closed_period", "")) if cs.get("closed_period") else False
            g["is_locked"] = "yes" if (dl and pl) else "no"

        self.je_list = list(groups.values())

    # ── Filter modal ──
    def open_filter_modal(self, col: str):
        self.filter_modal_col = col
        self.filter_modal_selected = list(self.applied_filters.get(col, []))
        self.filter_modal_search = ""
        if col == "date":
            self.filter_modal_range_from = self.date_range_from
            self.filter_modal_range_to = self.date_range_to
        elif col == "amount":
            self.filter_modal_range_from = self.amount_range_min
            self.filter_modal_range_to = self.amount_range_max
        elif col == "void_date":
            self.filter_modal_range_from = self.void_date_range_from
            self.filter_modal_range_to = self.void_date_range_to
        else:
            self.filter_modal_range_from = ""
            self.filter_modal_range_to = ""
        self.filter_modal_open = True

    def close_filter_modal(self):
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def set_filter_modal_search(self, v: str):
        self.filter_modal_search = v

    def set_filter_modal_range_from(self, v: str):
        self.filter_modal_range_from = v

    def set_filter_modal_range_to(self, v: str):
        self.filter_modal_range_to = v

    def toggle_filter_item(self, val: str):
        if val in self.filter_modal_selected:
            self.filter_modal_selected = [v for v in self.filter_modal_selected if v != val]
        else:
            self.filter_modal_selected = self.filter_modal_selected + [val]

    def select_all_filter_items(self):
        items = self._get_modal_items()
        all_vals = [item["value"] for item in items]
        self.filter_modal_selected = all_vals

    def clear_all_filter_items(self):
        self.filter_modal_selected = []

    def apply_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        self.applied_filters = {
            **self.applied_filters,
            col: list(self.filter_modal_selected),
        }
        if col == "date":
            self.date_range_from = self.filter_modal_range_from
            self.date_range_to = self.filter_modal_range_to
        elif col == "amount":
            self.amount_range_min = self.filter_modal_range_from
            self.amount_range_max = self.filter_modal_range_to
        elif col == "void_date":
            self.void_date_range_from = self.filter_modal_range_from
            self.void_date_range_to = self.filter_modal_range_to
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def clear_column_filter(self):
        col = self.filter_modal_col
        if not col:
            return
        new_filters = {**self.applied_filters}
        new_filters.pop(col, None)
        self.applied_filters = new_filters
        if col == "date":
            self.date_range_from = ""
            self.date_range_to = ""
        elif col == "amount":
            self.amount_range_min = ""
            self.amount_range_max = ""
        elif col == "void_date":
            self.void_date_range_from = ""
            self.void_date_range_to = ""
        self.filter_modal_open = False
        self.filter_modal_col = ""

    def _get_modal_items(self) -> list[dict]:
        col = self.filter_modal_col
        if not col:
            return []
        if col == "amount":
            pairs = sorted(set((j.get("amount", 0), j.get("amount_fmt", "")) for j in self.je_list))
            vals = [fmt for _, fmt in pairs if fmt]
        elif col == "first_gl_name":
            all_gls = set()
            for j in self.je_list:
                for gl in j.get("all_gl_names", "").split(", "):
                    if gl:
                        all_gls.add(gl)
            vals = sorted(all_gls)
        elif col == "entity_name":
            # Show all entities including subsidiaries for ICJE
            all_ents = set()
            for j in self.je_list:
                for ent in j.get("all_entities", "").split(", "):
                    if ent:
                        all_ents.add(ent)
            vals = sorted(all_ents)
        else:
            vals = sorted(set(str(j.get(col, "")) for j in self.je_list if j.get(col, "") != ""))
        search = self.filter_modal_search.lower()
        if search:
            vals = [v for v in vals if search in v.lower()]
        return [{"value": v, "selected": "yes" if v in self.filter_modal_selected else "no"} for v in vals]

    @rx.var
    def filter_modal_items(self) -> list[dict]:
        return self._get_modal_items()

    @rx.var
    def filter_modal_title(self) -> str:
        return f"Filter: {COL_LABELS.get(self.filter_modal_col, self.filter_modal_col)}"

    @rx.var
    def show_range_inputs(self) -> bool:
        return self.filter_modal_col in ("date", "amount", "void_date")

    @rx.var
    def range_label_from(self) -> str:
        if self.filter_modal_col in ("date", "void_date"):
            return "From (DD/MM/YYYY)"
        return "Min"

    @rx.var
    def range_label_to(self) -> str:
        if self.filter_modal_col in ("date", "void_date"):
            return "To (DD/MM/YYYY)"
        return "Max"

    @rx.var
    def filter_modal_count(self) -> int:
        return len(self.filter_modal_selected)

    # ── Sort ──
    def toggle_sort(self, col: str):
        existing_idx = None
        for i, sk in enumerate(self.sort_keys):
            if sk["col"] == col:
                existing_idx = i
                break
        if existing_idx is not None:
            if self.sort_keys[existing_idx]["dir"] == "asc":
                self.sort_keys = [
                    {**sk, "dir": "desc"} if i == existing_idx else sk
                    for i, sk in enumerate(self.sort_keys)
                ]
            else:
                self.sort_keys = [sk for i, sk in enumerate(self.sort_keys) if i != existing_idx]
        else:
            self.sort_keys = self.sort_keys + [{"col": col, "dir": "asc"}]

    def clear_sort(self):
        self.sort_keys = []

    def clear_all_filters(self):
        self.applied_filters = {}
        self.date_range_from = ""
        self.date_range_to = ""
        self.amount_range_min = ""
        self.amount_range_max = ""
        self.void_date_range_from = ""
        self.void_date_range_to = ""
        self.filter_search = ""
        self.sort_keys = []

    @rx.var
    def sort_indicators(self) -> list[str]:
        result = []
        for col in COL_KEYS:
            indicator = ""
            for i, sk in enumerate(self.sort_keys):
                if sk["col"] == col:
                    arrow = "\u2191" if sk["dir"] == "asc" else "\u2193"
                    indicator = f"{arrow}{i+1}" if len(self.sort_keys) > 1 else arrow
                    break
            result.append(indicator)
        return result

    @rx.var
    def filter_active_flags(self) -> list[str]:
        result = []
        for col in COL_KEYS:
            has = bool(self.applied_filters.get(col))
            if col == "date":
                has = has or bool(self.date_range_from) or bool(self.date_range_to)
            elif col == "amount":
                has = has or bool(self.amount_range_min) or bool(self.amount_range_max)
            elif col == "void_date":
                has = has or bool(self.void_date_range_from) or bool(self.void_date_range_to)
            result.append("active" if has else "")
        return result

    @rx.var
    def has_active_filters(self) -> bool:
        if any(self.applied_filters.get(col) for col in self.applied_filters):
            return True
        return bool(
            self.date_range_from or self.date_range_to
            or self.amount_range_min or self.amount_range_max
            or self.void_date_range_from or self.void_date_range_to
            or self.filter_search or self.sort_keys
        )

    # ── Inline view ──
    def view_je(self, sr_number: str):
        if self.viewing_sr == sr_number:
            self.viewing_sr = ""
            self.view_lines = []
            return
        self.viewing_sr = sr_number
        client = get_client()
        if not client:
            return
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

    def view_je_page(self, sr_number: str):
        return rx.redirect(f"/icje/view?sr={sr_number}")

    def edit_je(self, sr_number: str):
        return rx.redirect(f"/icje/edit?sr={sr_number}")

    def copy_je(self, sr_number: str):
        return rx.redirect(f"/icje/add?copy={sr_number}")

    def set_filter_search(self, v: str):
        self.filter_search = v

    def dismiss_toast(self):
        self.toast_message = ""

    @rx.var
    def has_toast(self) -> bool:
        return self.toast_message != ""

    # ── Filtered & sorted list ──
    @rx.var
    def filtered_list(self) -> list[dict]:
        data = self.je_list

        if self.filter_search:
            s = self.filter_search.lower()
            data = [j for j in data if
                    s in j["sr_number"].lower() or
                    s in j["narration"].lower() or
                    s in j["document_number"].lower() or
                    s in j["first_name"].lower() or
                    s in j["entity_name"].lower() or
                    s in j["period"].lower()]

        for col, selected in self.applied_filters.items():
            if not selected:
                continue
            if col == "amount":
                data = [j for j in data if j.get("amount_fmt", "") in selected]
            elif col == "first_gl_name":
                data = [j for j in data if any(gl in selected for gl in j.get("all_gl_names", "").split(", ") if gl)]
            elif col == "entity_name":
                # Match against all entities including subsidiaries
                data = [j for j in data if any(ent in selected for ent in j.get("all_entities", "").split(", ") if ent)]
            else:
                data = [j for j in data if str(j.get(col, "")) in selected]

        if self.date_range_from:
            from_s = _date_to_sortable(self.date_range_from)
            data = [j for j in data if _date_to_sortable(j.get("date", "")) >= from_s]
        if self.date_range_to:
            to_s = _date_to_sortable(self.date_range_to)
            data = [j for j in data if _date_to_sortable(j.get("date", "")) <= to_s]

        if self.amount_range_min:
            try:
                mn = float(self.amount_range_min)
                data = [j for j in data if j.get("amount", 0) >= mn]
            except ValueError:
                pass
        if self.amount_range_max:
            try:
                mx = float(self.amount_range_max)
                data = [j for j in data if j.get("amount", 0) <= mx]
            except ValueError:
                pass

        if self.void_date_range_from:
            from_s = _date_to_sortable(self.void_date_range_from)
            data = [j for j in data if j.get("void_date") and _date_to_sortable(j["void_date"]) >= from_s]
        if self.void_date_range_to:
            to_s = _date_to_sortable(self.void_date_range_to)
            data = [j for j in data if j.get("void_date") and _date_to_sortable(j["void_date"]) <= to_s]

        if self.sort_keys:
            def compare(a, b):
                for sk in self.sort_keys:
                    ka = _sort_value(a, sk["col"])
                    kb = _sort_value(b, sk["col"])
                    if ka < kb:
                        return -1 if sk["dir"] == "asc" else 1
                    elif ka > kb:
                        return 1 if sk["dir"] == "asc" else -1
                return 0
            data = sorted(data, key=cmp_to_key(compare))

        return data

    @rx.var
    def result_count(self) -> int:
        return len(self.filtered_list)

    @rx.var
    def has_view(self) -> bool:
        return self.viewing_sr != ""


# ── Render helpers ──

def _filter_item_row(item: dict) -> rx.Component:
    return rx.hstack(
        rx.cond(
            item["selected"] == "yes",
            rx.icon("square-check", size=14, color="#7C3AED"),
            rx.icon("square", size=14, color="#CBD5E1"),
        ),
        rx.text(item["value"], font_size="13px"),
        on_click=ICJEListState.toggle_filter_item(item["value"]),
        cursor="pointer",
        spacing="2",
        padding="4px 8px",
        _hover={"bg": "#F3F4F6"},
        border_radius="4px",
        width="100%",
    )


def _col_header(label: str, col_index: int, col_key: str, **kwargs) -> rx.Component:
    is_filtered = ICJEListState.filter_active_flags[col_index] == "active"
    has_sort = ICJEListState.sort_indicators[col_index] != ""
    is_active = is_filtered | has_sort
    return rx.table.column_header_cell(
        rx.hstack(
            rx.hstack(
                rx.text(
                    label, font_size="11px", font_weight="600",
                    color=rx.cond(is_active, "#7C3AED", "inherit"),
                ),
                rx.text(
                    ICJEListState.sort_indicators[col_index],
                    font_size="10px", color="#7C3AED", font_weight="700",
                ),
                spacing="1",
                on_click=ICJEListState.toggle_sort(col_key),
                cursor="pointer",
                _hover={"color": "#7C3AED"},
            ),
            rx.box(
                rx.icon_button(
                    rx.icon("list-filter", size=10),
                    on_click=ICJEListState.open_filter_modal(col_key),
                    variant="ghost",
                    size="1",
                    color=rx.cond(is_filtered, "white", "#C4C9D4"),
                    bg=rx.cond(is_filtered, "#7C3AED", "transparent"),
                    border_radius="4px",
                    padding="0",
                    min_width="20px",
                    height="20px",
                    _hover={"bg": rx.cond(is_filtered, "#5B47B0", "#F3F4F6")},
                ),
                position="relative",
            ),
            spacing="1", align="center",
        ),
        bg=rx.cond(is_active, "#F3F0FF", "transparent"),
        border_bottom=rx.cond(is_active, "2px solid #7C3AED", "none"),
        **kwargs,
    )


def _view_line_row(line: dict, index: int) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(index + 1, font_size="11px", color="#94A3B8", font_family="monospace"), text_align="center"),
        rx.table.cell(rx.text(line["subsidiary_name"], font_size="12px", font_weight="500", color="#7C3AED")),
        rx.table.cell(rx.text(line["gl_name"], font_size="12px", font_weight="500")),
        rx.table.cell(rx.text(line["name"], font_size="12px", color="#5C6475")),
        rx.table.cell(rx.cond(line["has_debit"] == "yes", rx.text("\u20b9 ", line["debit_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.text("\u2014", color="#CBD5E1")), text_align="right"),
        rx.table.cell(rx.cond(line["has_credit"] == "yes", rx.text("\u20b9 ", line["credit_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="500"), rx.text("\u2014", color="#CBD5E1")), text_align="right"),
    )


def _je_row(je: dict, index: int) -> rx.Component:
    is_void = je["is_void"] == "Yes"
    is_draft = je["is_draft"] == "Yes"
    has_link = je["document_link"] != ""
    is_active = ICJEListState.viewing_sr == je["sr_number"]
    click = ICJEListState.view_je(je["sr_number"])

    return rx.fragment(
        rx.table.row(
            rx.table.cell(rx.text(je["sr_number"], font_size="12px", font_weight="600", font_family="'JetBrains Mono', monospace", color="#7C3AED"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(je["document_number"], font_size="12px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(je["date"], font_size="12px"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(je["period"], font_size="12px"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(je["entity_name"], font_size="12px", font_weight="500"), on_click=click, cursor="pointer"),
            rx.table.cell(rx.text(je["first_name"], font_size="12px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(
                rx.text("\u20b9 ", je["amount_fmt"], font_size="12px", font_family="'JetBrains Mono', monospace", font_weight="600"),
                text_align="right", on_click=click, cursor="pointer",
            ),
            rx.table.cell(rx.text(je["narration"], font_size="12px", color="#5C6475", max_width="180px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), on_click=click, cursor="pointer"),
            rx.table.cell(
                rx.cond(is_draft, rx.badge("Yes", color_scheme="yellow", size="1"), rx.text("No", font_size="12px", color="#94A3B8")),
                text_align="center", on_click=click, cursor="pointer",
            ),
            rx.table.cell(
                rx.cond(is_void, rx.badge("VOID", color_scheme="red", size="1"), rx.text("\u2014", color="#CBD5E1")),
                text_align="center", on_click=click, cursor="pointer",
            ),
            rx.table.cell(rx.text(je["void_date"], font_size="12px", color="#5C6475"), on_click=click, cursor="pointer"),
            rx.table.cell(
                rx.cond(has_link, rx.text("Link", font_size="12px", color="#7C3AED", text_decoration="underline"), rx.text("\u2014", color="#CBD5E1")),
                text_align="center",
            ),
            # GLs
            rx.table.cell(rx.text(je["first_gl_name"], font_size="12px", color="#5C6475", max_width="140px", overflow="hidden", text_overflow="ellipsis", white_space="nowrap"), on_click=click, cursor="pointer"),
            # Linked
            rx.table.cell(
                rx.cond(je["has_links"] == "yes", rx.badge(je["linked_count"], " linked", color_scheme="yellow", size="1"), rx.text("\u2014", color="#CBD5E1")),
                text_align="center", on_click=click, cursor="pointer",
            ),
            rx.table.cell(
                rx.hstack(
                    rx.button("View", on_click=ICJEListState.view_je_page(je["sr_number"]), variant="outline", color_scheme="violet", size="1"),
                    rx.cond(
                        je["is_locked"] == "yes",
                        rx.button("Edit", variant="outline", size="1", disabled=True, color="#94A3B8", cursor="not-allowed"),
                        rx.button("Edit", on_click=ICJEListState.edit_je(je["sr_number"]), variant="outline", size="1"),
                    ),
                    rx.button("Copy", on_click=ICJEListState.copy_je(je["sr_number"]), variant="outline", color_scheme="green", size="1"),
                    spacing="2",
                ),
            ),
            bg=rx.cond(is_active, "#F3F0FF", "white"),
            _hover={"bg": rx.cond(is_active, "#F3F0FF", "#F8FAFC")},
        ),
        # ── Inline detail row ──
        rx.cond(
            is_active,
            rx.table.row(
                rx.table.cell(
                    rx.box(
                        rx.hstack(
                            rx.hstack(
                                rx.text("LINE ITEMS \u2014 ", font_size="11px", font_weight="700", color="#5C6475", letter_spacing="0.08em"),
                                rx.text(je["sr_number"], font_size="11px", font_weight="700", color="#7C3AED", font_family="'JetBrains Mono', monospace"),
                                spacing="1",
                            ),
                            rx.button(rx.icon("x", size=14), on_click=ICJEListState.close_view, variant="ghost", size="1"),
                            justify="between", margin_bottom="8px",
                        ),
                        rx.table.root(
                            rx.table.header(rx.table.row(
                                rx.table.column_header_cell("#", width="40px", text_align="center"),
                                rx.table.column_header_cell("Subsidiary"),
                                rx.table.column_header_cell("GL Account"),
                                rx.table.column_header_cell("Name"),
                                rx.table.column_header_cell("Debit (\u20b9)", text_align="right"),
                                rx.table.column_header_cell("Credit (\u20b9)", text_align="right"),
                            )),
                            rx.table.body(
                                rx.foreach(ICJEListState.view_lines, lambda line, idx: _view_line_row(line, idx)),
                            ),
                            width="100%",
                        ),
                        padding="12px 20px",
                    ),
                    col_span=16, bg="#FAF8FF", border_top="2px solid #7C3AED",
                ),
            ),
            rx.fragment(),
        ),
    )


def _filter_modal() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(ICJEListState.filter_modal_title),
            rx.alert_dialog.description(
                rx.box(
                    rx.cond(
                        ICJEListState.show_range_inputs,
                        rx.box(
                            rx.text("RANGE", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                            rx.hstack(
                                rx.input(
                                    value=ICJEListState.filter_modal_range_from,
                                    on_change=ICJEListState.set_filter_modal_range_from,
                                    placeholder=ICJEListState.range_label_from,
                                    size="2", flex="1",
                                ),
                                rx.text("to", font_size="12px", color="#94A3B8"),
                                rx.input(
                                    value=ICJEListState.filter_modal_range_to,
                                    on_change=ICJEListState.set_filter_modal_range_to,
                                    placeholder=ICJEListState.range_label_to,
                                    size="2", flex="1",
                                ),
                                spacing="2", align="center",
                            ),
                            margin_bottom="12px",
                            padding_bottom="12px",
                            border_bottom="1px solid #E9ECF2",
                        ),
                        rx.fragment(),
                    ),
                    rx.text("VALUES", font_size="10px", font_weight="700", color="#94A3B8", letter_spacing="0.08em", margin_bottom="6px"),
                    rx.input(
                        value=ICJEListState.filter_modal_search,
                        on_change=ICJEListState.set_filter_modal_search,
                        placeholder="Search values...",
                        size="2", margin_bottom="8px", width="100%",
                    ),
                    rx.hstack(
                        rx.button("Select All", on_click=ICJEListState.select_all_filter_items, variant="ghost", size="1", color_scheme="violet"),
                        rx.button("Clear", on_click=ICJEListState.clear_all_filter_items, variant="ghost", size="1"),
                        rx.spacer(),
                        rx.text(ICJEListState.filter_modal_count, " selected", font_size="11px", color="#94A3B8"),
                        spacing="2", margin_bottom="4px",
                    ),
                    rx.box(
                        rx.foreach(ICJEListState.filter_modal_items, _filter_item_row),
                        max_height="260px",
                        overflow_y="auto",
                        border="1px solid #E9ECF2",
                        border_radius="6px",
                        padding="4px",
                    ),
                ),
            ),
            rx.hstack(
                rx.button("Clear Filter", on_click=ICJEListState.clear_column_filter, variant="ghost", color_scheme="red", size="2"),
                rx.spacer(),
                rx.button("Cancel", on_click=ICJEListState.close_filter_modal, variant="outline", size="2"),
                rx.button("Apply", on_click=ICJEListState.apply_filter, color_scheme="violet", size="2"),
                spacing="3", margin_top="16px", width="100%",
            ),
            on_escape_key_down=ICJEListState.close_filter_modal,
        ),
        open=ICJEListState.filter_modal_open,
        on_open_change=lambda v: ICJEListState.close_filter_modal(),
    )


def icje_list_page() -> rx.Component:
    return layout(rx.flex(
        # ── Top bar ──
        rx.hstack(
            rx.hstack(
                rx.box(
                    rx.text("IC", font_weight="700", font_size="11px", color="white"),
                    width="38px", height="34px", border_radius="8px",
                    bg="linear-gradient(135deg, #7C3AED, #9E77ED)",
                    display="flex", align_items="center", justify_content="center",
                ),
                rx.box(
                    rx.heading("Inter-Company JEs", size="4"),
                    rx.text(ICJEListState.result_count, " entries", font_size="11px", color="#94A3B8"),
                ),
                spacing="3",
            ),
            rx.link(rx.button("+ New ICJE", color_scheme="violet", size="2"), href="/icje/add"),
            justify="between", padding="12px 32px", bg="white",
            border_bottom="1px solid #E1E5EE",
            flex_shrink="0",
        ),

        # ── Toast notification ──
        rx.cond(
            ICJEListState.has_toast,
            rx.hstack(
                rx.icon("circle-check", size=16, color="#16A34A"),
                rx.text(ICJEListState.toast_message, font_size="13px", font_weight="500", color="#166534"),
                rx.spacer(),
                rx.icon_button(rx.icon("x", size=14), on_click=ICJEListState.dismiss_toast, variant="ghost", size="1"),
                padding="8px 32px", bg="#ECFDF5", border_bottom="1px solid #A7F3D0",
                align="center",
                flex_shrink="0",
            ),
            rx.fragment(),
        ),

        # ── Search bar ──
        rx.hstack(
            rx.input(
                value=ICJEListState.filter_search,
                on_change=ICJEListState.set_filter_search,
                placeholder="Search sr no, narration, doc no, name, entity, period...",
                size="2", width="380px",
            ),
            rx.cond(
                ICJEListState.has_active_filters,
                rx.button("Clear All Filters & Sort", on_click=ICJEListState.clear_all_filters, variant="outline", color_scheme="red", size="2"),
                rx.fragment(),
            ),
            spacing="3", padding="16px 28px 12px",
            flex_shrink="0",
        ),

        # ── Table ──
        rx.box(
            rx.table.root(
                rx.table.header(rx.table.row(
                    _col_header("Sr No.", 0, "sr_number"),
                    _col_header("Doc No.", 1, "document_number"),
                    _col_header("Date", 2, "date"),
                    _col_header("Period", 3, "period"),
                    _col_header("Entity", 4, "entity_name"),
                    _col_header("Name", 5, "first_name"),
                    _col_header("Amount (\u20b9)", 6, "amount", text_align="right"),
                    _col_header("Narration", 7, "narration"),
                    _col_header("Draft?", 8, "is_draft", text_align="center"),
                    _col_header("Void?", 9, "is_void", text_align="center"),
                    _col_header("Void Date", 10, "void_date"),
                    _col_header("Doc Link", 11, "document_link", text_align="center"),
                    _col_header("GLs", 12, "first_gl_name"),
                    _col_header("Linked", 13, "linked_count", text_align="center"),
                    rx.table.column_header_cell("Actions"),
                ), position="sticky", top="0", z_index="10", background="white"),
                rx.table.body(
                    rx.foreach(ICJEListState.filtered_list, lambda je, idx: _je_row(je, idx)),
                ),
                width="100%",
            ),
            bg="white", border_radius="12px", border="1px solid #E1E5EE",
            box_shadow="0 1px 3px rgba(15,17,23,0.06), 0 1px 2px rgba(15,17,23,0.04)",
            overflow_x="auto", overflow_y="auto",
            flex="1", min_height="0",
            margin="0 28px 16px",
        ),

        # Filter modal
        _filter_modal(),

        direction="column", height="100vh", max_height="100vh", overflow="hidden",
        bg="#F4F6F9", on_mount=ICJEListState.load_data,
    ))
