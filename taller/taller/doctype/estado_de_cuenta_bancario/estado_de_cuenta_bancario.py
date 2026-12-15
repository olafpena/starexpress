"""
Estado de cuenta bancario: el PDF del banco convertido en movimientos de ERPNext y cruzado
contra lo que registró el taller (ver taller/erp/conciliacion.py).

    1. Guardar con la cuenta bancaria y el PDF: se leen los movimientos (estado_cuenta_bbva.py)
       y se comprueban contra los totales y saldos del propio estado de cuenta.
    2. "Crear movimientos y conciliar": un Bank Transaction enviado por movimiento (sin
       duplicar si el PDF se sube otra vez) y el cruce automático.
    3. Lo que no se concilió solo queda con su sugerencia; se resuelve desde el renglón
       ("Conciliar") o desde Bank Reconciliation Tool, y el renglón se actualiza solo.
"""

import hashlib

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, now_datetime

from taller.erp import conciliacion
from taller.erp import estado_cuenta_bbva as bbva


class EstadodeCuentaBancario(Document):
    def validate(self):
        self.company = frappe.db.get_value("Bank Account", self.cuenta_bancaria, "company") or self.company
        if not frappe.db.get_value("Bank Account", self.cuenta_bancaria, "account"):
            frappe.throw(_("La cuenta bancaria {0} no tiene cuenta contable (campo Company Account).")
                         .format(self.cuenta_bancaria))
        anterior = self.get_doc_before_save()
        if not self.movimientos or (anterior and anterior.archivo != self.archivo):
            self.leer_archivo()
        self.validar_cuenta()
        self.validar_duplicado()
        self.titulo = "{0} {1} {2}".format(self.banco or "", self.numero_cuenta or "",
                                           formatdate(self.desde, "MMM yyyy") if self.desde else "").strip()

    def leer_archivo(self):
        if any(m.movimiento_bancario for m in self.movimientos):
            frappe.throw(_("Ya se crearon los movimientos bancarios de este estado de cuenta; "
                           "para cambiar el archivo crea otro estado de cuenta."))
        contenido = frappe.get_doc("File", {"file_url": self.archivo}).get_content(encodings=[])  # binario, sin decodificar
        try:
            estado = bbva.leer_estado_de_cuenta(contenido)
        except bbva.ErrorEstadoDeCuenta as e:
            frappe.throw(str(e), title=_("Estado de cuenta"))
        for campo in ("banco", "numero_cuenta", "desde", "hasta", "saldo_inicial", "saldo_final",
                      "total_abonos", "total_cargos", "num_abonos", "num_cargos"):
            self.set(campo, estado.get(campo))
        self.set("movimientos", [])
        repetidos = {}
        for m in estado["movimientos"]:
            self.append("movimientos", {
                "fecha": m["fecha"], "fecha_liquidacion": m["fecha_liquidacion"], "codigo": m["codigo"],
                "tipo": m["tipo"], "descripcion": m["descripcion"][:140], "concepto": (m["concepto"] or "")[:140],
                "contraparte": (m["contraparte"] or "")[:140], "referencia": m["referencia"],
                "numero_os": m["numero_os"], "abono": m["abono"], "cargo": m["cargo"], "saldo": m["saldo"],
                "texto": m["texto"], "estado": conciliacion.ESTADO_PENDIENTE,
                "id_movimiento": _id_movimiento(estado["numero_cuenta"], m, repetidos)})

    def validar_cuenta(self):
        numero = frappe.db.get_value("Bank Account", self.cuenta_bancaria, "bank_account_no")
        if numero and self.numero_cuenta and not (numero.endswith(self.numero_cuenta) or self.numero_cuenta.endswith(numero)):
            frappe.throw(_("El estado de cuenta es de la cuenta {0} y la cuenta bancaria {1} tiene el número {2}.")
                         .format(self.numero_cuenta, self.cuenta_bancaria, numero))

    def validar_duplicado(self):
        otro = frappe.db.get_value(self.doctype, {"cuenta_bancaria": self.cuenta_bancaria, "desde": self.desde,
                                                  "hasta": self.hasta, "name": ["!=", self.name]})
        if otro:
            frappe.throw(_("El estado de cuenta de ese periodo ya está cargado: {0}.").format(otro))

    def on_trash(self):
        conciliados = [m.movimiento_bancario for m in self.movimientos
                       if m.movimiento_bancario and frappe.db.get_value(
                           "Bank Transaction", m.movimiento_bancario, "allocated_amount")]
        if conciliados:
            frappe.throw(_("Hay movimientos ya conciliados ({0}). Deshaz su conciliación antes de borrar.")
                         .format(", ".join(conciliados[:5])))
        for m in self.movimientos:
            if m.movimiento_bancario and frappe.db.get_value("Bank Transaction", m.movimiento_bancario, "docstatus") == 1:
                bt = frappe.get_doc("Bank Transaction", m.movimiento_bancario)
                bt.flags.ignore_links = True
                bt.cancel()

    # ------------------------------------------------------------------
    @frappe.whitelist()
    def procesar(self):
        """Crea los movimientos bancarios que falten y corre el cruce automático."""
        frappe.has_permission("Bank Transaction", "create", throw=True)
        creados = self.crear_movimientos()
        return {"creados": creados, **self.conciliar()}

    def crear_movimientos(self):
        moneda = frappe.get_cached_value("Account", frappe.db.get_value("Bank Account", self.cuenta_bancaria, "account"),
                                         "account_currency")
        creados = 0
        for m in self.movimientos:
            if m.movimiento_bancario and frappe.db.get_value("Bank Transaction", m.movimiento_bancario, "docstatus") == 1:
                continue
            existente = frappe.db.get_value("Bank Transaction", {
                "bank_account": self.cuenta_bancaria, "transaction_id": m.id_movimiento, "docstatus": 1})
            if not existente:
                bt = frappe.get_doc({
                    "doctype": "Bank Transaction", "date": m.fecha, "bank_account": self.cuenta_bancaria,
                    "company": self.company, "currency": moneda, "deposit": flt(m.abono), "withdrawal": flt(m.cargo),
                    "description": m.texto or m.descripcion, "reference_number": m.referencia or m.id_movimiento,
                    "transaction_id": m.id_movimiento, "transaction_type": m.tipo,
                    "bank_party_name": m.contraparte or None})
                bt.insert()
                bt.submit()
                existente = bt.name
                creados += 1
            m.db_set("movimiento_bancario", existente, update_modified=False)
        return creados

    @frappe.whitelist()
    def conciliar(self):
        """Cruce automático de los movimientos sin conciliar y estado de cada renglón."""
        frappe.has_permission("Bank Transaction", "write", throw=True)
        movimientos = [m.movimiento_bancario for m in self.movimientos if m.movimiento_bancario]
        # Primero abonos con O.S. o referencia y los de depósito; al final los que dependen solo del monto
        movimientos.sort(key=lambda n: 0 if self._fila(n).numero_os else 1)
        antes = sum(1 for m in self.movimientos if m.estado == conciliacion.ESTADO_CONCILIADO)
        resultado = conciliacion.conciliar_automaticamente(movimientos)
        for m in self.movimientos:
            e = resultado.get(m.movimiento_bancario)
            if e:
                m.update({"estado": e.estado, "documentos": e.documentos, "ordenes": e.ordenes,
                          "sugerencia": e.sugerencia})
                m.db_update()
        self.ultima_conciliacion = now_datetime()
        self.actualizar_resumen()
        return {"conciliados_ahora": self.conciliados - antes, "conciliados": self.conciliados,
                "con_sugerencia": self.con_sugerencia, "sin_conciliar": self.sin_conciliar}

    def _fila(self, movimiento):
        return next(m for m in self.movimientos if m.movimiento_bancario == movimiento)

    def actualizar_resumen(self):
        filas = frappe.get_all("Movimiento Estado de Cuenta", filters={"parent": self.name, "parenttype": self.doctype},
                               fields=["estado", "abono"])
        cuenta = lambda *estados: sum(1 for f in filas if f.estado in estados)
        valores = {
            "conciliados": cuenta(conciliacion.ESTADO_CONCILIADO),
            "con_sugerencia": cuenta(conciliacion.ESTADO_SUGERIDO, conciliacion.ESTADO_PARCIAL),
            "sin_conciliar": cuenta(conciliacion.ESTADO_PENDIENTE, None, ""),
            "abonos_conciliados": sum(flt(f.abono) for f in filas if f.estado == conciliacion.ESTADO_CONCILIADO),
            "abonos_pendientes": sum(flt(f.abono) for f in filas if f.estado != conciliacion.ESTADO_CONCILIADO),
        }
        if self.get("ultima_conciliacion"):
            valores["ultima_conciliacion"] = self.ultima_conciliacion
        self.update(valores)
        self.db_set(valores, update_modified=False)


def _id_movimiento(numero_cuenta, m, repetidos):
    """Id estable del movimiento (para no duplicarlo si se vuelve a subir el PDF): cuenta,
    fecha, código, importes y texto, más un consecutivo para renglones idénticos."""
    base = "|".join(str(x) for x in (numero_cuenta, m["fecha"], m["codigo"], m["cargo"], m["abono"], m["texto"]))
    repetidos[base] = repetidos.get(base, 0) + 1
    huella = hashlib.sha1(f"{base}|{repetidos[base]}".encode()).hexdigest()[:12]
    return f"BBVA-{m['fecha']:%Y%m%d}-{huella}"
