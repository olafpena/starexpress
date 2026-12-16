"""
Fase 1: la Orden Taller usa los documentos estándar de ERPNext.

    Cotización (Quotation) -> Orden de venta (Sales Order) -> Factura (Sales Invoice)
    Anticipos y cobros: Payment Entry contra la orden de venta o la factura.

Quién paga según el tipo de flujo:

    Particular  -> cliente
    Agencia     -> cliente (la agencia; el dueño del vehículo está en el Vehículo)
    Aseguradora -> aseguradora (conceptos menos el deducible) y cliente (deducible)

Todos los documentos llevan el campo `orden_taller`. Al enviarlos, cancelarlos o
borrarlos (y al enviar o cancelar un pago) se recalculan los montos de la orden.

Factura de varias órdenes (agencias): `facturar_ordenes` junta en una sola factura
las órdenes de venta de varias órdenes del mismo cliente. Cada renglón de la factura
lleva su `orden_taller`; el encabezado queda vacío y `ordenes_taller` lista las
órdenes. A cada orden le toca la parte de la factura de sus renglones (importe neto),
y los pagos de la factura se reparten en la misma proporción.

Estado de cobro de la orden (`estado_cobro`), con `por_cobrar` = total - cobrado de
todas sus órdenes de venta y facturas (aseguradora y cliente):

    Sin venta   aún no tiene orden de venta ni factura enviadas
    C X C       tiene saldo por cobrar (con o sin anticipos)
    Cobrado     todo pagado

Pagos: `fecha_deposito` en el Payment Entry (se puede capturar después de enviarlo);
si está vacía cuenta la fecha de conciliación bancaria o, si no, la del pago.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from taller.erp.configuracion_empresa import ARTICULO_DEDUCIBLE, GRUPOS_COBRANZA, almacen_predeterminado

DOCTYPE = "Orden Taller"
CAMPO_ORDEN = "orden_taller"
CAMPO_ORDENES = "ordenes_taller"
CAMPO_DEPOSITO = "fecha_deposito"
CAMPO_NOTA_PAGO = "nota_cobro"
CAMPO_GRUPO_COBRANZA = "grupo_cobranza"
ASEGURADORA = "Aseguradora"

CFDI_SIN_TIMBRAR = "Sin timbrar"  # estado inicial en cfdi_mx
COBRO_SIN_VENTA, COBRO_CXC, COBRO_COBRADO = "Sin venta", "C X C", "Cobrado"

# (orden de venta, factura) de cada pagador de la orden
PAGADORES = [("orden_venta", "factura_venta"), ("orden_venta_deducible", "factura_deducible")]

CAMPOS_PERSONALIZADOS = {
    "Quotation": [{"fieldname": CAMPO_ORDEN, "label": "Orden Taller", "fieldtype": "Link",
                   "options": DOCTYPE, "insert_after": "party_name", "read_only": 1,
                   "in_standard_filter": 1}],
    "Sales Order": [{"fieldname": CAMPO_ORDEN, "label": "Orden Taller", "fieldtype": "Link",
                     "options": DOCTYPE, "insert_after": "customer", "read_only": 1,
                     "in_standard_filter": 1}],
    "Sales Invoice": [{"fieldname": CAMPO_ORDEN, "label": "Orden Taller", "fieldtype": "Link",
                       "options": DOCTYPE, "insert_after": "customer", "read_only": 1,
                       "in_standard_filter": 1},
                      {"fieldname": CAMPO_ORDENES, "label": "Órdenes de taller", "fieldtype": "Small Text",
                       "insert_after": CAMPO_ORDEN, "read_only": 1, "no_copy": 1,
                       "description": "Órdenes que cubre la factura (cada renglón lleva la suya)."}],
    "Sales Invoice Item": [{"fieldname": CAMPO_ORDEN, "label": "Orden Taller", "fieldtype": "Link",
                            "options": DOCTYPE, "insert_after": "sales_order", "read_only": 1}],
    "Payment Entry": [{"fieldname": CAMPO_DEPOSITO, "label": "Fecha de depósito", "fieldtype": "Date",
                       "insert_after": "reference_date", "allow_on_submit": 1, "no_copy": 1,
                       "in_standard_filter": 1,
                       "description": "Cuándo llegó el dinero al banco. Se puede capturar con el pago ya enviado."},
                      {"fieldname": CAMPO_NOTA_PAGO, "label": "Nota del cobro", "fieldtype": "Small Text",
                       "insert_after": CAMPO_DEPOSITO, "allow_on_submit": 1, "no_copy": 1,
                       "description": "Aparece en el reporte de cobranza (p. ej. \"Anticipo faros\")."},
                      {"fieldname": "deposito_bancario", "label": "Depósito bancario", "fieldtype": "Link",
                       "options": "Deposito Bancario", "insert_after": CAMPO_NOTA_PAGO, "read_only": 1,
                       "allow_on_submit": 1, "no_copy": 1,
                       "description": "Depósito que pasó este cobro (tarjeta o efectivo) al banco."},
                      {"fieldname": "deposito_por_conciliacion", "label": "Fecha de depósito por conciliación",
                       "fieldtype": "Check", "insert_after": "deposito_bancario", "read_only": 1, "hidden": 1,
                       "allow_on_submit": 1, "no_copy": 1}],
    "Mode of Payment": [{"fieldname": CAMPO_GRUPO_COBRANZA, "label": "Grupo en el reporte de cobranza",
                         "fieldtype": "Select", "options": "\n" + "\n".join(GRUPOS_COBRANZA),
                         "insert_after": "type", "in_list_view": 1,
                         "description": "Cómo suma esta forma de pago en el resumen del reporte de cobranza."}],
}


def crear_campos_personalizados():
    from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

    create_custom_fields(CAMPOS_PERSONALIZADOS, update=True)


def crear_propiedades():
    """Los Link a Employee (como el Empleado de los pasos) muestran el nombre y apellido en vez del ID."""
    from frappe.custom.doctype.property_setter.property_setter import make_property_setter

    make_property_setter("Employee", None, "show_title_field_in_link", 1, "Check", for_doctype=True,
                         validate_fields_for_doctype=False)


# ==========================================================================
# Datos de la orden
# ==========================================================================
def pagador(doc):
    return doc.aseguradora if doc.tipo_flujo == ASEGURADORA else doc.cliente


def etiqueta_pagador(doc):
    return "Aseguradora" if doc.tipo_flujo == ASEGURADORA else "Cliente"


def plantilla_impuestos(company):
    return frappe.db.get_value("Sales Taxes and Charges Template",
                               {"company": company, "is_default": 1, "disabled": 0})


def tasa_impuestos(company):
    plantilla = plantilla_impuestos(company)
    if not plantilla:
        return 0
    tasas = frappe.get_all("Sales Taxes and Charges", pluck="rate", filters={
        "parent": plantilla, "parenttype": "Sales Taxes and Charges Template",
        "charge_type": "On Net Total"})
    return sum(flt(t) for t in tasas) / 100


def deducible_neto(doc):
    """El deducible se captura con IVA; las órdenes de venta lo usan sin IVA."""
    return flt(flt(doc.deducible) / (1 + tasa_impuestos(doc.company)), 2)


def calcular_conceptos(doc):
    for c in doc.conceptos:
        if not flt(c.rate) and c.item_code:
            c.rate = precio_articulo(c.item_code)
        c.amount = flt(c.qty) * flt(c.rate)
    doc.subtotal = sum(flt(c.amount) for c in doc.conceptos)


@frappe.whitelist()
def precio_articulo(item_code):
    lista = frappe.db.get_single_value("Selling Settings", "selling_price_list")
    return flt(frappe.db.get_value("Item Price", {"item_code": item_code, "price_list": lista,
                                                  "selling": 1}, "price_list_rate"))


def _enviado(doctype, nombre, campos):
    if not nombre:
        return None
    datos = frappe.db.get_value(doctype, nombre, ["docstatus"] + campos, as_dict=True)
    return datos if datos and datos.docstatus == 1 else None


def _vigente(doctype, nombre):
    """Existe y no está cancelado (borrador o enviado)."""
    return bool(nombre) and frappe.db.get_value(doctype, nombre, "docstatus") in (0, 1)


def calcular_montos(doc):
    """Montos de la orden a partir de sus órdenes de venta, facturas y pagos enviados.

    saldo_pendiente es lo que debe quien paga en el paso Cobro: el cliente (que en
    Agencia es la agencia), o el deducible en Aseguradora. Mientras su orden de venta no esté
    enviada, el saldo es el importe esperado.
    """
    total = pagado = ingresos = 0
    saldos, facturas = {}, []
    for campo_so, campo_si in PAGADORES:
        so = _enviado("Sales Order", doc.get(campo_so), ["grand_total", "advance_paid"])
        si = _enviado("Sales Invoice", doc.get(campo_si),
                      ["grand_total", "outstanding_amount", "posting_date", "base_net_total"])
        if si:
            # En una factura de varias órdenes, solo la parte de esta orden
            parte = proporcion_de_la_orden(doc.get(campo_si), doc.name)
            facturas.append((doc.get(campo_si), si.posting_date))
            ingresos += flt(si.base_net_total) * parte
            total += flt(si.grand_total) * parte
            pagado += (flt(si.grand_total) - flt(si.outstanding_amount)) * parte
            saldos[campo_so] = flt(si.outstanding_amount) * parte
        elif so:
            total += flt(so.grand_total)
            pagado += flt(so.advance_paid)
            saldos[campo_so] = flt(so.grand_total) - flt(so.advance_paid)

    if doc.tipo_flujo == ASEGURADORA:
        saldo = saldos.get("orden_venta_deducible", flt(doc.deducible))
    else:
        esperado = flt(doc.subtotal) * (1 + tasa_impuestos(doc.company))
        saldo = saldos.get("orden_venta", esperado)

    doc.monto_total = flt(total, 2)
    doc.monto_pagado = flt(pagado, 2)
    doc.ingresos = flt(ingresos, 2)
    doc.saldo_pendiente = flt(saldo, 2)
    doc.por_cobrar = max(flt(total - pagado, 2), 0)
    if not doc.monto_total:
        doc.estado_cobro = COBRO_SIN_VENTA
    elif doc.por_cobrar >= 0.01:
        doc.estado_cobro = COBRO_CXC
    else:
        doc.estado_cobro = COBRO_COBRADO

    requeridas = [campo_si for campo_so, campo_si in PAGADORES if _vigente("Sales Order", doc.get(campo_so))]
    doc.facturado = int(bool(requeridas) and all(
        _enviado("Sales Invoice", doc.get(c), []) for c in requeridas))
    doc.folio_factura = ", ".join(nombre for nombre, _fecha in facturas) or None
    doc.fecha_factura = max(fecha for _nombre, fecha in facturas) if facturas else None
    if _enviado("Sales Order", doc.orden_venta, []):
        doc.presupuesto_aprobado = 1


def proporcion_de_la_orden(factura, orden):
    """Parte de la factura que le toca a la orden: el importe neto de sus renglones entre el
    de toda la factura. 1 si la factura es solo de esa orden (o sus renglones no dicen de cuál)."""
    renglones = frappe.get_all("Sales Invoice Item", filters={"parent": factura, "parenttype": "Sales Invoice"},
                               fields=[CAMPO_ORDEN, "net_amount"])
    if not any(r.get(CAMPO_ORDEN) and r.get(CAMPO_ORDEN) != orden for r in renglones):
        return 1
    neto = sum(flt(r.net_amount) for r in renglones)
    if not neto:
        return 0
    return sum(flt(r.net_amount) for r in renglones if r.get(CAMPO_ORDEN) == orden) / neto


CAMPOS_MONTOS = ["monto_total", "monto_pagado", "saldo_pendiente", "facturado", "por_cobrar",
                 "estado_cobro", "folio_factura", "fecha_factura", "presupuesto_aprobado", "ingresos"]


# Factura de la orden -> campos de la orden con su CFDI (estado, folio fiscal)
CAMPOS_CFDI = {
    "factura_venta": ("estado_cfdi", "uuid_cfdi"),
    "factura_deducible": ("estado_cfdi_deducible", "uuid_cfdi_deducible"),
}


def calcular_cfdi(doc):
    """Estado del CFDI y UUID de las facturas de la orden. Los campos de la factura son de la
    app cfdi_mx (estado_cfdi, uuid_cfdi); sin ella quedan vacíos, igual que sin factura enviada.
    Una factura cancelada solo se muestra si llegó a timbrarse."""
    con_cfdi = frappe.get_meta("Sales Invoice").has_field("uuid_cfdi")
    for campo_si, (campo_estado, campo_uuid) in CAMPOS_CFDI.items():
        si = None
        if con_cfdi and doc.get(campo_si):
            si = frappe.db.get_value("Sales Invoice", doc.get(campo_si), ["docstatus", "estado_cfdi", "uuid_cfdi"],
                                     as_dict=True)
        visible = si and (si.docstatus == 1 or (si.docstatus == 2 and si.uuid_cfdi))
        doc.update({campo_estado: (si.estado_cfdi or CFDI_SIN_TIMBRAR) if visible else None,
                    campo_uuid: si.uuid_cfdi if visible else None})


def _ligar_factura(doc, campo, factura):
    """Liga a la orden una factura nueva (borrador); quita el CFDI de la cancelada que reemplaza."""
    doc.db_set({campo: factura, **dict.fromkeys(CAMPOS_CFDI[campo])})


def al_cambiar_cfdi(doc, method=None):
    """on_change de Sales Invoice: cfdi_mx timbra y cancela con db_set en la factura ya enviada,
    que no pasa por on_update_after_submit."""
    if frappe.flags.taller_limpieza or not doc.docstatus:
        return
    campos = [c for par in CAMPOS_CFDI.values() for c in par]
    for nombre in ordenes_del_documento(doc):
        orden = frappe.db.get_value(DOCTYPE, nombre, [*CAMPOS_CFDI, *campos], as_dict=True)
        if not orden:
            continue
        antes = {c: orden.get(c) for c in campos}
        calcular_cfdi(orden)
        cambios = {c: orden.get(c) for c in campos if orden.get(c) != antes[c]}
        if cambios:
            frappe.db.set_value(DOCTYPE, nombre, cambios, update_modified=False)


def actualizar_orden(nombre):
    from taller.erp.costeo import CAMPOS_COSTEO, calcular_costeo

    doc = frappe.get_doc(DOCTYPE, nombre)
    calcular_montos(doc)
    calcular_costeo(doc)
    calcular_cfdi(doc)
    cambios = {c: doc.get(c) for c in CAMPOS_MONTOS + CAMPOS_COSTEO + [c for par in CAMPOS_CFDI.values() for c in par]}
    doc.db_set(cambios, update_modified=False)


# ==========================================================================
# Acciones desde el formulario de la orden
# ==========================================================================
def _orden(nombre):
    doc = frappe.get_doc(DOCTYPE, nombre)
    doc.check_permission("write")
    if not doc.company:
        frappe.throw(_("La orden no tiene compañía."))
    return doc


def _requerir(valor, campo):
    if not valor:
        frappe.throw(_("Captura {0} en la orden.").format(_(campo)))
    return valor


def _agregar_conceptos(destino, doc, entrega=None):
    if not doc.conceptos:
        frappe.throw(_("Agrega al menos un concepto a la orden."))
    almacen = almacen_predeterminado(doc.company)
    for c in doc.conceptos:
        fila = {"item_code": c.item_code, "qty": c.qty, "rate": c.rate}
        if c.get("descripcion"):
            fila["description"] = c.descripcion
        if entrega:
            fila["delivery_date"] = entrega
            if frappe.get_cached_value("Item", c.item_code, "is_stock_item"):
                fila["warehouse"] = almacen
        destino.append("items", fila)


def _agregar_impuestos(destino, company):
    plantilla = plantilla_impuestos(company)
    if plantilla:
        destino.taxes_and_charges = plantilla
        destino.set("taxes", [])
        destino.append_taxes_from_master()


def _fecha_entrega(doc):
    fecha = getdate(doc.fecha_entrega) if doc.fecha_entrega else None
    return max(fecha, getdate(nowdate())) if fecha else getdate(nowdate())


@frappe.whitelist()
def crear_cotizacion(orden):
    doc = _orden(orden)
    if _vigente("Quotation", doc.cotizacion):
        frappe.throw(_("La orden ya tiene la cotización {0}.").format(doc.cotizacion))
    cliente = _requerir(pagador(doc), etiqueta_pagador(doc))

    q = frappe.new_doc("Quotation")
    q.quotation_to = "Customer"
    q.party_name = cliente
    q.company = doc.company
    q.transaction_date = nowdate()
    q.set(CAMPO_ORDEN, doc.name)
    q.project = doc.proyecto
    _agregar_conceptos(q, doc)
    _agregar_impuestos(q, doc.company)
    q.insert()
    doc.db_set("cotizacion", q.name)
    return [q.name]


@frappe.whitelist()
def crear_ordenes_venta(orden):
    from erpnext.selling.doctype.quotation.quotation import make_sales_order

    doc = _orden(orden)
    entrega = _fecha_entrega(doc)
    creadas = []

    if not _vigente("Sales Order", doc.orden_venta):
        cliente = _requerir(pagador(doc), etiqueta_pagador(doc))
        if _enviado("Quotation", doc.cotizacion, []):
            so = make_sales_order(doc.cotizacion)
            for item in so.items:
                item.delivery_date = entrega
                if frappe.get_cached_value("Item", item.item_code, "is_stock_item"):
                    item.warehouse = almacen_predeterminado(doc.company)
        else:
            so = frappe.new_doc("Sales Order")
            so.customer = cliente
            _agregar_conceptos(so, doc, entrega)
            _agregar_impuestos(so, doc.company)
        so.company = doc.company
        so.transaction_date = nowdate()
        so.delivery_date = entrega
        so.set(CAMPO_ORDEN, doc.name)
        so.project = doc.proyecto
        if doc.tipo_flujo == ASEGURADORA and flt(doc.deducible):
            so.apply_discount_on = "Net Total"
            so.discount_amount = deducible_neto(doc)
        so.insert()
        doc.db_set("orden_venta", so.name)
        creadas.append(so.name)

    if (doc.tipo_flujo == ASEGURADORA and flt(doc.deducible)
            and not _vigente("Sales Order", doc.orden_venta_deducible)):
        so = frappe.new_doc("Sales Order")
        so.customer = _requerir(doc.cliente, "Cliente")
        so.company = doc.company
        so.transaction_date = nowdate()
        so.delivery_date = entrega
        so.set(CAMPO_ORDEN, doc.name)
        so.project = doc.proyecto
        so.append("items", {"item_code": ARTICULO_DEDUCIBLE, "qty": 1,
                            "rate": deducible_neto(doc), "delivery_date": entrega})
        _agregar_impuestos(so, doc.company)
        so.insert()
        doc.db_set("orden_venta_deducible", so.name)
        creadas.append(so.name)

    if not creadas:
        frappe.throw(_("La orden ya tiene sus órdenes de venta."))
    return creadas


@frappe.whitelist()
def crear_facturas(orden):
    from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

    doc = _orden(orden)
    creadas = []
    for campo_so, campo_si in PAGADORES:
        so = doc.get(campo_so)
        if not _vigente("Sales Order", so) or _vigente("Sales Invoice", doc.get(campo_si)):
            continue
        if not _enviado("Sales Order", so, []):
            frappe.throw(_("Envía la orden de venta {0} antes de facturar.").format(so))
        si = make_sales_invoice(so)
        si.set(CAMPO_ORDEN, doc.name)
        si.project = doc.proyecto
        si.allocate_advances_automatically = 1
        if any(frappe.get_cached_value("Item", i.item_code, "is_stock_item") for i in si.items):
            si.update_stock = 1
        si.insert()
        _ligar_factura(doc, campo_si, si.name)
        creadas.append(si.name)

    if not creadas:
        frappe.throw(_("No hay órdenes de venta pendientes de facturar."))
    return creadas


@frappe.whitelist()
def facturar_ordenes(ordenes):
    """Una sola factura (borrador) con las órdenes de venta de varias órdenes del mismo
    cliente, como factura una agencia sus O.S. del periodo. Regresa el nombre de la factura."""
    from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

    nombres = list(dict.fromkeys(frappe.parse_json(ordenes) if isinstance(ordenes, str) else ordenes or []))
    if len(nombres) < 2:
        frappe.throw(_("Elige al menos dos órdenes para facturarlas juntas."))
    docs = [_orden(n) for n in nombres]

    for doc in docs:
        if doc.docstatus == 2:
            frappe.throw(_("La orden {0} está cancelada.").format(doc.name))
        if _vigente("Sales Invoice", doc.factura_venta):
            frappe.throw(_("La orden {0} ya tiene la factura {1}.").format(doc.name, doc.factura_venta))
        if not _enviado("Sales Order", doc.orden_venta, []):
            frappe.throw(_("La orden {0} no tiene su orden de venta enviada.").format(doc.name))
        if flt(frappe.db.get_value("Sales Order", doc.orden_venta, "discount_amount")):
            frappe.throw(_("La orden de venta de {0} tiene descuento (deducible): factúrala sola.").format(doc.name))
    for valores, mensaje in (({d.company for d in docs}, _("Las órdenes deben ser de la misma compañía: {0}.")),
                             ({pagador(d) for d in docs}, _("Las órdenes deben ser del mismo cliente: {0}."))):
        if len(valores) > 1:
            frappe.throw(mensaje.format(", ".join(sorted(filter(None, valores))) or "-"))

    si = None
    for doc in docs:
        si = make_sales_invoice(doc.orden_venta, target_doc=si)
    orden_de = {d.orden_venta: d for d in docs}
    for item in si.items:
        doc = orden_de.get(item.sales_order)
        if doc:
            item.set(CAMPO_ORDEN, doc.name)
            item.project = doc.proyecto
    si.set(CAMPO_ORDEN, None)
    si.project = None
    si.posting_date = nowdate()
    # Los impuestos se vuelven a tomar de la plantilla: cada orden de venta mapeada trae los suyos
    _agregar_impuestos(si, si.company)
    si.allocate_advances_automatically = 1
    if any(frappe.get_cached_value("Item", i.item_code, "is_stock_item") for i in si.items):
        si.update_stock = 1
    si.insert()
    for doc in docs:
        _ligar_factura(doc, "factura_venta", si.name)
    return si.name


@frappe.whitelist()
def crear_pago(orden, deducible=0):
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

    doc = _orden(orden)
    pe = get_payment_entry(*_referencia_de_cobro(doc, deducible))
    pe.project = doc.proyecto
    return pe


@frappe.whitelist()
def crear_pagos_divididos(orden, pagos, deducible=0):
    """Un cobro con varias formas de pago (p. ej. tarjeta $20,000 y efectivo $32,000): un
    Payment Entry enviado por forma de pago, todos contra el mismo documento de la orden.
    `pagos`: [{forma_pago, monto, referencia, fecha_deposito, nota}]."""
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
    from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account

    doc = _orden(orden)
    pagos = frappe.parse_json(pagos) if isinstance(pagos, str) else pagos
    pagos = [p for p in pagos or [] if flt(p.get("monto")) > 0]
    if not pagos:
        frappe.throw(_("Captura al menos un monto."))
    referencia = _referencia_de_cobro(doc, deducible)
    saldo = flt(frappe.db.get_value(*referencia, "outstanding_amount")) if referencia[0] == "Sales Invoice" else (
        flt(frappe.db.get_value(*referencia, "grand_total")) - flt(frappe.db.get_value(*referencia, "advance_paid")))
    total = sum(flt(p.get("monto")) for p in pagos)
    if total - saldo > 0.009:
        frappe.throw(_("Los montos suman {0} y el saldo de {1} es {2}.").format(
            frappe.format(total, {"fieldtype": "Currency"}), referencia[1],
            frappe.format(saldo, {"fieldtype": "Currency"})))

    creados = []
    for p in pagos:
        forma = p.get("forma_pago")
        if not forma:
            frappe.throw(_("Elige la forma de pago de cada monto."))
        cuenta = get_bank_cash_account(forma, doc.company).get("account")
        if not cuenta:
            frappe.throw(_("La forma de pago {0} no tiene cuenta para la compañía {1}.").format(forma, doc.company))
        monto = flt(p.get("monto"))
        pe = get_payment_entry(*referencia, party_amount=monto)
        pe.mode_of_payment = forma
        pe.paid_to = cuenta
        pe.paid_to_account_currency = frappe.get_cached_value("Account", cuenta, "account_currency")
        pe.paid_amount = pe.received_amount = monto
        pe.references[0].allocated_amount = monto
        pe.reference_no = p.get("referencia") or forma
        pe.reference_date = nowdate()
        pe.set(CAMPO_DEPOSITO, p.get("fecha_deposito"))
        pe.set(CAMPO_NOTA_PAGO, p.get("nota"))
        pe.project = doc.proyecto
        pe.insert()
        pe.submit()
        creados.append(pe.name)
    return creados


def _referencia_de_cobro(doc, deducible=0):
    campo_so, campo_si = PAGADORES[1] if int(deducible or 0) else PAGADORES[0]
    if _enviado("Sales Invoice", doc.get(campo_si), []):
        return ("Sales Invoice", doc.get(campo_si))
    if _enviado("Sales Order", doc.get(campo_so), []):
        return ("Sales Order", doc.get(campo_so))
    frappe.throw(_("Envía primero la orden de venta para registrar el pago."))


# ==========================================================================
# Eventos de documentos de ERPNext (hooks.py -> doc_events)
# ==========================================================================
def ordenes_del_documento(doc):
    """Órdenes ligadas al documento: la del encabezado y, en facturas, la de cada renglón."""
    ordenes = [doc.get(CAMPO_ORDEN)]
    if doc.doctype == "Sales Invoice":
        ordenes += [i.get(CAMPO_ORDEN) for i in doc.items]
    return list(dict.fromkeys(filter(None, ordenes)))


def al_cambiar_documento(doc, method=None):
    if frappe.flags.taller_limpieza:  # taller/erp/limpieza.py: la orden también se borra
        return
    for nombre in ordenes_del_documento(doc):
        if not frappe.db.exists(DOCTYPE, nombre):
            continue
        campo = _campo_de_documento(doc, nombre)
        actual = frappe.db.get_value(DOCTYPE, nombre, campo) if campo else None
        if campo and method == "on_trash":
            if actual == doc.name:
                frappe.db.set_value(DOCTYPE, nombre, campo, None, update_modified=False)
        elif campo and actual != doc.name and not _vigente(doc.doctype, actual):
            # Documento hecho a mano desde ERPNext (p. ej. factura desde la orden de venta)
            frappe.db.set_value(DOCTYPE, nombre, campo, doc.name, update_modified=False)
        actualizar_orden(nombre)


def _ordenes_de_renglones(doc):
    """Orden de cada renglón de la factura: la capturada o la de su orden de venta."""
    ordenes = []
    for item in doc.items:
        orden = item.get(CAMPO_ORDEN) or (frappe.db.get_value("Sales Order", item.sales_order, CAMPO_ORDEN)
                                           if item.sales_order else None)
        ordenes.append(orden or doc.get(CAMPO_ORDEN))
    return ordenes


class FacturaTaller:
    """Extiende Sales Invoice (hooks.py -> extend_doctype_class).

    ERPNext exige que el proyecto del encabezado de la factura sea el de cada orden de
    venta. Cada Orden Taller tiene su proyecto, así que en una factura de varias órdenes
    el proyecto va en cada renglón (el de su orden) y esa comparación no aplica."""

    def compare_values(self, ref_doc, fields, doc=None):
        if doc is None and "Sales Order" in ref_doc and len(set(filter(None, _ordenes_de_renglones(self)))) > 1:
            fields = [f for f in fields if f[0] != "project"]
        return super().compare_values(ref_doc, fields, doc)


def preparar_factura(doc, method=None):
    """validate de Sales Invoice: cada renglón con su orden (la de su orden de venta), y el
    encabezado con la orden solo si la factura es de una; `ordenes_taller` las lista todas.
    Así también funciona una factura armada a mano en ERPNext con varias órdenes de venta."""
    for item, orden in zip(doc.items, _ordenes_de_renglones(doc)):
        item.set(CAMPO_ORDEN, orden)
    ordenes = list(dict.fromkeys(i.get(CAMPO_ORDEN) for i in doc.items if i.get(CAMPO_ORDEN)))
    if ordenes:
        doc.set(CAMPO_ORDEN, ordenes[0] if len(ordenes) == 1 else None)
    doc.set(CAMPO_ORDENES, ", ".join(ordenes) or doc.get(CAMPO_ORDEN))


def fecha_de_deposito(pago):
    """Fecha en que el pago llegó al banco: la capturada, la de conciliación o la del pago."""
    return pago.get(CAMPO_DEPOSITO) or pago.get("clearance_date") or pago.get("posting_date")


def validar_fecha_deposito(doc, method=None):
    anterior = doc.get_doc_before_save()
    if anterior and str(anterior.get(CAMPO_DEPOSITO) or "") != str(doc.get(CAMPO_DEPOSITO) or ""):
        # Capturada a mano: la conciliación ya no la sobreescribe (taller/erp/conciliacion.py)
        doc.set("deposito_por_conciliacion", 0)
    if doc.get(CAMPO_DEPOSITO) and getdate(doc.get(CAMPO_DEPOSITO)) < getdate(doc.posting_date):
        frappe.throw(_("La fecha de depósito no puede ser anterior a la del pago ({0}).")
                     .format(frappe.format(doc.posting_date, {"fieldtype": "Date"})))


def al_cambiar_pago(doc, method=None):
    if frappe.flags.taller_limpieza:
        return
    for orden in ordenes_del_pago(doc):
        actualizar_orden(orden)


def ordenes_del_pago(pago):
    """Órdenes que cubre un Payment Entry (doc o nombre): las de sus órdenes de venta y
    facturas, incluidas las de cada renglón de una factura de varias órdenes."""
    doc = frappe.get_doc("Payment Entry", pago) if isinstance(pago, str) else pago
    ordenes = set()
    for ref in doc.references:
        if ref.reference_doctype in ("Sales Order", "Sales Invoice"):
            orden = frappe.db.get_value(ref.reference_doctype, ref.reference_name, CAMPO_ORDEN)
            if orden:
                ordenes.add(orden)
        if ref.reference_doctype == "Sales Invoice":
            # Factura de varias órdenes: el encabezado va vacío
            ordenes.update(frappe.get_all("Sales Invoice Item", pluck=CAMPO_ORDEN, distinct=True, filters={
                "parent": ref.reference_name, "parenttype": "Sales Invoice", CAMPO_ORDEN: ["is", "set"]}))
    return sorted(ordenes)


def _campo_de_documento(doc, orden):
    if doc.doctype == "Quotation":
        return "cotizacion"
    deducible = frappe.db.get_value(DOCTYPE, orden, "orden_venta_deducible")
    if doc.doctype == "Sales Order":
        cliente, tipo = frappe.db.get_value(DOCTYPE, orden, ["cliente", "tipo_flujo"])
        if doc.name == deducible or (tipo == ASEGURADORA and doc.customer == cliente
                                     and any(i.item_code == ARTICULO_DEDUCIBLE for i in doc.items)):
            return "orden_venta_deducible"
        return "orden_venta"
    if doc.doctype == "Sales Invoice":
        if deducible and any(i.sales_order == deducible for i in doc.items):
            return "factura_deducible"
        return "factura_venta"
    return None
