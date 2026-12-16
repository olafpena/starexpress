"""Estado del CFDI y UUID en la Orden Taller: los toma de las facturas ya timbradas."""

import frappe

from taller.erp.documentos import CAMPOS_CFDI, calcular_cfdi


def execute():
    campos = [c for par in CAMPOS_CFDI.values() for c in par]
    for orden in frappe.get_all("Orden Taller", fields=["name", *CAMPOS_CFDI],
                                or_filters={c: ["is", "set"] for c in CAMPOS_CFDI}):
        calcular_cfdi(orden)
        frappe.db.set_value("Orden Taller", orden.name, {c: orden.get(c) for c in campos}, update_modified=False)
