"""
Accounting Software — Main App
Registers all 32 page routes.
"""
import reflex as rx

# ── Accounting Entries: JE ──
from accounting_app.pages.je.add import je_add_page
from accounting_app.pages.je.list import je_list_page
from accounting_app.pages.je.edit import je_edit_page
from accounting_app.pages.je.view import je_view_page

# ── Accounting Entries: ICJE ──
from accounting_app.pages.icje.add import icje_add_page
from accounting_app.pages.icje.list import icje_list_page
from accounting_app.pages.icje.edit import icje_edit_page
from accounting_app.pages.icje.view import icje_view_page

# ── Accounting Entries: Sales Invoice ──
from accounting_app.pages.invoice.add import inv_add_page
from accounting_app.pages.invoice.list import inv_list_page
from accounting_app.pages.invoice.edit import inv_edit_page
from accounting_app.pages.invoice.view import inv_view_page

# ── Accounting Entries: Expense Bill ──
from accounting_app.pages.expense.add import exp_add_page
from accounting_app.pages.expense.list import exp_list_page
from accounting_app.pages.expense.edit import exp_edit_page
from accounting_app.pages.expense.view import exp_view_page

# ── Accounting Entries: Banking ──
from accounting_app.pages.banking.add import bank_add_page
from accounting_app.pages.banking.upload import bank_upload_page
from accounting_app.pages.banking.clear import bank_clear_page
from accounting_app.pages.banking.approve import bank_approve_page
from accounting_app.pages.banking.txn_list import bank_txn_list_page
from accounting_app.pages.banking.excluded import bank_excluded_page

# ── Accounting Entries: Other ──
from accounting_app.pages.mapping.mapping import mapping_page
from accounting_app.pages.accounting.void import mark_void_page

# ── GL View ──
from accounting_app.pages.gl_view.view import gl_view_page

# ── Masters ──
from accounting_app.pages.masters.chart_of_accounts import chart_of_accounts_page
from accounting_app.pages.masters.entities import entities_page
from accounting_app.pages.masters.cost_centers import cost_centers_page
from accounting_app.pages.masters.tds_sections import tds_sections_page
from accounting_app.pages.masters.gl_types import gl_types_page
from accounting_app.pages.masters.gl_subtypes import gl_subtypes_page
from accounting_app.pages.masters.gl_type_map import gl_type_map_page
from accounting_app.pages.masters.gl_subtype_map import gl_subtype_map_page
from accounting_app.pages.masters.users import users_page
from accounting_app.pages.masters.user_roles import user_roles_page
from accounting_app.pages.masters.date_closed import date_closed_page
from accounting_app.pages.masters.period_closed import period_closed_page

# ── Reports ──
from accounting_app.pages.reports.trial_balance import trial_balance_page


# ── Google Fonts ──
stylesheets = [
    "https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap",
]

# ── Global Styles ──
style = {
    "font_family": "'DM Sans', sans-serif",
    "::selection": {"background": "#4F6EF7", "color": "white"},
}

# ── Register All Routes ──
app = rx.App(
    stylesheets=stylesheets,
    style=style,
)

# Accounting Entries — JE
app.add_page(je_add_page, route="/je/add", title="JE — Add New")
app.add_page(je_list_page, route="/je/list", title="JE — List")
app.add_page(je_edit_page, route="/je/edit", title="JE — Edit")
app.add_page(je_view_page, route="/je/view", title="JE — View")

# Accounting Entries — ICJE
app.add_page(icje_add_page, route="/icje/add", title="ICJE — Add New")
app.add_page(icje_list_page, route="/icje/list", title="ICJE — List")
app.add_page(icje_edit_page, route="/icje/edit", title="ICJE — Edit")
app.add_page(icje_view_page, route="/icje/view", title="ICJE — View")

# Accounting Entries — Sales Invoice
app.add_page(inv_add_page, route="/invoice/add", title="Sales Invoice — Add")
app.add_page(inv_list_page, route="/invoice/list", title="Sales Invoice — List")
app.add_page(inv_edit_page, route="/invoice/edit", title="Sales Invoice — Edit")
app.add_page(inv_view_page, route="/invoice/view", title="Sales Invoice — View")

# Accounting Entries — Expense Bill
app.add_page(exp_add_page, route="/expense/add", title="Expense Bill — Add")
app.add_page(exp_list_page, route="/expense/list", title="Expense Bill — List")
app.add_page(exp_edit_page, route="/expense/edit", title="Expense Bill — Edit")
app.add_page(exp_view_page, route="/expense/view", title="Expense Bill — View")

# Accounting Entries — Banking
app.add_page(bank_add_page, route="/banking/add", title="Bank — Add Transaction")
app.add_page(bank_upload_page, route="/banking/upload", title="Bank — Upload Statement")
app.add_page(bank_clear_page, route="/banking/clear", title="Bank — Clear")
app.add_page(bank_approve_page, route="/banking/approve", title="Bank — Approve")
app.add_page(bank_txn_list_page, route="/banking/list", title="Bank — Transaction List")
app.add_page(bank_excluded_page, route="/banking/excluded", title="Bank — Excluded List")

# Accounting Entries — Other
app.add_page(mapping_page, route="/accounting/mapping", title="Transaction Mapping")
app.add_page(mark_void_page, route="/accounting/void", title="Mark Void")

# GL View
app.add_page(gl_view_page, route="/gl-view", title="GL View")

# Masters
app.add_page(chart_of_accounts_page, route="/masters/chart-of-accounts", title="Chart of Accounts")
app.add_page(entities_page, route="/masters/entities", title="Entities")
app.add_page(cost_centers_page, route="/masters/cost-centers", title="Cost Centers")
app.add_page(tds_sections_page, route="/masters/tds-sections", title="TDS Sections")
app.add_page(gl_types_page, route="/masters/gl-types", title="GL Types")
app.add_page(gl_subtypes_page, route="/masters/gl-subtypes", title="GL SubTypes")
app.add_page(gl_type_map_page, route="/masters/gl-type-map", title="GL Type Display Map")
app.add_page(gl_subtype_map_page, route="/masters/gl-subtype-map", title="GL SubType Display Map")
app.add_page(users_page, route="/masters/users", title="User Management")
app.add_page(user_roles_page, route="/masters/user-roles", title="User Roles")
app.add_page(date_closed_page, route="/masters/date-closed", title="Date Closed")
app.add_page(period_closed_page, route="/masters/period-closed", title="Period Closed")

# Reports
app.add_page(trial_balance_page, route="/reports/trial-balance", title="Trial Balance")

# Home redirects to JE Add
app.add_page(je_add_page, route="/", title="Accounting Software")
