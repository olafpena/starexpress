"""Compañías configuradas desde la terminal (taller.erp.configuracion_empresa.configurar).

Antes solo el botón de Configuracion Taller anotaba `configurado_el`, así que en esos sitios
los parches v0_13 se saltaron configurar() y faltan Debit Card, AMEX, la cuenta "Tarjetas por
depositar" y el artículo ESTETICA. Si la compañía ya tiene el catálogo del taller pero no el
registro, se vuelve a configurar con las cuentas que usa hoy (no con las sugeridas)."""

import frappe

from taller.erp import configuracion_empresa as ce


def execute():
    conf = frappe.get_single("Configuracion Taller")
    company = conf.company or frappe.defaults.get_global_default("company")
    if conf.configurado_el or not company or not configurada(company):
        return
    try:
        ce.configurar(company, cuentas_en_uso(company))
    except Exception:
        frappe.log_error("taller: patch registrar_configuracion")
        print("No se pudo completar la configuración del taller: revísala en Configuracion Taller "
              "> Configurar compañía (detalle en Error Log).")


def configurada(company):
    return bool(frappe.db.exists("Item Default", {"parent": "MO-HOJ", "parenttype": "Item", "company": company}))


def cuentas_en_uso(company):
    """Clave -> cuenta que la compañía, los artículos y las formas de pago ya usan."""
    empresa = frappe.get_cached_doc("Company", company)
    articulo = lambda codigo, campo: frappe.db.get_value(
        "Item Default", {"parent": codigo, "parenttype": "Item", "company": company}, campo)
    cuentas = {clave: empresa.get(campo) for campo, clave in ce.CUENTAS.items()}
    cuentas[ce.CUENTA_INGRESO_SERVICIOS] = articulo("MO-HOJ", "income_account")
    cuentas[ce.CUENTA_COSTO] = articulo("MO-HOJ", "expense_account")
    cuentas[ce.CUENTA_CAJA] = frappe.db.get_value(
        "Mode of Payment Account", {"parent": "Cash", "company": company}, "default_account")
    return {clave: cuenta for clave, cuenta in cuentas.items() if cuenta}
