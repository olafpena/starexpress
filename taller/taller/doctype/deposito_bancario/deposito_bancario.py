"""
Depósito bancario: pasa al banco cobros que no llegaron directo (ver taller/erp/conciliacion.py).

    Tarjetas  la terminal deposita varios cobros juntos y sin la comisión. Los cobros están
              en la cuenta puente "Tarjetas por depositar".
    Efectivo  el efectivo de caja que se lleva al banco.

Al enviarlo crea un asiento (Journal Entry, tipo Bank Entry):

    Banco                   monto depositado     (cargo)
    Comisiones bancarias    comisión sin IVA     (cargo)
    IVA acreditable         IVA de la comisión   (cargo)
    Tarjetas / Caja         total de los cobros  (abono)

Ese asiento es el que se concilia contra el estado de cuenta. A cada cobro le pone la
fecha de depósito y el depósito que lo incluye; al cancelar se deshace todo.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from taller.erp import conciliacion


class DepositoBancario(Document):
    def validate(self):
        self.company = self.company or frappe.defaults.get_user_default("Company")
        conciliacion.cuentas_por_omision(self)
        self.validar_pagos()
        self.calcular_montos()
        self.titulo = f"{_(self.tipo)} {frappe.format(self.fecha, {'fieldtype': 'Date'})}"

    def validar_pagos(self):
        if not self.pagos:
            frappe.throw(_("Agrega los cobros que incluye el depósito (botón \"Traer cobros pendientes\")."))
        vistos = set()
        for fila in self.pagos:
            if fila.pago in vistos:
                frappe.throw(_("Renglón {0}: el cobro {1} está repetido.").format(fila.idx, fila.pago))
            vistos.add(fila.pago)
            pago = frappe.db.get_value("Payment Entry", fila.pago, [
                "docstatus", "company", "paid_to", "payment_type", "posting_date", "paid_amount",
                "mode_of_payment", "party_name", "reference_no", "deposito_bancario"], as_dict=True)
            if not pago or pago.docstatus != 1 or pago.payment_type != "Receive":
                frappe.throw(_("Renglón {0}: {1} no es un cobro enviado.").format(fila.idx, fila.pago))
            if pago.company != self.company or pago.paid_to != self.cuenta_origen:
                frappe.throw(_("Renglón {0}: el cobro {1} no entró a {2}.").format(fila.idx, fila.pago, self.cuenta_origen))
            if getdate(pago.posting_date) > getdate(self.fecha):
                frappe.throw(_("Renglón {0}: el cobro {1} es posterior al depósito.").format(fila.idx, fila.pago))
            if pago.deposito_bancario and pago.deposito_bancario != self.name:
                frappe.throw(_("Renglón {0}: el cobro {1} ya está en el depósito {2}.").format(
                    fila.idx, fila.pago, pago.deposito_bancario))
            fila.update({"fecha": pago.posting_date, "forma_pago": pago.mode_of_payment, "cliente": pago.party_name,
                         "referencia": pago.reference_no, "monto": pago.paid_amount})

    def calcular_montos(self):
        self.total_pagos = flt(sum(flt(f.monto) for f in self.pagos), 2)
        self.comision = flt(self.total_pagos - flt(self.monto_depositado), 2)
        if self.comision < 0:
            frappe.throw(_("El monto depositado ({0}) es mayor que el total de los cobros ({1}): revisa que estén todos.")
                         .format(frappe.format(self.monto_depositado, {"fieldtype": "Currency"}),
                                 frappe.format(self.total_pagos, {"fieldtype": "Currency"})))
        if self.tipo == conciliacion.TIPO_EFECTIVO and self.comision:
            frappe.throw(_("En efectivo el monto depositado debe ser igual al total de los cobros (diferencia {0}).")
                         .format(frappe.format(self.comision, {"fieldtype": "Currency"})))
        tasa = conciliacion.tasa_iva(self.company) if self.comision_incluye_iva else 0
        self.iva_comision = flt(self.comision * tasa / (1 + tasa), 2) if self.cuenta_iva else 0
        self.comision_neta = flt(self.comision - self.iva_comision, 2)
        if self.comision and not self.cuenta_comisiones:
            frappe.throw(_("Elige la cuenta de Comisiones bancarias (o configúrala en Configuracion Taller)."))

    def on_submit(self):
        conciliacion.registrar_deposito(self)

    def on_cancel(self):
        self.ignore_linked_doctypes = ["Journal Entry", "Payment Entry", "GL Entry"]
        conciliacion.deshacer_deposito(self)
