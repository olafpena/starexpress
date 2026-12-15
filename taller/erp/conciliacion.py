"""
Conciliación bancaria del taller.

Cómo llega cada cobro al banco (cuentas de las formas de pago, configuracion_empresa):

    Transferencia, cheque   directo a Banco: el Payment Entry se concilia contra el estado de cuenta
    Tarjetas                a "Tarjetas por depositar"; la terminal deposita después, junto y sin la
                            comisión -> Deposito Bancario (tipo Tarjetas) pasa el neto al banco
    Efectivo                a Caja -> Deposito Bancario (tipo Efectivo) cuando se lleva al banco

En el banco se concilian con Bank Reconciliation Tool de ERPNext los Payment Entry directos
y los asientos de los depósitos. Al conciliar, ERPNext pone la fecha de conciliación
(clearance_date); `al_cambiar_movimiento_bancario` la copia a la fecha de depósito del
cobro (o de los cobros del depósito), y la quita si se deshace la conciliación.
"""

import re
from itertools import combinations

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, flt, getdate

from taller.erp import estado_cuenta_bbva as bbva
from taller.erp.documentos import CAMPO_DEPOSITO, ordenes_del_pago, tasa_impuestos

DOCTYPE_DEPOSITO = "Deposito Bancario"
TIPO_TARJETAS, TIPO_EFECTIVO = "Tarjetas", "Efectivo"
CAMPO_DEPOSITO_BANCARIO = "deposito_bancario"
CAMPO_POR_CONCILIACION = "deposito_por_conciliacion"


def tasa_iva(company):
    return tasa_impuestos(company) or 0.16


def _configuracion():
    return frappe.get_cached_doc("Configuracion Taller")


def _cuenta_de_forma(forma, company):
    from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account

    if not frappe.db.exists("Mode of Payment", forma):
        return None
    try:
        return get_bank_cash_account(forma, company).get("account")
    except frappe.ValidationError:
        frappe.clear_last_message()
        return None


def cuentas_por_omision(doc):
    """Cuentas del depósito que falten: la de origen según el tipo, el banco y las de la comisión."""
    conf = _configuracion()
    misma = conf.company == doc.company
    if not doc.cuenta_origen:
        if doc.tipo == TIPO_EFECTIVO:
            doc.cuenta_origen = (misma and conf.cuenta_caja) or _cuenta_de_forma("Cash", doc.company)
        else:
            doc.cuenta_origen = (misma and conf.cuenta_tarjetas) or _cuenta_de_forma("Credit Card", doc.company)
    if not doc.cuenta_banco:
        doc.cuenta_banco = (misma and conf.cuenta_banco) or frappe.get_cached_value(
            "Company", doc.company, "default_bank_account")
    if misma:
        doc.cuenta_comisiones = doc.cuenta_comisiones or conf.cuenta_comisiones
        doc.cuenta_iva = doc.cuenta_iva or conf.cuenta_iva_acreditable


@frappe.whitelist()
def cobros_pendientes(company, cuenta_origen, hasta):
    """Cobros que entraron a la cuenta de origen y todavía no están en un depósito."""
    frappe.has_permission(DOCTYPE_DEPOSITO, "create", throw=True)
    return frappe.get_all("Payment Entry", filters={
        "docstatus": 1, "payment_type": "Receive", "company": company, "paid_to": cuenta_origen,
        "posting_date": ["<=", hasta], CAMPO_DEPOSITO_BANCARIO: ["is", "not set"]},
        fields=["name as pago", "posting_date as fecha", "mode_of_payment as forma_pago",
                "party_name as cliente", "reference_no as referencia", "paid_amount as monto"],
        order_by="posting_date, name")


@frappe.whitelist()
def cuentas_del_deposito(company, tipo):
    doc = frappe._dict(company=company, tipo=tipo)
    cuentas_por_omision(doc)
    return doc


# ==========================================================================
# Deposito Bancario: asiento y fechas de depósito de sus cobros
# ==========================================================================
def registrar_deposito(doc):
    je = frappe.new_doc("Journal Entry")
    je.voucher_type = "Bank Entry"
    je.company = doc.company
    je.posting_date = doc.fecha
    je.cheque_no = doc.referencia or doc.name
    je.cheque_date = doc.fecha
    je.user_remark = _("Depósito {0} ({1}): {2} cobro(s)").format(doc.name, _(doc.tipo), len(doc.pagos))
    je.append("accounts", {"account": doc.cuenta_banco, "debit_in_account_currency": flt(doc.monto_depositado)})
    if flt(doc.comision_neta):
        je.append("accounts", {"account": doc.cuenta_comisiones, "debit_in_account_currency": flt(doc.comision_neta),
                               "cost_center": frappe.get_cached_value("Company", doc.company, "cost_center")})
    if flt(doc.iva_comision):
        je.append("accounts", {"account": doc.cuenta_iva, "debit_in_account_currency": flt(doc.iva_comision)})
    je.append("accounts", {"account": doc.cuenta_origen, "credit_in_account_currency": flt(doc.total_pagos)})
    je.flags.ignore_permissions = True
    je.insert()
    je.submit()
    doc.db_set("journal_entry", je.name)
    for fila in doc.pagos:
        frappe.db.set_value("Payment Entry", fila.pago, {
            CAMPO_DEPOSITO: doc.fecha, CAMPO_DEPOSITO_BANCARIO: doc.name, CAMPO_POR_CONCILIACION: 0})


def deshacer_deposito(doc):
    if doc.journal_entry and frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus") == 1:
        if frappe.db.get_value("Journal Entry", doc.journal_entry, "clearance_date"):
            frappe.throw(_("El asiento {0} ya está conciliado con el banco: deshaz primero la conciliación.")
                         .format(doc.journal_entry))
        je = frappe.get_doc("Journal Entry", doc.journal_entry)
        je.flags.ignore_permissions = True
        je.cancel()
    for fila in doc.pagos:
        if frappe.db.get_value("Payment Entry", fila.pago, CAMPO_DEPOSITO_BANCARIO) == doc.name:
            frappe.db.set_value("Payment Entry", fila.pago, {
                CAMPO_DEPOSITO: None, CAMPO_DEPOSITO_BANCARIO: None, CAMPO_POR_CONCILIACION: 0})


# ==========================================================================
# Bank Transaction (hooks.py -> doc_events): fecha de depósito al conciliar
# ==========================================================================
def al_cambiar_movimiento_bancario(doc, method=None):
    vouchers = {(r.payment_document, r.payment_entry) for r in doc.payment_entries}
    anterior = doc.get_doc_before_save()
    if anterior:  # los que se quitaron al deshacer la conciliación
        vouchers |= {(r.payment_document, r.payment_entry) for r in anterior.payment_entries}
    for doctype, nombre in vouchers:
        if doctype == "Payment Entry":
            sincronizar_pago(nombre)
        elif doctype == "Journal Entry":
            sincronizar_asiento(nombre)
    if doc.docstatus and frappe.db.exists("Movimiento Estado de Cuenta", {"movimiento_bancario": doc.name}):
        actualizar_estados_de_cuenta([doc.name])


def sincronizar_pago(nombre):
    """La fecha de depósito de un cobro que llegó directo al banco es la de su conciliación,
    salvo que la hayan capturado a mano."""
    pago = frappe.db.get_value("Payment Entry", nombre, ["clearance_date", CAMPO_DEPOSITO, CAMPO_POR_CONCILIACION,
                                                        CAMPO_DEPOSITO_BANCARIO], as_dict=True)
    if not pago or pago.get(CAMPO_DEPOSITO_BANCARIO):
        return
    if pago.clearance_date and (not pago.get(CAMPO_DEPOSITO) or pago.get(CAMPO_POR_CONCILIACION)):
        frappe.db.set_value("Payment Entry", nombre, {CAMPO_DEPOSITO: pago.clearance_date, CAMPO_POR_CONCILIACION: 1})
    elif not pago.clearance_date and pago.get(CAMPO_POR_CONCILIACION):
        frappe.db.set_value("Payment Entry", nombre, {CAMPO_DEPOSITO: None, CAMPO_POR_CONCILIACION: 0})


def sincronizar_asiento(nombre):
    """El asiento de un Deposito Bancario conciliado: anota la fecha en el depósito.

    La cuenta puente "Tarjetas por depositar" también es tipo Bank (las formas de pago
    solo aceptan cuentas Bank o Cash), y ERPNext no pone la fecha de conciliación a un
    asiento hasta que todas sus cuentas tipo Bank estén conciliadas. La puente no tiene
    estado de cuenta, así que basta con que la parte del banco esté conciliada completa:
    entonces la fecha la pone el taller (la del último movimiento bancario)."""
    deposito = frappe.db.get_value(DOCTYPE_DEPOSITO, {"journal_entry": nombre, "docstatus": 1},
                                   ["name", "cuenta_banco", "monto_depositado"], as_dict=True)
    if not deposito:
        return
    fecha = frappe.db.get_value("Journal Entry", nombre, "clearance_date")
    asignado, ultima = frappe.db.sql("""
        select sum(btp.allocated_amount), max(bt.date)
        from `tabBank Transaction Payments` btp
        join `tabBank Transaction` bt on bt.name = btp.parent
        join `tabBank Account` ba on ba.name = bt.bank_account
        where btp.payment_document = 'Journal Entry' and btp.payment_entry = %s
          and bt.docstatus = 1 and ba.account = %s""", (nombre, deposito.cuenta_banco))[0]
    completo = flt(asignado) >= flt(deposito.monto_depositado) - 0.005
    if completo and not fecha:
        fecha = ultima
        frappe.db.set_value("Journal Entry", nombre, "clearance_date", fecha)
    elif not completo and fecha:
        fecha = None  # se deshizo la conciliación (ERPNext ya limpia la fecha del asiento)
        frappe.db.set_value("Journal Entry", nombre, "clearance_date", None)
    frappe.db.set_value(DOCTYPE_DEPOSITO, deposito.name, "fecha_conciliacion", fecha)


# ==========================================================================
# Estado de cuenta: movimientos bancarios y cruce automático
# ==========================================================================
# El estado de cuenta (DocType "Estado de Cuenta Bancario", lector en estado_cuenta_bbva.py)
# crea un Bank Transaction de ERPNext por movimiento. Después cada movimiento sin conciliar
# se cruza contra lo que el taller registró:
#
#   abono de la terminal (Tarjetas)    Deposito Bancario tipo Tarjetas (su asiento)
#   depósito en efectivo               Deposito Bancario tipo Efectivo, o un cobro que entró directo a Banco
#   SPEI, depósito de tercero, cheque  cobros (Payment Entry) que entraron a Banco, uno o varios del mismo cliente
#   cargo                              pagos (Payment Entry) o asientos que salieron de Banco
#
# Cada candidato tiene un puntaje (importe exacto, cercanía de fechas, tipo, O.S. o
# referencia en la descripción del banco, nombre del cliente). Si hay uno claro se concilia
# con la API de ERPNext (reconcile_vouchers, igual que Bank Reconciliation Tool) y el hook de
# arriba pone la fecha de depósito. Si no, queda como sugerencia en el estado de cuenta y en
# el reporte "Conciliacion Bancaria". Un abono que no tiene cobro registrado puede volverse
# cobro de una orden (crear_cobro_de_movimiento) ya conciliado.
DOCTYPE_ESTADO = "Estado de Cuenta Bancario"
ESTADO_CONCILIADO, ESTADO_PARCIAL, ESTADO_SUGERIDO, ESTADO_PENDIENTE = (
    "Conciliado", "Parcial", "Con sugerencia", "Sin conciliar")
PUNTAJE_AUTOMATICO = 70   # mínimo para conciliar sin preguntar
VENTAJA_AUTOMATICA = 15   # sobre el segundo candidato
PUNTAJE_SUGERENCIA = 50
DIAS_ANTES_COBRO = 45     # un cobro puede registrarse antes de que llegue el dinero
DIAS_DESPUES_COBRO = 5    # o capturarse unos días después
DIAS_DEPOSITO = 7
MAX_COMBINACION = 6       # cobros del mismo cliente que pueden sumar un solo abono

# Forma de pago del cobro que se crea desde un abono del banco, por tipo de movimiento
FORMA_DE_PAGO_POR_TIPO = {
    bbva.TIPO_TRANSFERENCIA: "Wire Transfer",
    bbva.TIPO_CHEQUE: "Cheque",
    bbva.TIPO_EFECTIVO: "Cash",
    bbva.TIPO_OTRO_ABONO: "Wire Transfer",
}


def numero_de_orden(nombre):
    """OT-2026-00420 -> "420": el número que el cliente escribe en la referencia ("OS 420")."""
    m = re.search(r"(\d+)$", nombre or "")
    return str(int(m.group(1))) if m else None


def numero_os_del_texto(texto):
    m = bbva.RE_OS.search((texto or "").upper())
    return m.group(1).lstrip("0") if m else None


def _palabras(texto):
    """Palabras significativas de un nombre, para comparar el ordenante con el cliente."""
    ignorar = {"SA", "DE", "CV", "RL", "S", "C", "V", "LA", "EL", "Y", "DEL", "LOS", "SAPI", "SC", "MEXICO"}
    return {p for p in re.split(r"[^A-Z0-9Ñ]+", (texto or "").upper()) if len(p) > 2 and p not in ignorar}


def _cuenta_contable(cuenta_bancaria):
    return frappe.get_cached_value("Bank Account", cuenta_bancaria, "account")


def _ya_asignados(doctype, nombres):
    """Vouchers que ya están (en todo o en parte) en un movimiento bancario."""
    if not nombres:
        return set()
    filas = frappe.get_all("Bank Transaction Payments", filters={
        "payment_document": doctype, "payment_entry": ["in", list(nombres)], "docstatus": 1},
        pluck="payment_entry")
    return set(filas)


# --------------------------------------------------------------------------
# Candidatos de un movimiento
# --------------------------------------------------------------------------
def candidatos(movimiento):
    """Lista de candidatos para un Bank Transaction, del mejor al peor:
    [{vouchers: [(doctype, nombre, monto)], puntaje, descripcion, ordenes, cliente}]"""
    bt = frappe.get_doc("Bank Transaction", movimiento) if isinstance(movimiento, str) else movimiento
    monto = flt(bt.unallocated_amount)
    if monto <= 0 or bt.docstatus != 1:
        return []
    cuenta = _cuenta_contable(bt.bank_account)
    contexto = _contexto(bt)
    if flt(bt.deposit):
        lista = _candidatos_depositos(bt, cuenta, monto, contexto) + _candidatos_cobros(bt, cuenta, monto, contexto)
    else:
        lista = _candidatos_cargos(bt, cuenta, monto, contexto)
    lista.sort(key=lambda c: (-c["puntaje"], len(c["vouchers"])))
    return lista


def _contexto(bt):
    texto = " ".join(filter(None, [bt.description, bt.reference_number, bt.bank_party_name]))
    tipo = bt.transaction_type if bt.transaction_type in bbva.TIPOS else None
    if not tipo:  # movimiento capturado o importado sin el lector del taller
        tipo = bbva.clasificar({"cargo": flt(bt.withdrawal), "codigo": "", "descripcion": texto, "detalle": []})
    return frappe._dict(fecha=getdate(bt.date), texto=texto.upper(), tipo=tipo,
                        numero_os=numero_os_del_texto(texto), contraparte=_palabras(bt.bank_party_name))


def _puntaje_fecha(fecha_doc, fecha_banco):
    dias = abs(date_diff(fecha_banco, fecha_doc))
    return 20 if dias == 0 else 15 if dias <= 1 else 10 if dias <= 3 else 5 if dias <= 7 else 0


def _referencia_en_texto(referencia, texto):
    referencia = (referencia or "").strip().upper()
    return len(referencia) >= 4 and re.search(r"(?<![A-Z0-9])" + re.escape(referencia) + r"(?![A-Z0-9])", texto)


def _candidatos_depositos(bt, cuenta, monto, ctx):
    depositos = frappe.get_all(DOCTYPE_DEPOSITO, filters={
        "docstatus": 1, "company": bt.company, "cuenta_banco": cuenta, "monto_depositado": monto,
        "fecha": ["between", [add_days(ctx.fecha, -DIAS_DEPOSITO), add_days(ctx.fecha, DIAS_DEPOSITO)]],
        "fecha_conciliacion": ["is", "not set"]},
        fields=["name", "tipo", "fecha", "referencia", "journal_entry", "total_pagos"])
    usados = _ya_asignados("Journal Entry", [d.journal_entry for d in depositos])
    lista = []
    for d in depositos:
        if not d.journal_entry or d.journal_entry in usados:
            continue
        puntaje = 55 + _puntaje_fecha(d.fecha, ctx.fecha)
        mismo_tipo = (d.tipo == TIPO_TARJETAS and ctx.tipo == bbva.TIPO_TARJETAS) or (
            d.tipo == TIPO_EFECTIVO and ctx.tipo == bbva.TIPO_EFECTIVO)
        puntaje += 15 if mismo_tipo else -15
        if _referencia_en_texto(d.referencia, ctx.texto):
            puntaje += 20
        pagos = frappe.get_all("Pago Deposito Bancario", filters={"parent": d.name, "parenttype": DOCTYPE_DEPOSITO},
                               pluck="pago")
        lista.append({"vouchers": [("Journal Entry", d.journal_entry, monto)], "puntaje": puntaje,
                      "descripcion": _("Depósito {0} ({1}, {2} cobros)").format(d.name, _(d.tipo), len(pagos)),
                      "deposito": d.name, "ordenes": _ordenes_de_pagos(pagos), "cliente": None})
    return lista


def _cobros(bt, cuenta, ctx, filtros_extra=None):
    filtros = {"docstatus": 1, "company": bt.company, "payment_type": "Receive", "paid_to": cuenta,
               "clearance_date": ["is", "not set"],
               "posting_date": ["between", [add_days(ctx.fecha, -DIAS_ANTES_COBRO), add_days(ctx.fecha, DIAS_DESPUES_COBRO)]]}
    filtros.update(filtros_extra or {})
    cobros = frappe.get_all("Payment Entry", filters=filtros, fields=[
        "name", "posting_date", "received_amount as monto", "party", "party_name", "reference_no", "mode_of_payment"],
        order_by="posting_date")
    usados = _ya_asignados("Payment Entry", [c.name for c in cobros])
    return [c for c in cobros if c.name not in usados]


def _puntaje_cobro(c, ctx):
    puntaje = _puntaje_fecha(c.posting_date, ctx.fecha)
    if getdate(c.posting_date) > ctx.fecha:  # capturado después de que llegó el dinero
        puntaje -= 5
    ordenes = ordenes_del_pago(c.name)
    if ctx.numero_os and ordenes:
        puntaje += 30 if ctx.numero_os in {numero_de_orden(o) for o in ordenes} else -25
    if _referencia_en_texto(c.reference_no, ctx.texto):
        puntaje += 25
    if ctx.contraparte and ctx.contraparte & _palabras(c.party_name):
        puntaje += 15
    grupo = frappe.get_cached_value("Mode of Payment", c.mode_of_payment, "grupo_cobranza") if c.mode_of_payment else None
    if ctx.tipo == bbva.TIPO_TARJETAS:
        puntaje -= 30  # una liquidación de la terminal se cruza con un Deposito Bancario
    elif grupo == "Efectivo" and ctx.tipo not in (bbva.TIPO_EFECTIVO,):
        puntaje -= 10
    return puntaje, ordenes


def _candidatos_cobros(bt, cuenta, monto, ctx):
    cobros = _cobros(bt, cuenta, ctx)
    lista = []
    for c in cobros:
        if abs(flt(c.monto) - monto) > 0.005:
            continue
        puntaje, ordenes = _puntaje_cobro(c, ctx)
        lista.append({"vouchers": [("Payment Entry", c.name, monto)], "puntaje": 50 + puntaje,
                      "descripcion": _("Cobro {0} de {1} ({2})").format(c.name, c.party_name, c.mode_of_payment or ""),
                      "ordenes": ordenes, "cliente": c.party})
    # Varios cobros del mismo cliente en un solo abono (p. ej. una agencia que paga varias facturas)
    if ctx.tipo != bbva.TIPO_TARJETAS:
        por_cliente = {}
        for c in cobros:
            if flt(c.monto) < monto:
                por_cliente.setdefault(c.party, []).append(c)
        for cliente, propios in por_cliente.items():
            propios = propios[-12:]
            for n in range(2, min(MAX_COMBINACION, len(propios)) + 1):
                for combo in combinations(propios, n):
                    if abs(sum(flt(c.monto) for c in combo) - monto) > 0.005:
                        continue
                    puntajes = [_puntaje_cobro(c, ctx) for c in combo]
                    ordenes = sorted({o for _p, os_ in puntajes for o in os_})
                    puntaje = 40 + min(p for p, _o in puntajes) + (10 if ctx.contraparte & _palabras(combo[0].party_name) else 0)
                    # Una combinación nunca se concilia sola: queda como sugerencia para revisarla
                    puntaje = min(puntaje, PUNTAJE_AUTOMATICO - 1)
                    lista.append({"vouchers": [("Payment Entry", c.name, flt(c.monto)) for c in combo],
                                  "puntaje": puntaje, "ordenes": ordenes, "cliente": cliente,
                                  "descripcion": _("{0} cobros de {1}: {2}").format(
                                      n, combo[0].party_name, ", ".join(c.name for c in combo))})
    return lista


def _candidatos_cargos(bt, cuenta, monto, ctx):
    lista = []
    ventana = ["between", [add_days(ctx.fecha, -DIAS_ANTES_COBRO), add_days(ctx.fecha, DIAS_DESPUES_COBRO)]]
    pagos = frappe.get_all("Payment Entry", filters={
        "docstatus": 1, "company": bt.company, "payment_type": ["in", ["Pay", "Internal Transfer"]], "paid_from": cuenta,
        "clearance_date": ["is", "not set"], "paid_amount": monto, "posting_date": ventana},
        fields=["name", "posting_date", "party_name", "reference_no"])
    usados = _ya_asignados("Payment Entry", [p.name for p in pagos])
    for p in pagos:
        if p.name in usados:
            continue
        puntaje = 50 + _puntaje_fecha(p.posting_date, ctx.fecha) + (25 if _referencia_en_texto(p.reference_no, ctx.texto) else 0)
        lista.append({"vouchers": [("Payment Entry", p.name, monto)], "puntaje": puntaje, "ordenes": [], "cliente": None,
                      "descripcion": _("Pago {0} a {1}").format(p.name, p.party_name or "")})
    asientos = frappe.db.sql("""
        select je.name, je.posting_date, je.cheque_no, je.user_remark
        from `tabJournal Entry` je join `tabJournal Entry Account` jea on jea.parent = je.name
        where je.docstatus = 1 and je.company = %(company)s and je.clearance_date is null
          and je.posting_date between %(desde)s and %(hasta)s and jea.account = %(cuenta)s
        group by je.name having abs(sum(jea.credit_in_account_currency) - sum(jea.debit_in_account_currency) - %(monto)s) < 0.005
    """, {"company": bt.company, "cuenta": cuenta, "monto": monto, "desde": ventana[1][0], "hasta": ventana[1][1]},
        as_dict=True)
    usados = _ya_asignados("Journal Entry", [a.name for a in asientos])
    for a in asientos:
        if a.name in usados:
            continue
        puntaje = 50 + _puntaje_fecha(a.posting_date, ctx.fecha) + (25 if _referencia_en_texto(a.cheque_no, ctx.texto) else 0)
        lista.append({"vouchers": [("Journal Entry", a.name, monto)], "puntaje": puntaje, "ordenes": [], "cliente": None,
                      "descripcion": _("Asiento {0} {1}").format(a.name, (a.user_remark or "")[:60])})
    return lista


def _ordenes_de_pagos(pagos):
    return sorted({o for p in pagos for o in ordenes_del_pago(p)})


def ordenes_sugeridas(movimiento, limite=5):
    """Órdenes con saldo que podrían ser de un abono sin cobro registrado: la de la O.S. que
    viene en la referencia del banco y las que deben exactamente ese monto."""
    bt = frappe.get_doc("Bank Transaction", movimiento) if isinstance(movimiento, str) else movimiento
    if not flt(bt.deposit) or flt(bt.unallocated_amount) <= 0:
        return []
    ctx = _contexto(bt)
    if ctx.tipo == bbva.TIPO_TARJETAS:
        return []
    monto = flt(bt.unallocated_amount)
    abiertas = frappe.get_all("Orden Taller", filters={"docstatus": ["<", 2], "company": bt.company, "por_cobrar": [">", 0]},
                              fields=["name", "cliente", "cliente_nombre", "por_cobrar", "saldo_pendiente", "placas",
                                      "orden_venta", "factura_venta"])
    lista = []
    for o in abiertas:
        puntaje = 0
        if ctx.numero_os and numero_de_orden(o.name) == ctx.numero_os:
            puntaje += 50
        if abs(flt(o.saldo_pendiente) - monto) < 0.005 or abs(flt(o.por_cobrar) - monto) < 0.005:
            puntaje += 30
        elif flt(o.saldo_pendiente) > monto and puntaje:
            puntaje += 5  # abono parcial a la orden de la referencia
        if ctx.contraparte & _palabras(o.cliente_nombre):
            puntaje += 20
        if puntaje >= 30 and (o.orden_venta or o.factura_venta):
            lista.append({**o, "puntaje": puntaje})
    lista.sort(key=lambda o: -o["puntaje"])
    return lista[:limite]


# --------------------------------------------------------------------------
# Conciliar
# --------------------------------------------------------------------------
def conciliar(movimiento, vouchers):
    """Concilia el movimiento con los vouchers [(doctype, nombre[, monto])] usando la API de
    ERPNext. El hook de Bank Transaction pone las fechas de depósito."""
    from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import reconcile_vouchers

    datos = [{"payment_doctype": v[0], "payment_name": v[1], "amount": v[2] if len(v) > 2 else 0} for v in vouchers]
    return reconcile_vouchers(movimiento, frappe.as_json(datos))


def elegir_automatico(lista):
    """El candidato que se puede conciliar sin preguntar, o None."""
    if not lista or lista[0]["puntaje"] < PUNTAJE_AUTOMATICO:
        return None
    if len(lista) > 1 and lista[0]["puntaje"] - lista[1]["puntaje"] < VENTAJA_AUTOMATICA:
        return None
    return lista[0]


def conciliar_automaticamente(movimientos):
    """Cruza cada movimiento sin conciliar. Regresa {movimiento: {estado, documentos, ordenes, sugerencia}}.
    Se procesan primero los que tienen un candidato claro, para que un mismo cobro no
    se ofrezca a dos movimientos."""
    resultado = {}
    for nombre in movimientos:
        bt = frappe.get_doc("Bank Transaction", nombre)
        if bt.docstatus != 1:
            continue
        if flt(bt.unallocated_amount) > 0:
            elegido = elegir_automatico(candidatos(bt))
            if elegido:
                try:
                    with _savepoint():
                        conciliar(bt.name, elegido["vouchers"])
                except frappe.ValidationError:
                    frappe.clear_last_message()
                    frappe.log_error(_("taller: no se pudo conciliar {0}").format(bt.name))
        resultado[nombre] = estado_del_movimiento(nombre)
    return resultado


class _savepoint:
    def __enter__(self):
        self.nombre = "taller_conciliacion_" + frappe.generate_hash(length=8)
        frappe.db.savepoint(self.nombre)

    def __exit__(self, tipo, valor, tb):
        if tipo:
            frappe.db.rollback(save_point=self.nombre)
        return False


def estado_del_movimiento(nombre):
    """Estado, documentos conciliados, órdenes y sugerencia de un movimiento bancario."""
    bt = frappe.get_doc("Bank Transaction", nombre)
    documentos_ = [(p.payment_document, p.payment_entry) for p in bt.payment_entries]
    ordenes = set()
    for doctype, voucher in documentos_:
        if doctype == "Payment Entry":
            ordenes.update(_ordenes_de_pagos([voucher]))
        elif doctype == "Journal Entry":
            deposito = frappe.db.get_value(DOCTYPE_DEPOSITO, {"journal_entry": voucher, "docstatus": 1}, "name")
            if deposito:
                ordenes.update(_ordenes_de_pagos(frappe.get_all(
                    "Pago Deposito Bancario", filters={"parent": deposito, "parenttype": DOCTYPE_DEPOSITO}, pluck="pago")))
    sugerencia = ""
    if bt.docstatus == 1 and flt(bt.unallocated_amount) <= 0:
        estado = ESTADO_CONCILIADO
    else:
        lista = [c for c in candidatos(bt) if c["puntaje"] >= PUNTAJE_SUGERENCIA][:3] if bt.docstatus == 1 else []
        if lista:
            sugerencia = "; ".join(f"{c['descripcion']} [{c['puntaje']}]" for c in lista)
        elif bt.docstatus == 1:
            sugeridas = ordenes_sugeridas(bt, 3)
            if sugeridas:
                sugerencia = _("Sin cobro registrado. Crear cobro de: {0}").format(
                    ", ".join(f"{o['name']} ({o['cliente_nombre'] or o['cliente']}, por cobrar {fmt(o['por_cobrar'])})"
                              for o in sugeridas))
        estado = ESTADO_PARCIAL if documentos_ else ESTADO_SUGERIDO if sugerencia else ESTADO_PENDIENTE
    return frappe._dict(estado=estado, sugerencia=sugerencia,
                        documentos=", ".join(f"{d}: {n}" for d, n in documentos_),
                        ordenes=", ".join(sorted(ordenes)))


def fmt(valor):
    return frappe.format(valor, {"fieldtype": "Currency"})


# --------------------------------------------------------------------------
# Acciones desde el estado de cuenta o el reporte
# --------------------------------------------------------------------------
@frappe.whitelist()
def opciones_de_movimiento(movimiento):
    """Para el diálogo "Conciliar": candidatos y órdenes con saldo."""
    frappe.has_permission("Bank Transaction", "write", movimiento, throw=True)
    bt = frappe.get_doc("Bank Transaction", movimiento)
    return {"movimiento": {"name": bt.name, "fecha": bt.date, "monto": flt(bt.unallocated_amount),
                           "descripcion": bt.description, "abono": flt(bt.deposit) > 0,
                           "tipo": _contexto(bt).tipo},
            "candidatos": [{**c, "vouchers": [list(v) for v in c["vouchers"]]} for c in candidatos(bt)[:10]],
            "ordenes": ordenes_sugeridas(bt, 10)}


@frappe.whitelist()
def conciliar_movimiento(movimiento, vouchers):
    """Concilia un candidato elegido a mano: vouchers [[doctype, nombre, monto], ...]."""
    frappe.has_permission("Bank Transaction", "write", movimiento, throw=True)
    vouchers = frappe.parse_json(vouchers) if isinstance(vouchers, str) else vouchers
    conciliar(movimiento, [tuple(v) for v in vouchers])  # el hook actualiza el estado de cuenta
    return estado_del_movimiento(movimiento)


@frappe.whitelist()
def crear_cobro_de_movimiento(movimiento, orden, deducible=0, monto=None, nota=None):
    """Abono del banco sin cobro registrado: crea el cobro (Payment Entry) de la orden con la
    fecha, la referencia y el monto del banco, entrando directo a la cuenta del banco, y lo
    concilia con el movimiento."""
    from taller.erp.documentos import CAMPO_NOTA_PAGO, _orden, _referencia_de_cobro
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

    frappe.has_permission("Payment Entry", "create", throw=True)
    frappe.has_permission("Bank Transaction", "write", movimiento, throw=True)
    bt = frappe.get_doc("Bank Transaction", movimiento)
    if bt.docstatus != 1 or not flt(bt.deposit) or flt(bt.unallocated_amount) <= 0:
        frappe.throw(_("El movimiento {0} no es un abono pendiente de conciliar.").format(movimiento))
    ctx = _contexto(bt)
    if ctx.tipo == bbva.TIPO_TARJETAS:
        frappe.throw(_("Es una liquidación de la terminal: regístrala con un Depósito Bancario de tarjetas."))
    doc = _orden(orden)
    referencia = _referencia_de_cobro(doc, deducible)
    saldo = flt(frappe.db.get_value(*referencia, "outstanding_amount")) if referencia[0] == "Sales Invoice" else (
        flt(frappe.db.get_value(*referencia, "grand_total")) - flt(frappe.db.get_value(*referencia, "advance_paid")))
    monto = flt(monto) or min(flt(bt.unallocated_amount), saldo)
    if monto <= 0 or monto - saldo > 0.009:
        frappe.throw(_("El saldo de {0} es {1}; no se puede cobrar {2}.").format(referencia[1], fmt(saldo), fmt(monto)))
    if monto - flt(bt.unallocated_amount) > 0.009:
        frappe.throw(_("El movimiento solo tiene {0} sin conciliar.").format(fmt(bt.unallocated_amount)))
    cuenta = _cuenta_contable(bt.bank_account)
    pe = get_payment_entry(*referencia, party_amount=monto)
    pe.posting_date = bt.date
    pe.mode_of_payment = FORMA_DE_PAGO_POR_TIPO.get(ctx.tipo, "Wire Transfer")
    pe.paid_to = cuenta
    pe.paid_to_account_currency = frappe.get_cached_value("Account", cuenta, "account_currency")
    pe.paid_amount = pe.received_amount = monto
    pe.references[0].allocated_amount = monto
    pe.reference_no = (bt.reference_number or bt.name)[:140]
    pe.reference_date = bt.date
    pe.set(CAMPO_NOTA_PAGO, nota or _("Desde el estado de cuenta: {0}").format((bt.description or "")[:100]))
    pe.project = doc.proyecto
    pe.insert()
    pe.submit()
    conciliar(bt.name, [("Payment Entry", pe.name, monto)])
    return pe.name


def actualizar_estados_de_cuenta(movimientos):
    """Refleja en los renglones de los estados de cuenta el estado actual de sus movimientos."""
    filas = frappe.get_all("Movimiento Estado de Cuenta", filters={"movimiento_bancario": ["in", list(movimientos)]},
                           fields=["name", "parent", "movimiento_bancario"])
    for fila in filas:
        e = estado_del_movimiento(fila.movimiento_bancario)
        frappe.db.set_value("Movimiento Estado de Cuenta", fila.name, {
            "estado": e.estado, "documentos": e.documentos, "ordenes": e.ordenes, "sugerencia": e.sugerencia},
            update_modified=False)
    for estado in {f.parent for f in filas}:
        frappe.get_doc(DOCTYPE_ESTADO, estado).actualizar_resumen()
