"""
Conciliación bancaria del periodo para una cuenta (taller/erp/conciliacion.py):

    Movimientos del banco                cada movimiento del estado de cuenta con su estado
                                         (Conciliado, Parcial, Con sugerencia, Sin conciliar), con qué
                                         se concilió, las O.S. que cubre y la sugerencia si falta
    Cobros registrados sin movimiento    cobros que entraron a la cuenta del banco y depósitos
    en el banco                          bancarios del periodo que el banco todavía no muestra
    Resumen                              saldo del banco contra saldo en libros y lo que explica la diferencia

Cada renglón pendiente se concilia desde el reporte (botón "Conciliar"): elige un candidato
o crea el cobro de la orden.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate

from taller.erp import conciliacion


def execute(filters=None):
    filters = frappe._dict(filters or {})
    if not (filters.get("cuenta_bancaria") and filters.get("desde") and filters.get("hasta")):
        frappe.throw(_("Elige la cuenta bancaria y el periodo."))
    filters.desde, filters.hasta = getdate(filters.desde), getdate(filters.hasta)
    reporte = Conciliacion(filters)
    return columnas(), reporte.filas(), None, None, reporte.resumen()


def columnas():
    def col(fieldname, label, fieldtype="Data", width=120, **kw):
        return {"fieldname": fieldname, "label": _(label), "fieldtype": fieldtype, "width": width, **kw}

    return [
        col("descripcion", "Movimiento / documento", width=340),
        col("fecha", "Fecha", "Date", 100),
        col("tipo", "Tipo", width=120),
        col("abono", "Abono", "Currency", 115),
        col("cargo", "Cargo", "Currency", 115),
        col("estado", "Estado", width=120),
        col("documentos", "Conciliado con", width=260),
        col("ordenes", "O.S.", width=170),
        col("sugerencia", "Sugerencia", width=380),
        col("movimiento", "Movimiento bancario", "Link", 150, options="Bank Transaction"),
    ]


class Conciliacion:
    def __init__(self, filters):
        self.f = filters
        self.cuenta = frappe.db.get_value("Bank Account", filters.cuenta_bancaria, "account")
        self.company = frappe.db.get_value("Bank Account", filters.cuenta_bancaria, "company")
        self.totales = frappe._dict(abonos=0, cargos=0, abonos_conciliados=0, abonos_pendientes=0,
                                    cargos_pendientes=0, transito=0, depositos_transito=0)

    def filas(self):
        filas = [self.titulo(_("Movimientos del banco"))]
        filas += self.movimientos()
        filas.append({"estilo": "espacio"})
        filas.append(self.titulo(_("Cobros y depósitos registrados que el banco no muestra")))
        filas += self.en_transito()
        return filas

    def titulo(self, texto):
        return {"descripcion": texto, "estilo": "titulo"}

    def movimientos(self):
        movimientos = frappe.get_all("Bank Transaction", filters={
            "bank_account": self.f.cuenta_bancaria, "docstatus": 1, "date": ["between", [self.f.desde, self.f.hasta]]},
            fields=["name", "date", "deposit", "withdrawal", "description", "bank_party_name", "transaction_type",
                    "unallocated_amount"], order_by="date, creation")
        renglones = {r.movimiento_bancario: r for r in frappe.get_all(
            "Movimiento Estado de Cuenta", filters={"movimiento_bancario": ["in", [m.name for m in movimientos] or [""]]},
            fields=["movimiento_bancario", "descripcion", "concepto", "contraparte"])}
        filas = []
        for m in movimientos:
            e = conciliacion.estado_del_movimiento(m.name)
            if self.f.get("solo_pendientes") and e.estado == conciliacion.ESTADO_CONCILIADO:
                self._sumar(m, e)
                continue
            r = renglones.get(m.name)
            descripcion = " · ".join(filter(None, [r.contraparte, r.concepto or r.descripcion])) if r else (
                " · ".join(filter(None, [m.bank_party_name, (m.description or "")[:120]])))
            filas.append({"descripcion": descripcion, "fecha": m.date, "tipo": _(m.transaction_type or ""),
                          "abono": flt(m.deposit) or None, "cargo": flt(m.withdrawal) or None, "estado": _(e.estado),
                          "estado_clave": e.estado, "documentos": e.documentos, "ordenes": e.ordenes,
                          "sugerencia": e.sugerencia, "movimiento": m.name})
            self._sumar(m, e)
        if not movimientos:
            filas.append({"descripcion": _("No hay movimientos del banco en el periodo. Carga el Estado de Cuenta Bancario.")})
        return filas

    def _sumar(self, m, e):
        t = self.totales
        t.abonos += flt(m.deposit)
        t.cargos += flt(m.withdrawal)
        pendiente = flt(m.unallocated_amount)
        if flt(m.deposit):
            t.abonos_pendientes += pendiente
            t.abonos_conciliados += flt(m.deposit) - pendiente
        else:
            t.cargos_pendientes += pendiente

    def en_transito(self):
        filas = []
        cobros = frappe.get_all("Payment Entry", filters={
            "docstatus": 1, "company": self.company, "payment_type": "Receive", "paid_to": self.cuenta,
            "clearance_date": ["is", "not set"], "posting_date": ["<=", self.f.hasta]},
            fields=["name", "posting_date", "party_name", "mode_of_payment", "received_amount", "reference_no"],
            order_by="posting_date")
        for c in cobros:
            filas.append({"descripcion": f"{c.name} · {c.party_name} · {c.mode_of_payment or ''} {c.reference_no or ''}".strip(),
                          "fecha": c.posting_date, "tipo": _("Cobro"), "abono": flt(c.received_amount),
                          "estado": _("En tránsito"), "ordenes": ", ".join(conciliacion.ordenes_del_pago(c.name))})
            self.totales.transito += flt(c.received_amount)
        depositos = frappe.get_all(conciliacion.DOCTYPE_DEPOSITO, filters={
            "docstatus": 1, "company": self.company, "cuenta_banco": self.cuenta,
            "fecha_conciliacion": ["is", "not set"], "fecha": ["<=", self.f.hasta]},
            fields=["name", "fecha", "tipo", "referencia", "monto_depositado"], order_by="fecha")
        for d in depositos:
            filas.append({"descripcion": f"{d.name} · {_('Depósito')} {_(d.tipo)} {d.referencia or ''}".strip(),
                          "fecha": d.fecha, "tipo": _(d.tipo), "abono": flt(d.monto_depositado), "estado": _("En tránsito")})
            self.totales.depositos_transito += flt(d.monto_depositado)
        if not filas:
            filas.append({"descripcion": _("Todo lo registrado en la cuenta ya aparece en el banco.")})
        return filas

    def resumen(self):
        from erpnext.accounts.utils import get_balance_on

        t = self.totales
        libros = flt(get_balance_on(self.cuenta, self.f.hasta, company=self.company))
        estado = frappe.db.get_value(conciliacion.DOCTYPE_ESTADO, {
            "cuenta_bancaria": self.f.cuenta_bancaria, "hasta": self.f.hasta}, "saldo_final")
        tarjeta = lambda label, valor, indicador="Blue": {"label": _(label), "value": flt(valor, 2),
                                                          "datatype": "Currency", "indicator": indicador}
        tarjetas = [
            tarjeta("Abonos del banco", t.abonos),
            tarjeta("Abonos conciliados", t.abonos_conciliados, "Green"),
            tarjeta("Abonos sin conciliar", t.abonos_pendientes, "Red" if t.abonos_pendientes else "Green"),
            tarjeta("Cargos sin conciliar", t.cargos_pendientes, "Orange" if t.cargos_pendientes else "Green"),
            tarjeta("Cobros y depósitos en tránsito", t.transito + t.depositos_transito,
                    "Orange" if t.transito + t.depositos_transito else "Green"),
            tarjeta("Saldo en libros", libros),
        ]
        if estado is not None:
            tarjetas.append(tarjeta("Saldo según el banco", estado))
            tarjetas.append(tarjeta("Diferencia banco - libros", flt(estado) - libros,
                                    "Green" if abs(flt(estado) - libros) < 0.01 else "Red"))
        return tarjetas
