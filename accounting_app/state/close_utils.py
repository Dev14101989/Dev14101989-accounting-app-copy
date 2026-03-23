"""Shared utilities for date/period close enforcement."""

PERIOD_MONTH_ORDER = {
    "Apr": 1, "May": 2, "Jun": 3, "Jul": 4, "Aug": 5, "Sep": 6,
    "Oct": 7, "Nov": 8, "Dec": 9, "Jan": 10, "Feb": 11, "Mar": 12,
}


def period_sort_key(p: str) -> tuple:
    """Return (fy_start_year, month_order) for financial year ordering.
    Apr-2024 → (2024,1), Mar-2025 → (2024,12), Apr-2025 → (2025,1)
    """
    if not p or "-" not in p:
        return (9999, 0)
    parts = p.rsplit("-", 1)
    if len(parts) != 2:
        return (9999, 0)
    month, year_str = parts[0].strip(), parts[1].strip()
    try:
        yr = int(year_str)
        mo = PERIOD_MONTH_ORDER.get(month, 0)
        if mo == 0:
            return (9999, 0)
        # Apr-Dec: fy starts this year; Jan-Mar: fy started previous year
        fy_start = yr if mo <= 9 else yr - 1
        return (fy_start, mo)
    except Exception:
        return (9999, 0)


def _date_to_sortable(d: str) -> str:
    """Convert DD/MM/YYYY or YYYY-MM-DD to YYYYMMDD string for comparison."""
    if not d:
        return ""
    d = d.strip()
    if "/" in d and len(d) == 10:
        p = d.split("/")
        return f"{p[2]}{p[1]}{p[0]}"
    if "-" in d and len(d) == 10:
        return d.replace("-", "")
    return d


def is_date_locked(txn_date: str, closed_date: str) -> bool:
    """True if txn_date <= closed_date."""
    if not txn_date or not closed_date:
        return False
    return _date_to_sortable(txn_date) <= _date_to_sortable(closed_date)


def is_period_locked(txn_period: str, closed_period: str) -> bool:
    """True if txn_period <= closed_period using financial year ordering."""
    if not txn_period or not closed_period:
        return False
    return period_sort_key(txn_period) <= period_sort_key(closed_period)


def get_close_settings(client, entity_id: int) -> dict:
    """Fetch close settings for one entity. Returns {closed_date, closed_period}."""
    try:
        res = client.table("entity_close_settings").select(
            "closed_date, closed_period"
        ).eq("entity_id", entity_id).limit(1).execute()
        if res.data:
            return {
                "closed_date": res.data[0].get("closed_date") or "",
                "closed_period": res.data[0].get("closed_period") or "",
            }
    except Exception:
        pass
    return {"closed_date": "", "closed_period": ""}


def get_all_close_settings(client) -> dict:
    """Fetch close settings for all entities. Returns {entity_id: {closed_date, closed_period}}."""
    try:
        res = client.table("entity_close_settings").select(
            "entity_id, closed_date, closed_period"
        ).execute()
        return {
            r["entity_id"]: {
                "closed_date": r.get("closed_date") or "",
                "closed_period": r.get("closed_period") or "",
            }
            for r in (res.data or [])
        }
    except Exception:
        return {}
