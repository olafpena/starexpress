"""Conciliación bancaria: cuenta puente de tarjetas, Deposito Bancario y la fecha de
depósito por conciliación (taller/erp/conciliacion.py).

Crea los campos nuevos del Payment Entry y los permisos del depósito. Si la compañía ya
está configurada, vuelve a correr configurar(): crea "Tarjetas por depositar" y pasa a
ella Credit Card, Debit Card y AMEX. Los cobros con tarjeta que ya entraron a Banco se
quedan donde están."""

import frappe

from taller.erp.documentos import crear_campos_personalizados
from taller.flujo.configuracion import asignar_permisos


def execute():
    crear_campos_personalizados()
    asignar_permisos()
    conf = frappe.get_single("Configuracion Taller")
    if conf.company and conf.configurado_el:
        from taller.erp.configuracion_empresa import configurar
        from taller.taller.doctype.configuracion_taller.configuracion_taller import CAMPOS_CUENTA

        try:
            cuentas = configurar(conf.company, {clave: conf.get(campo) for campo, clave in CAMPOS_CUENTA.items()})
            if not conf.cuenta_tarjetas and cuentas.get("tarjetas"):
                frappe.db.set_single_value("Configuracion Taller", "cuenta_tarjetas", cuentas["tarjetas"])
        except Exception:
            frappe.log_error("taller: patch conciliacion")
