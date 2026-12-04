"""
Conciliación bancaria del taller.

Cómo llega cada cobro al banco (cuentas de las formas de pago, configuracion_empresa):

    Transferencia, cheque   directo a Banco: el Payment Entry se concilia contra el estado de cuenta
    Tarjetas                a "Tarjetas por depositar"; la terminal deposita después, junto y sin la
                            comisión -> Deposito Bancario (tipo Tarjetas) pasa el neto al banco
    Efectivo                a Caja -> Deposito Bancario (tipo Efectivo) cuando se lleva al banco

En el banco se concilian con Bank Reconciliation Tool de ERPNext los Payment Entry directos
y los asientos de los depósitos. Al conciliar, ERPNext pone la fecha de conciliación
(clearance_date); `al_cambiar_movimiento_bancario` la copia a la fecha de depósito del
cobro (o de los cobros del depósito), y la quita si se deshace la conciliación.
"""

import frappe
from frappe import _
from frappe.utils import flt

from taller.erp.documentos import CAMPO_DEPOSITO, tasa_impuestos

DOCTYPE_DEPOSITO = "Deposito Bancario"
TIPO_TARJETAS, TIPO_EFECTIVO = "Tarjetas", "Efectivo"
CAMPO_DEPOSITO_BANCARIO = "deposito_bancario"
CAMPO_POR_CONCILIACION = "deposito_por_conciliacion"


def tasa_iva(company):
    return tasa_impuestos(company) or 0.16


def _configuracion():
    return frappe.get_cached_doc("Configuracion Taller")


def _cuenta_de_forma(forma, company):
    from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account

    if not frappe.db.exists("Mode of Payment", forma):
        return None
    try:
        return get_bank_cash_account(forma, company).get("account")
    except frappe.ValidationError:
        frappe.clear_last_message()
        return None


def cuentas_por_omision(doc):
    """Cuentas del depósito que falten: la de origen según el tipo, el banco y las de la comisión."""
    conf = _configuracion()
    misma = conf.company == doc.company
    if not doc.cuenta_origen:
        if doc.tipo == TIPO_EFECTIVO:
            doc.cuenta_origen = (misma and conf.cuenta_caja) or _cuenta_de_forma("Cash", doc.company)
        else:
            doc.cuenta_origen = (misma and conf.cuenta_tarjetas) or _cuenta_de_forma("Credit Card", doc.company)
    if not doc.cuenta_banco:
        doc.cuenta_banco = (misma and conf.cuenta_banco) or frappe.get_cached_value(
            "Company", doc.company, "default_bank_account")
    if misma:
        doc.cuenta_comisiones = doc.cuenta_comisiones or conf.cuenta_comisiones
        doc.cuenta_iva = doc.cuenta_iva or conf.cuenta_iva_acreditable


@frappe.whitelist()
def cobros_pendientes(company, cuenta_origen, hasta):
    """Cobros que entraron a la cuenta de origen y todavía no están en un depósito."""
    frappe.has_permission(DOCTYPE_DEPOSITO, "create", throw=True)
    return frappe.get_all("Payment Entry", filters={
        "docstatus": 1, "payment_type": "Receive", "company": company, "paid_to": cuenta_origen,
        "posting_date": ["<=", hasta], CAMPO_DEPOSITO_BANCARIO: ["is", "not set"]},
        fields=["name as pago", "posting_date as fecha", "mode_of_payment as forma_pago",
                "party_name as cliente", "reference_no as referencia", "paid_amount as monto"],
        order_by="posting_date, name")


@frappe.whitelist()
def cuentas_del_deposito(company, tipo):
    doc = frappe._dict(company=company, tipo=tipo)
    cuentas_por_omision(doc)
    return doc


# ==========================================================================
# Deposito Bancario: asiento y fechas de depósito de sus cobros
# ==========================================================================
def registrar_deposito(doc):
    je = frappe.new_doc("Journal Entry")
    je.voucher_type = "Bank Entry"
    je.company = doc.company
    je.posting_date = doc.fecha
    je.cheque_no = doc.referencia or doc.name
    je.cheque_date = doc.fecha
    je.user_remark = _("Depósito {0} ({1}): {2} cobro(s)").format(doc.name, _(doc.tipo), len(doc.pagos))
    je.append("accounts", {"account": doc.cuenta_banco, "debit_in_account_currency": flt(doc.monto_depositado)})
    if flt(doc.comision_neta):
        je.append("accounts", {"account": doc.cuenta_comisiones, "debit_in_account_currency": flt(doc.comision_neta),
                               "cost_center": frappe.get_cached_value("Company", doc.company, "cost_center")})
    if flt(doc.iva_comision):
        je.append("accounts", {"account": doc.cuenta_iva, "debit_in_account_currency": flt(doc.iva_comision)})
    je.append("accounts", {"account": doc.cuenta_origen, "credit_in_account_currency": flt(doc.total_pagos)})
    je.flags.ignore_permissions = True
    je.insert()
    je.submit()
    doc.db_set("journal_entry", je.name)
    for fila in doc.pagos:
        frappe.db.set_value("Payment Entry", fila.pago, {
            CAMPO_DEPOSITO: doc.fecha, CAMPO_DEPOSITO_BANCARIO: doc.name, CAMPO_POR_CONCILIACION: 0})


def deshacer_deposito(doc):
    if doc.journal_entry and frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus") == 1:
        if frappe.db.get_value("Journal Entry", doc.journal_entry, "clearance_date"):
            frappe.throw(_("El asiento {0} ya está conciliado con el banco: deshaz primero la conciliación.")
                         .format(doc.journal_entry))
        je = frappe.get_doc("Journal Entry", doc.journal_entry)
        je.flags.ignore_permissions = True
        je.cancel()
    for fila in doc.pagos:
        if frappe.db.get_value("Payment Entry", fila.pago, CAMPO_DEPOSITO_BANCARIO) == doc.name:
            frappe.db.set_value("Payment Entry", fila.pago, {
                CAMPO_DEPOSITO: None, CAMPO_DEPOSITO_BANCARIO: None, CAMPO_POR_CONCILIACION: 0})


# ==========================================================================
# Bank Transaction (hooks.py -> doc_events): fecha de depósito al conciliar
# ==========================================================================
def al_cambiar_movimiento_bancario(doc, method=None):
    vouchers = {(r.payment_document, r.payment_entry) for r in doc.payment_entries}
    anterior = doc.get_doc_before_save()
    if anterior:  # los que se quitaron al deshacer la conciliación
        vouchers |= {(r.payment_document, r.payment_entry) for r in anterior.payment_entries}
    for doctype, nombre in vouchers:
        if doctype == "Payment Entry":
            sincronizar_pago(nombre)
        elif doctype == "Journal Entry":
            sincronizar_asiento(nombre)


def sincronizar_pago(nombre):
    """La fecha de depósito de un cobro que llegó directo al banco es la de su conciliación,
    salvo que la hayan capturado a mano."""
    pago = frappe.db.get_value("Payment Entry", nombre, ["clearance_date", CAMPO_DEPOSITO, CAMPO_POR_CONCILIACION,
                                                        CAMPO_DEPOSITO_BANCARIO], as_dict=True)
    if not pago or pago.get(CAMPO_DEPOSITO_BANCARIO):
        return
    if pago.clearance_date and (not pago.get(CAMPO_DEPOSITO) or pago.get(CAMPO_POR_CONCILIACION)):
        frappe.db.set_value("Payment Entry", nombre, {CAMPO_DEPOSITO: pago.clearance_date, CAMPO_POR_CONCILIACION: 1})
    elif not pago.clearance_date and pago.get(CAMPO_POR_CONCILIACION):
        frappe.db.set_value("Payment Entry", nombre, {CAMPO_DEPOSITO: None, CAMPO_POR_CONCILIACION: 0})


def sincronizar_asiento(nombre):
    """El asiento de un Deposito Bancario conciliado: anota la fecha en el depósito."""
    deposito = frappe.db.get_value(DOCTYPE_DEPOSITO, {"journal_entry": nombre, "docstatus": 1}, "name")
    if deposito:
        frappe.db.set_value(DOCTYPE_DEPOSITO, deposito, "fecha_conciliacion",
                            frappe.db.get_value("Journal Entry", nombre, "clearance_date"))
