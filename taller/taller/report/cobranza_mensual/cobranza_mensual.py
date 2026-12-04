"""
Cobranza del mes, con las secciones del reporte de Excel del taller:

    Cobrado en el mes por agencia      pagos de clientes del grupo Agencia, renglón por factura
    Particulares y seguros             pagos del resto de clientes, un renglón por O.S. y fecha
                                       (los pagos divididos se juntan: "Tarjeta $20,000; Efectivo $32,000")
    Pagos anteriores depositados       pagos de meses anteriores con depósito en el periodo (aparte)
    Cuentas por cobrar por agencia     facturas de agencias con saldo
    Estéticas                          facturas del periodo con artículos del grupo Estéticas (sin O.S.):
                                       ingreso generado, no cobro
    Particulares por cobrar            órdenes de clientes que no son agencia con estado C X C
    Resumen                            cobrado por forma de pago y totales por cobrar

Lo cobrado usa la fecha del pago; la fecha de depósito solo separa los pagos de meses
anteriores. Las cuentas por cobrar son los saldos al día de hoy.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, formatdate, getdate

from taller.erp.configuracion_empresa import (
    GRUPO_EFECTIVO,
    GRUPO_ESTETICAS,
    GRUPO_TARJETA,
    GRUPO_TRANSFERENCIA,
    GRUPOS_COBRANZA,
    grupo_de_forma_pago,
)
from taller.erp.documentos import CAMPO_GRUPO_COBRANZA, COBRO_CXC, fecha_de_deposito

AGENCIA = "Agencia"
ESTATUS_CXC = COBRO_CXC


def execute(filters=None):
    filters = frappe._dict(filters or {})
    if not (filters.get("desde") and filters.get("hasta")):
        frappe.throw(_("Elige el periodo (desde y hasta)."))
    filters.desde, filters.hasta = getdate(filters.desde), getdate(filters.hasta)
    filters.company = filters.get("company") or frappe.defaults.get_user_default("Company")
    reporte = Cobranza(filters)
    return columnas(), reporte.filas(), None, None, reporte.resumen_tarjetas()


def columnas():
    def col(fieldname, label, fieldtype="Data", width=120, **kw):
        return {"fieldname": fieldname, "label": _(label), "fieldtype": fieldtype, "width": width, **kw}

    return [
        col("documento", "Documento / concepto", width=360),
        col("os", "O.S.", width=170),
        col("fecha", "Fecha", "Date", 115),
        col("deposito", "Depósito", "Date", 115),
        col("cliente", "Cliente / vehículo", width=230),
        col("importe", "Importe", "Currency", 120),
        col("forma", "Forma de pago", width=200),
        col("observacion", "Observación", width=280),
        col("estatus", "Estatus", width=80),
    ]


def dinero(valor):
    return fmt_money(valor, 2, "MXN")


class Cobranza:
    def __init__(self, filters):
        self.f = filters
        self.grupo_cliente = {}
        self.ordenes = {}
        self._grupos_forma = None
        self.cobrado_por_grupo = defaultdict(float)
        self.totales = {}
        self.por_cobrar_agencia = defaultdict(float)

    # ------------------------------------------------------------------
    # Consultas
    # ------------------------------------------------------------------
    def pagos(self):
        """Pagos recibidos de clientes, enviados: los del periodo y los anteriores que se depositaron en él."""
        if hasattr(self, "_pagos"):
            return self._pagos
        filas = frappe.get_all("Payment Entry", filters={
            "docstatus": 1, "payment_type": "Receive", "party_type": "Customer", "company": self.f.company,
            "posting_date": ["<=", self.f.hasta]},
            fields=["name", "posting_date", "party", "party_name", "paid_amount", "unallocated_amount",
                    "mode_of_payment", "paid_to", "fecha_deposito", "clearance_date", "nota_cobro"],
            order_by="posting_date, name")
        pagos = []
        for p in filas:
            deposito = getdate(fecha_de_deposito(p))
            p.deposito = deposito if (p.fecha_deposito or p.clearance_date) else None
            if getdate(p.posting_date) >= self.f.desde:
                p.anterior = False
            elif p.deposito and self.f.desde <= deposito <= self.f.hasta:
                p.anterior = True
            else:
                continue
            pagos.append(p)
        referencias = defaultdict(list)
        if pagos:
            for r in frappe.get_all("Payment Entry Reference", filters={
                    "parent": ["in", [p.name for p in pagos]], "parenttype": "Payment Entry"},
                    fields=["parent", "reference_doctype", "reference_name", "allocated_amount"], order_by="idx"):
                referencias[r.parent].append(r)
        for p in pagos:
            p.referencias = referencias[p.name]
            p.grupo = self.grupo_forma(p)
        self._pagos = pagos
        return pagos

    def es_agencia(self, cliente):
        if cliente not in self.grupo_cliente:
            self.grupo_cliente[cliente] = frappe.db.get_value("Customer", cliente, "customer_group")
        return self.grupo_cliente[cliente] == AGENCIA

    def grupo_forma(self, pago):
        if self._grupos_forma is None:
            self._grupos_forma = {m.name: m.get(CAMPO_GRUPO_COBRANZA) or grupo_de_forma_pago(m.name, m.type)
                                  for m in frappe.get_all("Mode of Payment", fields=["name", "type", CAMPO_GRUPO_COBRANZA])}
        if pago.mode_of_payment:
            return self._grupos_forma.get(pago.mode_of_payment) or grupo_de_forma_pago(pago.mode_of_payment)
        tipo = frappe.get_cached_value("Account", pago.paid_to, "account_type") if pago.paid_to else None
        return GRUPO_EFECTIVO if tipo == "Cash" else GRUPO_TRANSFERENCIA

    def ordenes_de(self, doctype, nombre):
        """Órdenes de un documento: la del encabezado o, en facturas de varias órdenes, las de sus renglones."""
        if doctype not in ("Sales Order", "Sales Invoice"):
            return []
        encabezado = frappe.db.get_value(doctype, nombre, "orden_taller")
        if encabezado:
            return [encabezado]
        if doctype == "Sales Invoice":
            return list(dict.fromkeys(frappe.get_all("Sales Invoice Item", pluck="orden_taller", order_by="idx",
                                                     filters={"parent": nombre, "orden_taller": ["is", "set"]})))
        return []

    def orden(self, nombre):
        if nombre not in self.ordenes:
            o = frappe.db.get_value("Orden Taller", nombre, ["name", "cliente_nombre", "vehiculo", "placas",
                                                              "orden_venta", "factura_venta", "monto_total"], as_dict=True)
            if o and o.vehiculo:
                marca, modelo = frappe.db.get_value("Vehiculo Taller", o.vehiculo, ["marca", "modelo"]) or ("", "")
                o.vehiculo_texto = " ".join(filter(None, [marca, modelo])) or o.placas or ""
            elif o:
                o.vehiculo_texto = o.placas or ""
            self.ordenes[nombre] = o
        return self.ordenes[nombre]

    def cliente_vehiculo(self, ordenes, cliente):
        o = self.orden(ordenes[0]) if ordenes else None
        if not o:
            return cliente
        return " / ".join(filter(None, [o.cliente_nombre or cliente, o.vehiculo_texto]))

    def es_factura_estetica(self, factura):
        return bool(frappe.db.exists("Sales Invoice Item", {"parent": factura, "item_group": GRUPO_ESTETICAS}))

    # ------------------------------------------------------------------
    # Secciones
    # ------------------------------------------------------------------
    def filas(self):
        filas = []
        filas += self.cobrado_agencias()
        filas += self.cobrado_particulares()
        filas += self.pagos_anteriores()
        filas += self.por_cobrar_agencias()
        filas += self.esteticas()
        filas += self.por_cobrar_particulares()
        filas += self.resumen()
        return filas

    def titulo(self, texto):
        return [{"estilo": "espacio"}, {"documento": texto, "estilo": "titulo"}]

    def subtotal(self, texto, importe):
        return {"documento": texto, "importe": importe, "estilo": "subtotal"}

    def cobrado_agencias(self):
        por_agencia = defaultdict(list)
        for p in self.pagos():
            if not p.anterior and self.es_agencia(p.party):
                por_agencia[(p.party_name or p.party, p.party)].append(p)
        filas = []
        self.totales["agencias"] = 0
        for (nombre, _cliente), pagos in sorted(por_agencia.items()):
            filas += self.titulo(_("{0}: cobrado en el periodo").format(nombre))
            total = 0
            for p in pagos:
                self.cobrado_por_grupo[p.grupo] += flt(p.paid_amount)
                total += flt(p.paid_amount)
                renglones = [(r.reference_name, r.reference_doctype, flt(r.allocated_amount)) for r in p.referencias]
                if flt(p.unallocated_amount):
                    renglones.append((_("Sin aplicar ({0})").format(p.name), None, flt(p.unallocated_amount)))
                for documento, doctype, importe in renglones:
                    ordenes = self.ordenes_de(doctype, documento) if doctype else []
                    observacion = [p.nota_cobro] if p.nota_cobro else []
                    if doctype == "Sales Order":
                        observacion.insert(0, _("Anticipo"))
                    elif doctype == "Sales Invoice" and not ordenes and self.es_factura_estetica(documento):
                        observacion.insert(0, _("Estéticas"))
                    filas.append({"documento": documento, "os": ", ".join(ordenes), "fecha": p.posting_date,
                                  "deposito": p.deposito, "cliente": nombre, "importe": importe,
                                  "forma": p.mode_of_payment or p.grupo, "observacion": "; ".join(observacion)})
            filas.append(self.subtotal(_("Total {0} cobrado").format(nombre), total))
            self.totales["agencias"] += total
        return filas

    def cobrado_particulares(self):
        grupos = {}
        for p in self.pagos():
            if p.anterior or self.es_agencia(p.party):
                continue
            ordenes = []
            for r in p.referencias:
                ordenes += [o for o in self.ordenes_de(r.reference_doctype, r.reference_name) if o not in ordenes]
            clave = (p.posting_date, tuple(ordenes) or (p.party,))
            grupos.setdefault(clave, {"ordenes": ordenes, "pagos": []})["pagos"].append(p)

        filas = self.titulo(_("Particulares y seguros: cobros del periodo"))
        total = 0
        for (fecha, _clave), g in sorted(grupos.items(), key=lambda x: (x[0][0], x[0][1])):
            pagos = g["pagos"]
            importe = sum(flt(p.paid_amount) for p in pagos)
            total += importe
            for p in pagos:
                self.cobrado_por_grupo[p.grupo] += flt(p.paid_amount)
            formas = defaultdict(float)
            for p in pagos:
                formas[p.mode_of_payment or p.grupo] += flt(p.paid_amount)
            forma = (next(iter(formas)) if len(formas) == 1
                     else "; ".join(f"{f} {dinero(m)}" for f, m in formas.items()))
            observacion = []
            if any(r.reference_doctype == "Sales Order" for p in pagos for r in p.referencias):
                observacion.append(_("Anticipo"))
            facturas = sorted({r.reference_name for p in pagos for r in p.referencias
                               if r.reference_doctype == "Sales Invoice"})
            if facturas:
                observacion.append(_("Factura {0}").format(", ".join(facturas)))
            observacion += [p.nota_cobro for p in pagos if p.nota_cobro]
            depositos = {p.deposito for p in pagos if p.deposito}
            filas.append({"documento": ", ".join(p.name for p in pagos), "os": ", ".join(g["ordenes"]),
                          "fecha": fecha, "deposito": max(depositos) if depositos else None,
                          "cliente": self.cliente_vehiculo(g["ordenes"], pagos[0].party_name or pagos[0].party),
                          "importe": importe, "forma": forma, "observacion": "; ".join(observacion)})
        filas.append(self.subtotal(_("Total particulares y seguros"), total))
        self.totales["particulares"] = total
        return filas

    def pagos_anteriores(self):
        filas = self.titulo(_("Pagos de periodos anteriores depositados en este periodo"))
        total = 0
        for p in self.pagos():
            if not p.anterior:
                continue
            ordenes = []
            for r in p.referencias:
                ordenes += [o for o in self.ordenes_de(r.reference_doctype, r.reference_name) if o not in ordenes]
            total += flt(p.paid_amount)
            filas.append({"documento": p.name, "os": ", ".join(ordenes), "fecha": p.posting_date,
                          "deposito": p.deposito, "cliente": p.party_name or p.party, "importe": flt(p.paid_amount),
                          "forma": p.mode_of_payment or p.grupo, "observacion": p.nota_cobro})
        filas.append(self.subtotal(_("Total pagos anteriores (no suman al cobrado del periodo)"), total))
        self.totales["anteriores"] = total
        return filas

    def facturas_con_saldo(self):
        return frappe.get_all("Sales Invoice", filters={
            "docstatus": 1, "company": self.f.company, "outstanding_amount": [">", 0.009],
            "posting_date": ["<=", self.f.hasta]},
            fields=["name", "customer", "customer_name", "posting_date", "grand_total", "outstanding_amount"],
            order_by="posting_date, name")

    def por_cobrar_agencias(self):
        por_agencia = defaultdict(list)
        for si in self.facturas_con_saldo():
            if not self.es_agencia(si.customer):
                continue
            estetica = self.es_factura_estetica(si.name)
            if estetica and self.f.desde <= getdate(si.posting_date) <= self.f.hasta:
                continue  # va en la sección de estéticas del periodo
            si.estetica = estetica
            por_agencia[(si.customer_name or si.customer, si.customer)].append(si)
        filas = []
        for (nombre, _cliente), facturas in sorted(por_agencia.items()):
            filas += self.titulo(_("{0}: cuentas por cobrar").format(nombre))
            total = 0
            for si in facturas:
                total += flt(si.outstanding_amount)
                parcial = flt(si.outstanding_amount) < flt(si.grand_total) - 0.009
                observacion = [_("Estéticas")] if si.estetica else []
                if parcial:
                    observacion.append(_("Factura por {0}, saldo parcial").format(dinero(si.grand_total)))
                filas.append({"documento": si.name, "os": ", ".join(self.ordenes_de("Sales Invoice", si.name)),
                              "fecha": si.posting_date, "cliente": nombre, "importe": flt(si.outstanding_amount),
                              "observacion": "; ".join(observacion), "estatus": ESTATUS_CXC})
            filas.append(self.subtotal(_("Subtotal {0} por cobrar").format(nombre), total))
            self.por_cobrar_agencia[(nombre, _cliente)] += total
        return filas

    def esteticas(self):
        facturas = frappe.get_all("Sales Invoice", filters={
            "docstatus": 1, "company": self.f.company, "posting_date": ["between", [self.f.desde, self.f.hasta]]},
            fields=["name", "customer", "customer_name", "posting_date", "grand_total", "outstanding_amount"],
            order_by="posting_date, name")
        filas = self.titulo(_("Estéticas del periodo (ingreso generado, no cobro)"))
        total = 0
        for si in facturas:
            renglones = frappe.get_all("Sales Invoice Item", filters={"parent": si.name, "item_group": GRUPO_ESTETICAS},
                                       fields=["qty", "item_name", "description"])
            if not renglones:
                continue
            cantidad = sum(flt(r.qty) for r in renglones)
            concepto = (_("{0} estéticas").format(int(cantidad)) if cantidad > 1
                        else frappe.utils.strip_html(renglones[0].description or renglones[0].item_name))
            nombre = si.customer_name or si.customer
            pendiente = flt(si.outstanding_amount) > 0.009
            if pendiente and self.es_agencia(si.customer):
                self.por_cobrar_agencia[(nombre, si.customer)] += flt(si.outstanding_amount)
            total += flt(si.grand_total)
            filas.append({"documento": f"{si.name}: {concepto}", "fecha": si.posting_date, "cliente": nombre,
                          "importe": flt(si.grand_total),
                          "observacion": _("Saldo {0}").format(dinero(si.outstanding_amount)) if pendiente and flt(si.outstanding_amount) < flt(si.grand_total) else "",
                          "estatus": ESTATUS_CXC if pendiente else _("Cobrado")})
        filas.append(self.subtotal(_("Subtotal estéticas"), total))
        self.totales["esteticas"] = total
        return filas

    def por_cobrar_particulares(self):
        ordenes = frappe.get_all("Orden Taller", filters={
            "company": self.f.company, "docstatus": ["<", 2], "estado_cobro": COBRO_CXC,
            "tipo_flujo": ["!=", AGENCIA], "fecha_ingreso": ["<=", f"{self.f.hasta} 23:59:59"]},
            fields=["name", "cliente", "cliente_nombre", "por_cobrar", "monto_total", "monto_pagado",
                    "nota_cobranza", "orden_venta", "factura_venta", "orden_venta_deducible", "factura_deducible",
                    "fecha_ingreso"],
            order_by="fecha_ingreso, name")
        filas = self.titulo(_("Particulares y seguros: cuentas por cobrar"))
        total = 0
        for o in ordenes:
            total += flt(o.por_cobrar)
            observacion = []
            pagos = self.pagos_de_orden(o)
            if pagos:
                observacion.append(_("Pagos: {0}").format(", ".join(
                    f"{dinero(p.allocated_amount)} ({formatdate(p.posting_date, 'dd/MM')})" for p in pagos)))
                observacion.append(_("Total orden {0}").format(dinero(o.monto_total)))
            else:
                observacion.append(_("Sin pago registrado"))
            if o.nota_cobranza:
                observacion.append(o.nota_cobranza)
            filas.append({"documento": o.factura_venta or o.orden_venta, "os": o.name,
                          "fecha": getdate(o.fecha_ingreso) if o.fecha_ingreso else None,
                          "cliente": self.cliente_vehiculo([o.name], o.cliente_nombre or o.cliente),
                          "importe": flt(o.por_cobrar), "observacion": "; ".join(observacion), "estatus": ESTATUS_CXC})
        filas.append(self.subtotal(_("Total particulares y seguros por cobrar"), total))
        self.totales["particulares_cxc"] = total
        return filas

    def pagos_de_orden(self, o):
        documentos = [d for d in (o.orden_venta, o.factura_venta, o.orden_venta_deducible, o.factura_deducible) if d]
        if not documentos:
            return []
        return frappe.db.sql("""
            select pe.posting_date, sum(r.allocated_amount) as allocated_amount
            from `tabPayment Entry Reference` r join `tabPayment Entry` pe on pe.name = r.parent
            where pe.docstatus = 1 and r.reference_name in %(docs)s
            group by pe.name, pe.posting_date order by pe.posting_date, pe.name""", {"docs": documentos}, as_dict=True)

    # ------------------------------------------------------------------
    # Resumen
    # ------------------------------------------------------------------
    def valores_resumen(self):
        cobrado = self.totales.get("agencias", 0) + self.totales.get("particulares", 0)
        por_cobrar_agencias = sum(self.por_cobrar_agencia.values())
        return {
            "anteriores": self.totales.get("anteriores", 0),
            "cobrado": cobrado,
            "por_grupo": {g: self.cobrado_por_grupo.get(g, 0) for g in GRUPOS_COBRANZA},
            "por_agencia": dict(sorted(self.por_cobrar_agencia.items())),
            "particulares": self.totales.get("particulares_cxc", 0),
            "por_cobrar": por_cobrar_agencias + self.totales.get("particulares_cxc", 0),
        }

    def resumen(self):
        v = self.valores_resumen()
        filas = self.titulo(_("Resumen general"))
        renglon = lambda texto, importe: {"documento": texto, "importe": importe, "estilo": "resumen"}
        filas.append(renglon(_("Pagos de periodos anteriores (separados)"), v["anteriores"]))
        filas.append(renglon(_("Total bruto cobrado del periodo"), v["cobrado"]))
        etiquetas = {GRUPO_TARJETA: _("Cobrado en tarjeta"), GRUPO_EFECTIVO: _("Cobrado en efectivo"),
                     GRUPO_TRANSFERENCIA: _("Cobrado por transferencia y cheque")}
        for grupo in (GRUPO_TARJETA, GRUPO_EFECTIVO, GRUPO_TRANSFERENCIA):
            filas.append(renglon(etiquetas[grupo], v["por_grupo"][grupo]))
        for (nombre, _cliente), importe in v["por_agencia"].items():
            filas.append(renglon(_("Total por cobrar {0} (incluye estéticas)").format(nombre), importe))
        filas.append(renglon(_("Total por cobrar particulares y seguros"), v["particulares"]))
        filas.append(renglon(_("Total general por cobrar"), v["por_cobrar"]))
        filas.append({"estilo": "espacio", "documento": _("Importes con IVA. Las estéticas son ingreso generado en el periodo, no cobro. "
                                     "Los pagos de periodos anteriores van aparte. Las cuentas por cobrar son saldos al día de hoy.")})
        return filas

    def resumen_tarjetas(self):
        v = self.valores_resumen()
        tarjeta = lambda label, valor, color="Blue": {"label": label, "value": valor, "datatype": "Currency",
                                                      "indicator": color}
        return [
            tarjeta(_("Cobrado del periodo"), v["cobrado"], "Green"),
            tarjeta(_("Tarjeta"), v["por_grupo"][GRUPO_TARJETA]),
            tarjeta(_("Efectivo"), v["por_grupo"][GRUPO_EFECTIVO]),
            tarjeta(_("Transferencia y cheque"), v["por_grupo"][GRUPO_TRANSFERENCIA]),
            tarjeta(_("Total por cobrar"), v["por_cobrar"], "Orange"),
        ]
