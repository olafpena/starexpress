"""Facturas de varias órdenes, estado de cobro y fecha de depósito (taller/erp/documentos.py).

Crea los campos nuevos de Sales Invoice, Sales Invoice Item y Payment Entry, pone la
orden en los renglones de las facturas que ya existen y recalcula los montos de cada
orden para llenar por_cobrar y estado_cobro.
"""

import frappe

from taller.erp.documentos import actualizar_orden, crear_campos_personalizados


def execute():
    crear_campos_personalizados()
    frappe.db.sql("""
        update `tabSales Invoice Item` i join `tabSales Invoice` f on f.name = i.parent
        set i.orden_taller = f.orden_taller
        where i.parenttype = 'Sales Invoice' and ifnull(f.orden_taller, '') != ''
          and ifnull(i.orden_taller, '') = ''""")
    frappe.db.sql("""
        update `tabSales Invoice` set ordenes_taller = orden_taller
        where ifnull(orden_taller, '') != '' and ifnull(ordenes_taller, '') = ''""")
    for nombre in frappe.get_all("Orden Taller", pluck="name"):
        actualizar_orden(nombre)
