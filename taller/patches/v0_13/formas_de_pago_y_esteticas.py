"""Grupo de cobranza de las formas de pago, Debit Card y AMEX, nota del cobro, y el
artículo ESTETICA (grupo Estéticas) para facturar estéticas sin Orden Taller.

Si la compañía ya está configurada (Configuracion Taller), vuelve a correr
configurar() con las mismas cuentas: es idempotente y crea lo nuevo. Si no, solo
pone el grupo de cobranza a las formas de pago que existan."""

import frappe

from taller.erp.configuracion_empresa import configurar, grupo_de_forma_pago
from taller.erp.documentos import CAMPO_GRUPO_COBRANZA, crear_campos_personalizados


def execute():
    crear_campos_personalizados()
    conf = frappe.get_single("Configuracion Taller")
    if conf.company and conf.configurado_el:
        from taller.taller.doctype.configuracion_taller.configuracion_taller import CAMPOS_CUENTA

        try:
            configurar(conf.company, {clave: conf.get(campo) for campo, clave in CAMPOS_CUENTA.items()})
        except Exception:
            frappe.log_error("taller: patch formas_de_pago_y_esteticas")
    for mp in frappe.get_all("Mode of Payment", fields=["name", "type", CAMPO_GRUPO_COBRANZA]):
        if not mp.get(CAMPO_GRUPO_COBRANZA):
            frappe.db.set_value("Mode of Payment", mp.name, CAMPO_GRUPO_COBRANZA, grupo_de_forma_pago(mp.name, mp.type))
