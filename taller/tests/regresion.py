"""
Regresión de la app taller sobre un sitio real, sin dejar rastro.

Cada caso corre dentro de un savepoint y se revierte al terminar; al final se
hace rollback de todo, así que no queda ningún documento ni movimiento.

    bench --site <sitio> execute taller.tests.regresion.correr
    bench --site <sitio> execute taller.tests.regresion.correr --kwargs "{'pdf': '/ruta/VALUACION.pdf'}"
    bench --site <sitio> execute taller.tests.regresion.correr --kwargs "{'estados': ['/ruta/BBVA_Sep.pdf']}"

Requiere la compañía configurada (taller.erp.configuracion_empresa.configurar).
El caso de Audatex solo corre si se pasa la ruta de un PDF de valuación, y el de los
estados de cuenta reales si se pasan las rutas de PDF de BBVA.
"""

import base64
import io
import traceback

import frappe
from frappe.model.workflow import apply_workflow, get_transitions
from frappe.utils import add_to_date, flt, now_datetime, nowdate

from taller import fotos as fotos_unidad
from taller.erp import costeo, documentos
from taller.flujo import configuracion as conf

HYP, MECANICA, AMBOS = conf.TIPO_ORDEN_FLUJO, conf.TIPO_ORDEN_MECANICA, conf.TIPO_ORDEN_AMBOS
VIN_TOYOTA = "2T3J1RFV6SW586811"  # RAV4 2025, dígito verificador 6
ALMACEN = None
CASOS = []


def caso(funcion):
    CASOS.append(funcion)
    return funcion


class Fallo(AssertionError):
    pass


def verifica(condicion, mensaje):
    if not condicion:
        raise Fallo(mensaje)


def bloquea(funcion, texto=None):
    """La llamada debe fallar con ValidationError (y el mensaje contener `texto`)."""
    frappe.local.message_log = []
    try:
        funcion()
    except frappe.ValidationError as e:
        mensajes = " ".join(str(m.get("message") if isinstance(m, dict) else m) for m in frappe.local.message_log)
        frappe.local.message_log = []
        if texto:
            verifica(texto in mensajes or texto in str(e), f"bloqueó, pero sin el mensaje esperado ({texto!r}): {mensajes or e}")
        return
    raise Fallo("se esperaba un bloqueo y la operación pasó")


def avisos():
    mensajes = [str(m.get("message") if isinstance(m, dict) else m) for m in frappe.local.message_log]
    frappe.local.message_log = []
    return " ".join(mensajes)


# ==========================================================================
# Ayudantes
# ==========================================================================
def cliente(nombre, grupo="Particular"):
    return frappe.get_doc({"doctype": "Customer", "customer_name": f"REG {nombre}",
                           "customer_group": grupo}).insert().name


def orden(inventario=True, **campos):
    """Orden nueva; con inventario=True además levanta y envía su inventario."""
    # Sin recolección salvo que el caso la pida (en el formulario viene activada por omisión)
    datos = {"doctype": "Orden Taller", "tipo_orden": HYP, "tipo_flujo": "Particular", "requiere_recoleccion": 0}
    datos.update(campos)
    if "cliente" not in datos:
        datos["cliente"] = cliente("Cliente")
    o = frappe.get_doc(datos).insert()
    if inventario:
        levantar_inventario(o)
        o.reload()
    return o


def jpeg(color=(200, 30, 30), lado=1200):
    from PIL import Image

    salida = io.BytesIO()
    Image.new("RGB", (lado, lado), color).save(salida, format="JPEG", quality=95)
    return salida.getvalue()


def foto_de_celular():
    """JPEG con ruido de unos 1.5 MB, como una foto de celular sin optimizar."""
    import os

    from PIL import Image

    salida = io.BytesIO()
    Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3)).save(salida, format="JPEG", quality=95)
    return salida.getvalue()


def firma():
    from PIL import Image

    salida = io.BytesIO()
    Image.new("RGB", (40, 20), (0, 0, 0)).save(salida, format="PNG")
    return "data:image/png;base64," + base64.b64encode(salida.getvalue()).decode()


def subir_foto(doctype, nombre, contenido=None, privado=0):
    """Sube una foto como lo haría la API (por omisión pública, para probar que se vuelve privada)."""
    return frappe.get_doc({"doctype": "File", "file_name": f"reg_{frappe.generate_hash(length=6)}.jpg",
                           "attached_to_doctype": doctype, "attached_to_name": nombre, "is_private": privado,
                           "content": contenido or jpeg()}).insert().file_url


def levantar_inventario(o, enviar=True, **campos):
    inv = frappe.get_doc(conf.DOCTYPE_INVENTARIO, o.inventario)
    url = subir_foto(inv.doctype, inv.name)
    for angulo in conf.ANGULOS_OBLIGATORIOS:
        inv.append("fotos", {"imagen": url, "angulo": angulo})
    inv.update({"firma_entrega": firma(), "firma_recibe": firma(), "nombre_entrega": "Cliente REG"})
    inv.update(campos)
    inv.save()
    if enviar:
        inv.submit()
    return inv


def valuacion_manual(o, partidas=None):
    v = frappe.get_doc({
        "doctype": "Valuacion Taller", "orden_taller": o.name, "origen": "Captura manual",
        "partidas": partidas or [
            {"tipo": "Mano de obra hojalatería", "descripcion": "Reparar facia", "cantidad": 2, "precio_unitario": 450},
            {"tipo": "Otro", "descripcion": "Lavado", "cantidad": 1, "precio_unitario": 250},
        ],
    }).insert()
    v.submit()
    o.reload()
    return v


def avanza(o, *acciones):
    for accion in acciones:
        o = apply_workflow(o, accion)
    return o


def retrocede_inicio(o, paso, horas):
    fila = next(f for f in o.pasos if f.paso == paso)
    frappe.db.set_value("Paso Orden Taller", fila.name, "inicio", add_to_date(now_datetime(), hours=-horas))
    o.reload()


def enviar(doctype, nombre):
    d = frappe.get_doc(doctype, nombre)
    d.submit()
    return d


def pagar(o, monto=None, deducible=0):
    pe = frappe.get_doc(documentos.crear_pago(o.name, deducible))
    if monto:
        pe.paid_amount = pe.received_amount = monto
        pe.references[0].allocated_amount = monto
    pe.reference_no, pe.reference_date = "REG", nowdate()
    pe.insert()
    pe.submit()
    return pe


def recibir_inventario(item_code, qty, tarifa):
    frappe.get_doc({"doctype": "Stock Entry", "stock_entry_type": "Material Receipt",
                    "company": frappe.defaults.get_global_default("company"),
                    "items": [{"item_code": item_code, "qty": qty, "t_warehouse": ALMACEN,
                               "basic_rate": tarifa}]}).insert().submit()


def gl(voucher):
    filas = frappe.get_all("GL Entry", filters={"voucher_no": voucher, "is_cancelled": 0},
                           fields=["account", "debit", "credit"])
    return {f.account.rsplit(" - ", 1)[0]: flt(f.debit) - flt(f.credit) for f in filas}


def cuentas_de(si):
    """Cuentas de la factura sin el sufijo de la compañía: por cobrar, costo e inventario
    (las que haya elegido Configuracion Taller, no un nombre fijo)."""
    sin_sufijo = lambda cuenta: (cuenta or "").rsplit(" - ", 1)[0]
    fila = si.items[0]
    inventario = (frappe.db.get_value("Warehouse", fila.warehouse, "account")
                  or frappe.get_cached_value("Company", si.company, "default_inventory_account"))
    return sin_sufijo(si.debit_to), sin_sufijo(fila.expense_account), sin_sufijo(inventario)


def hasta_cobro(o):
    """Recorre el flujo de Hojalatería y Pintura desde Nueva hasta Cobro - En Proceso."""
    return avanza(o, "Enviar a Recepción", "Completar", "Enviar a Carrocería", "Completar",
                  "Enviar a Preparación", "Completar", "Enviar a Pintura", "Completar", "Enviar a Armado",
                  "Completar", "Enviar a Pulido", "Completar", "Enviar a Control de calidad", "Completar",
                  "Enviar a Lavado", "Completar", "Enviar a Entrega", "Completar", "Enviar a Cobro")


# ==========================================================================
# Casos
# ==========================================================================
@caso
def configuracion_del_workflow():
    wf = frappe.get_doc("Workflow", conf.NOMBRE_WORKFLOW)
    verifica(wf.is_active and wf.document_type == conf.DOCTYPE, "el workflow no está activo en Orden Taller")
    # Con developer_mode el DocType se edita en el Desk: el campo del workflow debe seguir ahí
    verifica(frappe.get_meta(conf.DOCTYPE).get_field(conf.CAMPO_ESTADO),
             f"falta el campo {conf.CAMPO_ESTADO} en {conf.DOCTYPE}: el workflow no puede asignar estados")
    for t in wf.transitions:
        if t.action in conf.ACCIONES_GENERALES:
            verifica("tipo_orden" not in (t.condition or ""), f"{t.action} no debe depender del tipo de orden")
        else:
            verifica("doc.tipo_orden" in (t.condition or ""), f"falta la condición de tipo de orden en {t.state} → {t.action}")
    generadas = {(t["state"], t["action"], t["next_state"], t["allowed"]): t["condition"] for t in conf.construir_transiciones()}
    distintas = [(t.state, t.action) for t in wf.transitions
                 if generadas.get((t.state, t.action, t.next_state, t.allowed), "falta") != t.condition]
    verifica(not distintas, f"el workflow del sitio no coincide con el generador: {distintas[:3]}")
    recoleccion = [t.condition for t in wf.transitions if t.state == conf.ESTADO_INICIAL and "recoleccion" in (t.condition or "")]
    verifica(len(recoleccion) == 4, f"se perdieron las condiciones de recolección ({len(recoleccion)} de 4)")
    redondeo = {dt: frappe.new_doc(dt).disable_rounded_total for dt in ("Quotation", "Sales Order", "Sales Invoice")}
    verifica(all(redondeo.values()), f"los documentos de venta deben nacer sin redondeo al peso: {redondeo}")
    sin_tipo = frappe.get_all("Orden Taller", filters={"tipo_orden": ["in", ["", None]]}, pluck="name")
    verifica(not sin_tipo, f"órdenes sin tipo de orden: {sin_tipo}")


def estado_paso(o):
    return {p.paso: p.estado for p in o.pasos}


def acciones(o):
    return {t.action for t in get_transitions(o)}


@caso
def pasos_compartidos_entre_tipos_de_orden():
    hyp = avanza(orden(placas="REG10"), "Enviar a Recepción")
    mec = avanza(orden(tipo_orden=MECANICA, placas="REG11"), "Enviar a Recepción")
    verifica(hyp.workflow_state == mec.workflow_state == "Recepción - En Proceso", "Recepción debe ser el mismo estado")
    verifica([p.paso for p in mec.pasos] == conf.SECUENCIA_MECANICA, f"pasos de Mecánica {[p.paso for p in mec.pasos]}")
    verifica(estado_paso(mec)["Recepción"] == "En Proceso", "la tabla de pasos de Mecánica no avanzó")
    valuacion_manual(hyp)
    hyp = avanza(hyp, "Completar")
    mec = avanza(mec, "Completar")  # Mecánica no requiere valuación
    verifica(acciones(hyp) >= {"Enviar a Carrocería"} and "Enviar a Diagnóstico" not in acciones(hyp), f"HyP: {acciones(hyp)}")
    verifica("Enviar a Diagnóstico" in acciones(mec) and "Enviar a Carrocería" not in acciones(mec), f"Mecánica: {acciones(mec)}")
    bloquea(lambda: apply_workflow(mec, "Enviar a Carrocería"))
    bloquea(lambda: frappe.get_doc({"doctype": "Valuacion Taller", "orden_taller": mec.name, "origen": "Captura manual",
                                    "partidas": [{"tipo": "Otro", "descripcion": "x", "cantidad": 1,
                                                  "precio_unitario": 1}]}).insert(),
            "flujo de Hojalatería y Pintura")


@caso
def mecanica_flujo_completo_con_contabilidad():
    recibir_inventario("MAT-PRIMER", 5, 200)
    o = orden(tipo_orden=MECANICA, vin=VIN_TOYOTA, conceptos=[{"item_code": "MO-HOJ", "qty": 2},
                                                              {"item_code": "MAT-PRIMER", "qty": 1}])
    verifica(frappe.db.get_value(conf.DOCTYPE_INVENTARIO, o.inventario, "marca") == "TOYOTA",
             "el VIN no prellenó la marca en el inventario de Mecánica")
    o = avanza(o, "Enviar a Recepción", "Completar", "Enviar a Diagnóstico")
    retrocede_inicio(o, "Diagnóstico", 1)
    bloquea(lambda: apply_workflow(o, "Completar"), "diagnóstico")
    o.reload()
    o.diagnostico = "Falla en balatas delanteras"
    o.save()
    o = avanza(o, "Completar", "Enviar a Cotización")
    bloquea(lambda: apply_workflow(o, "Completar"), "cotización")
    o.reload()
    enviar("Quotation", documentos.crear_cotizacion(o.name)[0])
    o = avanza(o, "Completar", "Enviar a Autorización del cliente")
    bloquea(lambda: apply_workflow(o, "Completar"), "autorizar")
    o.reload()
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    o.reload()
    verifica(o.presupuesto_aprobado, "la orden de venta enviada debe marcar Presupuesto aprobado")
    pagar(o, 500)
    o = avanza(o, "Completar", "Enviar a Refacciones", "Completar", "Enviar a Reparación")
    retrocede_inicio(o, "Reparación", 2)
    o = avanza(o, "Completar", "Enviar a Hallazgo adicional")

    # Hallazgo: se agrega trabajo a la orden de venta enviada con "Actualizar artículos"
    bloquea(lambda: apply_workflow(o, "Completar"), "hallazgo")
    o.reload()
    o.hallazgo_adicional = "Disco delantero rayado"
    o.save()
    from erpnext.controllers.accounts_controller import update_child_qty_rate
    so.reload()
    filas = [{"docname": i.name, "item_code": i.item_code, "qty": i.qty, "rate": i.rate} for i in so.items]
    filas.append({"item_code": "SRV-PUL", "qty": 1, "rate": 800, "delivery_date": nowdate()})
    update_child_qty_rate("Sales Order", frappe.as_json(filas), so.name)
    o.reload()
    esperado = flt((900 + 380 + 800) * 1.16, 2)
    verifica(flt(o.monto_total) == esperado, f"total tras el hallazgo {o.monto_total}, esperado {esperado}")
    o = avanza(o, "Completar", "Enviar a Control de calidad y ruta")
    bloquea(lambda: apply_workflow(o, "Completar"), "prueba de ruta")
    o.reload()
    o = avanza(o, "Retrabajo a Reparación")
    verifica(estado_paso(o)["Hallazgo adicional"] is None and estado_paso(o)["Reparación"] == "En Proceso",
             f"retrabajo: {estado_paso(o)}")
    o = avanza(o, "Completar", "Enviar a Hallazgo adicional", "Anular", "Enviar a Control de calidad y ruta")
    o.reload()
    o.update({"checklist_calidad_ok": 1, "recibido_por": "Cliente", "fecha_entrega": now_datetime()})
    o.save()
    o = avanza(o, "Completar", "Enviar a Lavado", "Completar", "Enviar a Entrega", "Completar", "Enviar a Cobro")
    bloquea(lambda: apply_workflow(o, "Completar"), "saldo pendiente")
    o.reload()
    si = enviar("Sales Invoice", documentos.crear_facturas(o.name)[0])
    verifica(flt(si.grand_total) == esperado and si.update_stock, f"factura {si.grand_total} update_stock={si.update_stock}")
    asiento = gl(si.name)
    cxc, costo, _inventario = cuentas_de(si)
    verifica(asiento.get(cxc) == esperado and asiento.get(costo) == 200,
             f"asiento {asiento}")
    pagar(o)
    o.reload()
    o = avanza(o, "Completar", "Enviar a Facturación", "Completar")
    verifica(o.workflow_state == "Facturación - Completado" and o.docstatus == 1, f"final {o.workflow_state}")
    verifica(o.estatus == conf.ESTATUS_TERMINADO, f"estatus al terminar Mecánica: {o.estatus}")
    fila = next(f for f in o.pasos if f.paso == "Reparación")
    fila.horas_reales = flt(fila.horas_reales) + 1
    o.save()  # orden terminada: horas corregidas y totales recalculados
    verifica(flt(frappe.db.get_value(conf.DOCTYPE, o.name, "total_horas_reales"))
             == flt(sum(flt(f.horas_reales) for f in o.pasos), 2), "el total de horas reales no se recalculó tras enviar")
    verifica(frappe.db.get_value("Project", o.proyecto, "status") == "Completed", "proyecto sin cerrar")
    verifica(flt(o.costo_mano_obra) >= 450 and flt(o.costo_materiales) == 200,
             f"costeo: mano de obra {o.costo_mano_obra}, materiales {o.costo_materiales}")
    verifica(flt(o.ingresos) == flt(esperado / 1.16, 2) and flt(o.margen) == flt(o.ingresos - o.costo_total, 2),
             f"margen {o.ingresos} - {o.costo_total} = {o.margen}")
    actividades = set(frappe.get_all("Timesheet Detail", filters={"project": o.proyecto}, pluck="activity_type"))
    verifica({"Taller - Diagnóstico", "Taller - Reparación"} <= actividades, f"timesheets {actividades}")


@caso
def mecanica_aseguradora_y_agencia():
    o = orden(tipo_orden=MECANICA, tipo_flujo="Aseguradora", aseguradora=cliente("Aseg Mec", "Aseguradora"),
              deducible=1160, conceptos=[{"item_code": "MO-HOJ", "qty": 4}])
    sos = documentos.crear_ordenes_venta(o.name)
    verifica(len(sos) == 2, f"Aseguradora de Mecánica debe generar 2 órdenes de venta ({sos})")
    for so in sos:
        enviar("Sales Order", so)
    total = sum(flt(enviar("Sales Invoice", si).grand_total) for si in documentos.crear_facturas(o.name))
    verifica(flt(total, 2) == flt(1800 * 1.16, 2), f"facturas {total}")
    agencia = cliente("Agencia Mec", "Agencia")
    a = orden(tipo_orden=MECANICA, tipo_flujo="Agencia", cliente=agencia, conceptos=[{"item_code": "SRV-LAV", "qty": 1}])
    verifica(frappe.get_doc("Sales Order", documentos.crear_ordenes_venta(a.name)[0]).customer == agencia,
             "la orden de venta de Agencia debe ir a la agencia")


@caso
def mecanica_cancelar_y_reactivar():
    o = avanza(orden(tipo_orden=MECANICA), "Enviar a Recepción", "Cancelar")
    verifica(o.workflow_state == conf.ESTADO_CANCELADA and estado_paso(o)["Recepción"] == "Anulado", "cancelar")
    o = avanza(o, "Reactivar")
    verifica(o.workflow_state == conf.ESTADO_INICIAL and len(o.pasos) == 12, "reactivar")


@caso
def cambio_de_tipo_de_orden():
    o = orden(placas="REG1")
    verifica(len(o.pasos) == 12, f"Hojalatería y Pintura con {len(o.pasos)} pasos")
    o.tipo_orden = MECANICA
    o.save()
    verifica([p.paso for p in o.pasos] == conf.SECUENCIA_MECANICA, "al pasar a Mecánica deben generarse sus pasos")
    o.tipo_orden = HYP
    o.save()
    verifica(len(o.pasos) == 12, "al volver a Hojalatería y Pintura deben regenerarse los pasos")
    o = avanza(o, "Enviar a Recepción")
    o.tipo_orden = MECANICA
    bloquea(lambda: o.save(), "solo se puede cambiar")


@caso
def recepcion_pide_vehiculo_y_valuacion():
    o = avanza(orden(inventario=False), "Enviar a Recepción")
    bloquea(lambda: apply_workflow(o, "Completar"), "valuación")
    o.reload()
    bloquea(lambda: apply_workflow(o, "Completar"), "placas o el VIN")
    o.reload()
    levantar_inventario(o, placas="REG2")
    o.reload()
    verifica(o.placas == "REG2", f"las placas del inventario no pasaron a la orden: {o.placas}")
    valuacion_manual(o)
    o = avanza(o, "Completar")
    verifica(o.workflow_state == "Recepción - Completado", o.workflow_state)
    verifica([c.item_code for c in o.conceptos] == ["MO-HOJ", "VAL-OTRO"], f"conceptos {[c.item_code for c in o.conceptos]}")


@caso
def flujo_completo_particular_con_contabilidad():
    recibir_inventario("MAT-BASE", 5, 600)
    o = orden(placas="REG3", checklist_calidad_ok=1, recibido_por="Cliente", fecha_entrega=now_datetime())
    valuacion_manual(o)
    o.append("conceptos", {"item_code": "MAT-BASE", "qty": 1})
    o.save()
    q = documentos.crear_cotizacion(o.name)[0]
    enviar("Quotation", q)
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    verifica(flt(so.grand_total) == flt((900 + 250 + 950) * 1.16, 2), f"orden de venta {so.grand_total}")
    pagar(o, 1000)
    o.reload()
    verifica(flt(o.saldo_pendiente) == flt(so.grand_total - 1000, 2), f"saldo tras anticipo {o.saldo_pendiente}")
    si = enviar("Sales Invoice", documentos.crear_facturas(o.name)[0])
    verifica(si.update_stock and si.advances and flt(si.advances[0].allocated_amount) == 1000, "anticipo o inventario no aplicados")
    asiento = gl(si.name)
    cxc, costo, inventario = cuentas_de(si)
    verifica(asiento.get(cxc) == flt(si.grand_total), f"CxC {asiento}")
    verifica(asiento.get("IVA") == -flt(si.total_taxes_and_charges), f"IVA {asiento}")
    verifica(asiento.get(costo) == 600 and asiento.get(inventario) == -600, f"costo {asiento}")
    pagar(o)
    o.reload()
    verifica(o.facturado and flt(o.saldo_pendiente) == 0, f"facturado={o.facturado} saldo={o.saldo_pendiente}")

    o = avanza(o, "Enviar a Recepción", "Completar", "Enviar a Carrocería")
    retrocede_inicio(o, "Carrocería", 3)
    o = avanza(o, "Completar", "Enviar a Preparación", "Anular", "Enviar a Pintura", "Completar",
               "Enviar a Armado", "Completar", "Enviar a Pulido", "Completar", "Enviar a Control de calidad",
               "Retrabajo a Pintura", "Completar", "Enviar a Armado", "Completar", "Enviar a Pulido", "Completar",
               "Enviar a Control de calidad", "Completar", "Enviar a Lavado", "Completar", "Enviar a Entrega",
               "Completar", "Enviar a Cobro", "Completar", "Enviar a Facturación", "Completar")
    verifica(o.workflow_state == "Facturación - Completado" and o.docstatus == 1, f"final {o.workflow_state} {o.docstatus}")
    verifica(o.estatus == conf.ESTATUS_TERMINADO, f"estatus al terminar: {o.estatus}")
    estados = {p.paso: p.estado for p in o.pasos}
    verifica(estados["Recolección"] == "Anulado" and estados["Preparación"] == "Anulado"
             and estados["Pintura"] == "Completado", f"pasos {estados}")
    verifica(frappe.db.get_value("Project", o.proyecto, "status") == "Completed", "el proyecto no quedó Completed")
    verifica(flt(o.costo_mano_obra) >= 450, f"mano de obra de Carrocería no registrada ({o.costo_mano_obra})")
    verifica(flt(o.costo_materiales) == 600, f"costo de materiales {o.costo_materiales}")


@caso
def cancelar_y_reactivar_hyp():
    o = orden(tipo_flujo="Agencia", requiere_recoleccion=1, cliente=cliente("Agencia", "Agencia"))
    o = avanza(o, "Programar Recolección")
    verifica(o.workflow_state == "Recolección - En Proceso", o.workflow_state)
    o = avanza(o, "Cancelar")
    verifica(o.pasos[0].estado == "Anulado", "Cancelar debe anular el paso en curso")
    verifica(o.estatus == conf.ESTATUS_CANCELADO, f"estatus al cancelar: {o.estatus}")
    o = avanza(o, "Reactivar")
    verifica(o.estatus == conf.ESTATUS_ACTIVO, f"estatus al reactivar: {o.estatus}")
    verifica(o.workflow_state == conf.ESTADO_INICIAL and not any(p.estado for p in o.pasos), "Reactivar no limpió los pasos")


@caso
def aseguradora_dos_facturas():
    o = orden(tipo_flujo="Aseguradora", aseguradora=cliente("Aseguradora", "Aseguradora"), deducible=2320,
              conceptos=[{"item_code": "MO-HOJ", "qty": 10}, {"item_code": "MO-PINT", "qty": 6}])
    verifica(flt(o.saldo_pendiente) == 2320, f"saldo esperado = deducible ({o.saldo_pendiente})")
    sos = documentos.crear_ordenes_venta(o.name)
    verifica(len(sos) == 2, f"se esperaban 2 órdenes de venta ({sos})")
    for so in sos:
        enviar("Sales Order", so)
    total = sum(flt(enviar("Sales Invoice", si).grand_total) for si in documentos.crear_facturas(o.name))
    verifica(flt(total, 2) == flt(7200 * 1.16, 2), f"suma de facturas {total}")
    pagar(o, deducible=1)
    o.reload()
    verifica(o.facturado and flt(o.saldo_pendiente) == 0, f"deducible pendiente {o.saldo_pendiente}")


@caso
def agencia_factura_al_cliente():
    agencia = cliente("Agencia Factura", "Agencia")
    o = orden(tipo_flujo="Agencia", cliente=agencia, conceptos=[{"item_code": "SRV-LAV", "qty": 1}])
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    verifica(so.customer == agencia and so.project == o.proyecto, f"orden de venta a {so.customer}")


def pagar_factura(si, monto=None, **campos):
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

    pe = get_payment_entry("Sales Invoice", si)
    if monto:
        pe.paid_amount = pe.received_amount = monto
        pe.references[0].allocated_amount = monto
    pe.reference_no, pe.reference_date = "REG", nowdate()
    pe.update(campos)
    pe.insert()
    pe.submit()
    return pe


def orden_con_venta(agencia, conceptos):
    o = orden(tipo_flujo="Agencia", cliente=agencia, conceptos=conceptos)
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    o.reload()
    return o


@caso
def factura_de_varias_ordenes():
    agencia = cliente("Agencia Masiva", "Agencia")
    o1 = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 2}])
    o2 = orden_con_venta(agencia, [{"item_code": "MO-PINT", "qty": 3}])
    o3 = orden_con_venta(agencia, [{"item_code": "SRV-LAV", "qty": 1}])
    pagar(o2, 500)  # anticipo de una de las órdenes
    otra = orden_con_venta(cliente("Otra Agencia", "Agencia"), [{"item_code": "SRV-LAV", "qty": 1}])

    bloquea(lambda: documentos.facturar_ordenes([o1.name]), "al menos dos")
    bloquea(lambda: documentos.facturar_ordenes([o1.name, otra.name]), "mismo")
    sin_venta = orden(tipo_flujo="Agencia", cliente=agencia, conceptos=[{"item_code": "SRV-LAV", "qty": 1}])
    bloquea(lambda: documentos.facturar_ordenes([o1.name, sin_venta.name]), "orden de venta enviada")

    nombre = documentos.facturar_ordenes(frappe.as_json([o1.name, o2.name, o3.name]))
    si = frappe.get_doc("Sales Invoice", nombre)
    verifica(not si.orden_taller and si.ordenes_taller == ", ".join([o1.name, o2.name, o3.name]),
             f"encabezado {si.orden_taller!r} / {si.ordenes_taller!r}")
    verifica({i.orden_taller for i in si.items} == {o1.name, o2.name, o3.name}, "renglones sin su orden")
    verifica(all(i.project == frappe.db.get_value("Orden Taller", i.orden_taller, "proyecto") for i in si.items),
             "cada renglón debe llevar el proyecto de su orden")
    verifica(len(si.taxes) == 1, f"impuestos duplicados: {len(si.taxes)} renglones")
    suma_so = sum(flt(frappe.db.get_value("Sales Order", o.orden_venta, "grand_total")) for o in (o1, o2, o3))
    verifica(abs(flt(si.grand_total) - suma_so) <= 0.02, f"total {si.grand_total} vs órdenes de venta {suma_so}")
    verifica(sum(flt(a.allocated_amount) for a in si.advances) == 500, "no tomó el anticipo de la orden 2")
    bloquea(lambda: documentos.facturar_ordenes([o1.name, o3.name]), "ya tiene la factura")
    si.submit()

    ordenes = [frappe.get_doc("Orden Taller", o.name) for o in (o1, o2, o3)]
    verifica(all(o.factura_venta == si.name and o.facturado and o.folio_factura == si.name for o in ordenes),
             "las órdenes no quedaron ligadas a la factura")
    verifica(abs(sum(flt(o.monto_total) for o in ordenes) - flt(si.grand_total)) <= 0.03,
             f"suma de órdenes {[o.monto_total for o in ordenes]} vs factura {si.grand_total}")
    verifica(abs(flt(ordenes[0].ingresos) - flt(o1.subtotal)) <= 0.01, f"ingresos de la orden 1 {ordenes[0].ingresos}")
    verifica(flt(ordenes[1].monto_pagado) > flt(ordenes[0].monto_pagado),
             "el anticipo de la orden 2 debe notarse (se reparte en proporción)")
    verifica(all(o.estado_cobro == documentos.COBRO_CXC for o in ordenes), f"{[o.estado_cobro for o in ordenes]}")

    pagar_factura(si.name)
    ordenes = [frappe.get_doc("Orden Taller", o.name) for o in (o1, o2, o3)]
    verifica(all(o.estado_cobro == documentos.COBRO_COBRADO and flt(o.por_cobrar) == 0 for o in ordenes),
             f"tras pagar: {[(o.estado_cobro, o.por_cobrar) for o in ordenes]}")

    from taller.erp import limpieza
    verifica(si.name in dict(limpieza.objetivos([o1.name]))["Sales Invoice"],
             "la limpieza no encuentra la factura de varias órdenes")


def preparar_cfdi(company, *clientes):
    """Emisor con el PAC simulado y los datos fiscales (ficticios) de clientes y artículos."""
    regimen = frappe.db.get_value("Regimen Fiscal SAT", {})
    iva = frappe.db.get_value("Sales Taxes and Charges", {
        "parent": documentos.plantilla_impuestos(company), "parenttype": "Sales Taxes and Charges Template"}, "account_head")
    frappe.db.set_value("Company", company, "tax_id", "EKU9003173C9")
    nombre = frappe.db.get_value("Emisor CFDI", {"company": company})
    emisor = frappe.get_doc("Emisor CFDI", nombre) if nombre else frappe.new_doc("Emisor CFDI")
    emisor.update({"company": company, "activo": 1, "rfc": "EKU9003173C9", "nombre_fiscal": "ESCUELA KEMPER URGATE",
                   "regimen_fiscal": regimen, "lugar_expedicion": "01000", "cuenta_iva_trasladado": iva,
                   "pac": "Simulado", "ambiente": "Pruebas", "timbrar_al_enviar": 0,
                   "certificado": None, "llave": None})  # el CSD del sitio es de otro RFC
    emisor.save()
    for c in clientes:
        frappe.db.set_value("Customer", c, {"tax_id": "URE180429TM6", "regimen_fiscal": regimen,
                                            "codigo_postal_fiscal": "01000",
                                            "uso_cfdi": frappe.db.get_value("Uso CFDI SAT", {})})
    clave = frappe.db.get_value("Clave Producto SAT", {}) or frappe.get_doc(
        {"doctype": "Clave Producto SAT", "clave": "78181500", "descripcion": "Mantenimiento de vehículos"}).insert().name
    for item in ("MO-HOJ", "DEDUCIBLE"):
        frappe.db.set_value("Item", item, "clave_producto_sat", clave)
        uom = frappe.db.get_value("Item", item, "stock_uom")
        if not frappe.db.get_value("UOM", uom, "clave_unidad_sat"):
            frappe.db.set_value("UOM", uom, "clave_unidad_sat", frappe.db.get_value("Clave Unidad SAT", {}))
    frappe.clear_document_cache("Company", company)


def enviar_con_cfdi(nombre):
    si = frappe.get_doc("Sales Invoice", nombre)
    si.update({"uso_cfdi": frappe.db.get_value("Uso CFDI SAT", {}), "metodo_pago_sat": "PPD"})
    si.submit()
    return si


def cfdi_de(o):
    return tuple(frappe.db.get_value("Orden Taller", o.name, [
        "estado_cfdi", "uuid_cfdi", "estado_cfdi_deducible", "uuid_cfdi_deducible"]))


@caso
def cfdi_en_la_orden():
    """El estado del CFDI y el UUID de cada factura llegan a la orden al timbrar y cancelar."""
    from unittest.mock import patch

    from taller.patches.v0_16 import cfdi_en_la_orden as parche

    if "cfdi_mx" not in frappe.get_installed_apps():
        return
    from cfdi_mx import timbrado

    aseguradora = cliente("Aseguradora CFDI", "Aseguradora")
    o = orden(tipo_flujo="Aseguradora", aseguradora=aseguradora, deducible=1160,
              conceptos=[{"item_code": "MO-HOJ", "qty": 10}])
    preparar_cfdi(o.company, aseguradora, o.cliente)
    for so in documentos.crear_ordenes_venta(o.name):
        enviar("Sales Order", so)
    documentos.crear_facturas(o.name)
    verifica(cfdi_de(o) == (None, None, None, None), f"con la factura en borrador no hay CFDI: {cfdi_de(o)}")
    o.reload()
    factura, deducible = enviar_con_cfdi(o.factura_venta), enviar_con_cfdi(o.factura_deducible)
    verifica(cfdi_de(o) == ("Sin timbrar", None, "Sin timbrar", None), f"al enviar: {cfdi_de(o)}")

    abierta = frappe.get_doc("Orden Taller", o.name)  # formulario abierto antes de timbrar
    uuid = timbrado.timbrar_factura(factura.name)
    verifica(uuid and cfdi_de(o) == ("Timbrado", uuid, "Sin timbrar", None), f"al timbrar una: {cfdi_de(o)}")
    abierta.nota_cobranza = "REG"
    abierta.save()
    verifica(cfdi_de(o)[:2] == ("Timbrado", uuid), "guardar un formulario viejo borró el UUID")
    uuid_d = timbrado.timbrar_factura(deducible.name)
    verifica(uuid_d != uuid and cfdi_de(o) == ("Timbrado", uuid, "Timbrado", uuid_d), f"las dos: {cfdi_de(o)}")

    # El parche llena las órdenes que ya tenían facturas timbradas
    frappe.db.set_value("Orden Taller", o.name, {"estado_cfdi": None, "uuid_cfdi": None})
    parche.execute()
    verifica(cfdi_de(o)[:2] == ("Timbrado", uuid), "el parche no llenó el CFDI")

    estado = timbrado.cancelar_cfdi(factura.name, "02")
    verifica(cfdi_de(o) == (estado, uuid, "Timbrado", uuid_d), f"al cancelar el CFDI: {cfdi_de(o)}")
    if estado == "Cancelado":
        frappe.get_doc("Sales Invoice", factura.name).cancel()
        verifica(cfdi_de(o)[:2] == ("Cancelado", uuid), f"factura cancelada: {cfdi_de(o)}")
        documentos.crear_facturas(o.name)
        verifica(cfdi_de(o)[:2] == (None, None), f"la factura nueva aún no tiene CFDI: {cfdi_de(o)}")

    # Factura de varias órdenes: el mismo UUID en todas
    agencia = cliente("Agencia CFDI", "Agencia")
    preparar_cfdi(o.company, agencia)
    a1, a2 = (orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": q}]) for q in (1, 3))
    junta = enviar_con_cfdi(documentos.facturar_ordenes([a1.name, a2.name]))
    uuid_j = timbrado.timbrar_factura(junta.name)
    verifica(cfdi_de(a1)[:2] == cfdi_de(a2)[:2] == ("Timbrado", uuid_j), f"varias órdenes: {cfdi_de(a1)} {cfdi_de(a2)}")

    # Sin la app cfdi_mx los campos quedan vacíos
    a1.reload()
    meta = frappe.get_meta("Sales Invoice")
    with patch.object(type(meta), "has_field", lambda self, campo: False):
        documentos.calcular_cfdi(a1)
    verifica(not a1.estado_cfdi and not a1.uuid_cfdi, "sin cfdi_mx debe quedar vacío")


@caso
def sello_del_cfdi():
    """Con CSD (autofirmado) la factura y el complemento de pago salen sellados; el emisor revisa el certificado."""
    import importlib.util

    if "cfdi_mx" not in frappe.get_installed_apps() or not importlib.util.find_spec("cfdi_mx.comprobante.csd_prueba"):
        return
    from lxml import etree

    from cfdi_mx import timbrado
    from cfdi_mx.comprobante import csd_prueba, sello

    def xml(uuid):
        url = frappe.db.get_value("Comprobante CFDI", {"uuid": uuid}, "xml")
        contenido = frappe.get_doc("File", {"file_url": url}).get_content()
        return etree.fromstring(contenido.encode() if isinstance(contenido, str) else contenido)

    agencia = cliente("Agencia Sello", "Agencia")
    o = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 2}])
    preparar_cfdi(o.company, agencia)
    numero = csd_prueba.instalar(o.company)
    emisor = frappe.get_doc("Emisor CFDI", {"company": o.company})
    verifica(numero == emisor.no_certificado == csd_prueba.NO_CERTIFICADO, f"número del CSD: {numero}")
    bloquea(lambda: csd_prueba.instalar(o.company), "ya tiene un CSD")

    si = enviar_con_cfdi(documentos.crear_facturas(o.name)[0])
    factura = xml(timbrado.timbrar_factura(si.name))
    verifica(factura.get("NoCertificado") == numero and sello.verificar_comprobante(factura), "sello de la factura")
    complemento = xml(timbrado.timbrar_pago(pagar_factura(si.name, 100, forma_pago_sat="03").name))
    verifica(complemento.get("TipoDeComprobante") == "P" and sello.verificar_comprobante(complemento), "sello del complemento")

    # Lo que el emisor no acepta
    def con(**cambios):
        doc = frappe.get_doc("Emisor CFDI", emisor.name)
        doc.update(cambios)
        return doc.save

    def archivo(nombre, contenido, privado=1):
        return frappe.get_doc({"doctype": "File", "file_name": nombre, "content": contenido,
                               "is_private": privado}).insert().file_url

    def csd(rfc, **opciones):
        cer, key, contrasena = csd_prueba.generar(rfc, "REG", **opciones)
        return {"certificado": archivo("reg.cer", cer), "llave": archivo("reg.key", key), "contrasena_llave": contrasena}

    bloquea(con(ambiente="Producción"), "no sirve en ambiente Producción")
    bloquea(con(contrasena_llave="otra"), "No se pudo abrir la llave")
    bloquea(con(**csd("URE180429TM6")), "El CSD es del RFC URE180429TM6")
    bloquea(con(**csd("EKU9003173C9", sucursal=None)), "es de una e.firma")
    bloquea(con(llave=archivo("reg_publica.key", b"x", privado=0)), "como privados")
    con(**csd("EKU9003173C9"))()


@caso
def publico_en_general():
    """RFC genérico: factura individual con el nombre del cliente, o varias juntas en una factura global."""
    from frappe.utils import add_days

    if "cfdi_mx" not in frappe.get_installed_apps() or not frappe.db.exists("DocType", "Factura Global CFDI"):
        return
    from lxml import etree

    from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

    from cfdi_mx import timbrado
    from cfdi_mx.cfdi.doctype.factura_global_cfdi.factura_global_cfdi import periodo

    ns = {"c": "http://www.sat.gob.mx/cfd/4"}

    def xml(uuid):
        url = frappe.db.get_value("Comprobante CFDI", {"uuid": uuid}, "xml")
        contenido = frappe.get_doc("File", {"file_url": url}).get_content()
        return etree.fromstring(contenido.encode() if isinstance(contenido, str) else contenido)

    def venta(c, qty, **campos):
        o = orden(cliente=c, conceptos=[{"item_code": "MO-HOJ", "qty": qty}])
        enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
        o.reload()
        si = frappe.get_doc("Sales Invoice", documentos.crear_facturas(o.name)[0])
        si.update({"metodo_pago_sat": "PUE", "forma_pago_sat": "01", "uso_cfdi": None, **campos})
        si.submit()
        return o, si

    verifica([str(d) for f in ("2026-12-16", "2026-02-10") for p in ("01 Diario", "02 Semanal", "03 Quincenal", "04 Mensual")
              for d in periodo(p, f)] == [
        "2026-12-16", "2026-12-16", "2026-12-14", "2026-12-20", "2026-12-16", "2026-12-31", "2026-12-01", "2026-12-31",
        "2026-02-10", "2026-02-10", "2026-02-09", "2026-02-15", "2026-02-01", "2026-02-15", "2026-02-01", "2026-02-28"], "periodos")

    ana, luis, general, otro = (cliente(n) for n in ("Ana Genérica", "Luis Genérico", "Mostrador", "Con RFC"))
    company = frappe.defaults.get_global_default("company")
    preparar_cfdi(company, otro)
    for c in (ana, luis, general):
        frappe.db.set_value("Customer", c, "tax_id", "xaxx010101000 ")
    frappe.db.set_value("Customer", general, "nombre_fiscal", "Público en General")

    # Individual: sin régimen ni código postal del cliente; el SAT los fija
    _, si = venta(ana, 1)
    verifica(si.uso_cfdi == "S01", f"uso CFDI: {si.uso_cfdi}")
    r = xml(timbrado.timbrar_factura(si.name))
    receptor = dict(r.find("c:Receptor", ns).attrib)
    verifica(receptor == {"Rfc": "XAXX010101000", "Nombre": "REG ANA GENÉRICA", "DomicilioFiscalReceptor": "01000",
                          "RegimenFiscalReceptor": "616", "UsoCFDI": "S01"}, f"receptor: {receptor}")
    verifica(r.find("c:InformacionGlobal", ns) is None, "la individual no lleva InformacionGlobal")

    # Global del día: junta las que siguen sin timbrar
    o1, f1 = venta(ana, 2)
    _, f2 = venta(luis, 4, forma_pago_sat="03")
    _, f3 = venta(general, 1)
    _, ppd = venta(luis, 1, metodo_pago_sat="PPD")
    _, ajena = venta(otro, 1, uso_cfdi=frappe.db.get_value("Uso CFDI SAT", {}))
    bloquea(lambda: timbrado.timbrar_factura(f3.name), "va en una Factura Global CFDI")
    g = frappe.get_doc({"doctype": "Factura Global CFDI", "company": company, "periodicidad": "01 Diario", "fecha": nowdate()})
    g.insert()
    g.traer()
    mias = {f1.name, f2.name, f3.name}
    traidas = {f.factura for f in g.facturas}
    verifica(mias <= traidas and not traidas & {si.name, ppd.name, ajena.name}, f"facturas del día: {traidas}")
    g.set("facturas", [f for f in g.facturas if f.factura in mias])  # sin las del sitio
    g.forma_pago_sat = None
    g.save()
    verifica(g.forma_pago_sat == "03", f"forma de pago de mayor importe: {g.forma_pago_sat}")
    verifica(abs(g.total - sum(flt(f.grand_total) for f in (f1, f2, f3))) < 0.01, f"total: {g.total}")

    def con(factura, **campos):
        doc = frappe.get_doc("Factura Global CFDI", g.name)
        doc.append("facturas", {"factura": factura})
        doc.update(campos)
        return doc.save

    bloquea(con(si.name), "ya está timbrada")
    bloquea(con(ppd.name), "es PPD")
    bloquea(con(ajena.name), "RFC genérico")
    bloquea(con(f1.name), "está repetida")
    bloquea(con(f1.name, fecha=add_days(nowdate(), -1)), "es de otro periodo")

    def devolucion(factura, **campos):
        nc = make_sales_return(factura)
        nc.update({"metodo_pago_sat": "PUE", "forma_pago_sat": "01", **campos})
        return nc

    g.submit()
    bloquea(lambda: timbrado.timbrar_factura(f1.name), "está en la factura global")
    antes = devolucion(f3.name)
    antes.submit()
    bloquea(lambda: timbrado.timbrar_factura(antes.name), "no tiene un CFDI timbrado")
    frappe.get_doc("Sales Invoice", antes.name).cancel()
    bloquea(lambda: frappe.get_doc("Sales Invoice", f1.name).cancel(), "está en la factura global")
    g2 = frappe.get_doc({"doctype": "Factura Global CFDI", "company": company, "periodicidad": "04 Mensual",
                         "fecha": nowdate(), "facturas": [{"factura": f1.name}]})
    bloquea(g2.insert, "ya está en la factura global")

    uuid = timbrado.timbrar_global(g.name)
    r = xml(uuid)
    info, hoy = dict(r.find("c:InformacionGlobal", ns).attrib), nowdate()
    verifica(info == {"Periodicidad": "01", "Meses": hoy[5:7], "Año": hoy[:4]}, f"InformacionGlobal: {info}")
    verifica(r.find("c:Receptor", ns).get("Nombre") == "PUBLICO EN GENERAL", "receptor de la global")
    conceptos = [(c.get("NoIdentificacion"), c.get("ClaveProdServ"), c.get("ClaveUnidad"), c.get("Descripcion"))
                 for c in r.findall("c:Conceptos/c:Concepto", ns)]
    verifica(sorted(conceptos) == [(n, "01010101", "ACT", "Venta") for n in sorted(mias)], f"conceptos: {conceptos}")
    verifica(abs(flt(r.get("Total")) - g.total) < 0.04, f"total del CFDI: {r.get('Total')} y {g.total}")
    verifica(cfdi_de(o1)[:2] == ("Timbrado", uuid), f"la orden muestra la global: {cfdi_de(o1)}")
    bloquea(lambda: timbrado.cancelar_cfdi(f1.name, "02"), "cancela el CFDI desde ahí")
    bloquea(lambda: timbrado.descargar_pdf("Sales Invoice", f1.name), "se imprime desde ahí")
    bloquea(lambda: frappe.get_doc("Factura Global CFDI", g.name).cancel(), "CFDI vigente")

    # Nota de crédito de una venta en la global (guía del CFDI global, apéndice 2)
    bloquea(devolucion(f2.name, metodo_pago_sat="PPD").submit, "Método de pago PUE")
    nc = devolucion(f2.name)
    nc.insert()
    verifica(not nc.factura_global and not nc.uuid_cfdi and nc.uso_cfdi == "G02",
             f"la devolución: global {nc.factura_global}, uuid {nc.uuid_cfdi}, uso {nc.uso_cfdi}")
    nc.submit()
    r = xml(timbrado.timbrar_factura(nc.name))
    cabecera = {k: r.get(k) for k in ("TipoDeComprobante", "MetodoPago", "FormaPago")}
    verifica(cabecera == {"TipoDeComprobante": "E", "MetodoPago": "PUE", "FormaPago": "01"}, f"nota: {cabecera}")
    receptor = dict(r.find("c:Receptor", ns).attrib)
    verifica(receptor == {"Rfc": "XAXX010101000", "Nombre": "PUBLICO EN GENERAL", "DomicilioFiscalReceptor": "01000",
                          "RegimenFiscalReceptor": "616", "UsoCFDI": "G02"}, f"receptor de la nota: {receptor}")
    rel = r.find("c:CfdiRelacionados", ns)
    verifica((rel.get("TipoRelacion"), rel.find("c:CfdiRelacionado", ns).get("UUID")) == ("01", uuid),
             "la nota se relaciona con la global")
    verifica(r.find("c:InformacionGlobal", ns) is None, "la nota no lleva InformacionGlobal")
    conceptos = [(c.get("NoIdentificacion"), c.get("ClaveProdServ"), c.get("ClaveUnidad"))
                 for c in r.findall("c:Conceptos/c:Concepto", ns)]
    verifica(conceptos == [(f2.name, "84111506", "ACT")], f"conceptos de la nota: {conceptos}")
    verifica(abs(flt(r.get("Total")) - abs(flt(nc.grand_total))) < 0.01, f"total de la nota: {r.get('Total')}")
    bloquea(lambda: timbrado.cancelar_cfdi_global(g.name, "02"), "notas de crédito timbradas")
    timbrado.cancelar_cfdi(nc.name, "02")

    # Cancelada la global, sus facturas quedan libres para timbrarse solas
    timbrado.cancelar_cfdi_global(g.name, "02")
    verifica(cfdi_de(o1)[0] == "Cancelado", f"CFDI global cancelado: {cfdi_de(o1)}")
    frappe.get_doc("Factura Global CFDI", g.name).cancel()
    libre = frappe.db.get_value("Sales Invoice", f1.name, ["estado_cfdi", "uuid_cfdi", "factura_global"])
    verifica(tuple(libre) == ("Sin timbrar", None, None), f"facturas sueltas: {libre}")
    verifica(timbrado.timbrar_factura(f1.name) == cfdi_de(o1)[1], "timbrarla sola después de la global")

    # Nota de crédito de la factura individual: uso G02 (devoluciones), relacionada con la factura
    uuid_si = frappe.db.get_value("Sales Invoice", si.name, "uuid_cfdi")
    nc = make_sales_return(si.name)
    nc.update({"metodo_pago_sat": "PUE", "forma_pago_sat": "01"})
    nc.submit()
    verifica(nc.uso_cfdi == "G02", f"uso de la nota individual: {nc.uso_cfdi}")
    r = xml(timbrado.timbrar_factura(nc.name))
    receptor = dict(r.find("c:Receptor", ns).attrib)
    verifica(receptor == {"Rfc": "XAXX010101000", "Nombre": "REG ANA GENÉRICA", "DomicilioFiscalReceptor": "01000",
                          "RegimenFiscalReceptor": "616", "UsoCFDI": "G02"}, f"receptor de la nota individual: {receptor}")
    rel = r.find("c:CfdiRelacionados", ns)
    verifica((rel.get("TipoRelacion"), rel.find("c:CfdiRelacionado", ns).get("UUID")) == ("01", uuid_si),
             "la nota individual se relaciona con su factura")


@caso
def pdf_del_cfdi():
    """El PDF de la factura y del complemento salen del XML timbrado; sin timbrar no hay PDF."""
    import importlib.util
    import io as _io

    if "cfdi_mx" not in frappe.get_installed_apps() or not importlib.util.find_spec("cfdi_mx.comprobante.impresion"):
        return
    from pypdf import PdfReader

    from cfdi_mx import timbrado

    def texto(doctype, nombre):
        timbrado.descargar_pdf(doctype, nombre)
        r = frappe.local.response
        verifica(r.type == "pdf" and r.filecontent.startswith(b"%PDF"), f"no es un PDF: {r.type}")
        return " ".join(" ".join(p.extract_text() for p in PdfReader(_io.BytesIO(r.filecontent)).pages).split())

    agencia = cliente("Agencia PDF", "Agencia")
    o = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 2}])
    preparar_cfdi(o.company, agencia)
    si = enviar_con_cfdi(documentos.crear_facturas(o.name)[0])
    bloquea(lambda: timbrado.descargar_pdf("Sales Invoice", si.name), "no está timbrado")
    bloquea(lambda: timbrado.descargar_pdf("Customer", agencia), "no tiene CFDI")
    try:
        uuid = timbrado.timbrar_factura(si.name)
        # Cambiar el cliente después de timbrar no cambia lo impreso
        frappe.db.set_value("Customer", agencia, "tax_id", "XAXX010101000")
        t = texto("Sales Invoice", si.name)
        for esperado in (uuid, "URE180429TM6", f"{flt(si.grand_total):,.2f}", "SIN VALIDEZ FISCAL", "representación impresa de un CFDI"):
            verifica(esperado in t, f"falta {esperado!r} en el PDF de la factura: {t[:600]}")
        frappe.db.set_value("Customer", agencia, "tax_id", "URE180429TM6")
        pe = pagar_factura(si.name, 100, forma_pago_sat="03")
        uuid_p = timbrado.timbrar_pago(pe.name)
        t = texto("Payment Entry", pe.name)
        verifica(uuid_p in t and uuid in t and "CIEN PESOS 00/100 M.N." in t, f"PDF del complemento: {t[:600]}")
        timbrado.cancelar_cfdi_pago(pe.name, "02")
        verifica("CFDI CANCELADO" in texto("Payment Entry", pe.name), "el PDF de un CFDI cancelado debe decirlo")
    finally:
        for clave in ("type", "filename", "filecontent"):
            frappe.local.response.pop(clave, None)


@caso
def complemento_de_pago():
    """Cobros de facturas PPD: complemento de pago por parcialidad, en orden, y su cancelación."""
    if "cfdi_mx" not in frappe.get_installed_apps() or not frappe.db.exists("DocType", "Documento Pagado CFDI"):
        return
    from cfdi_mx import timbrado
    from cfdi_mx.comprobante import xml40

    def estado(pe):
        return frappe.db.get_value("Payment Entry", pe.name, "estado_cfdi")

    def renglones(pe):
        c = frappe.get_doc("Comprobante CFDI", frappe.db.get_value("Payment Entry", pe.name, "comprobante_cfdi"))
        verifica(c.tipo == "P" and c.xml, f"comprobante: {c.tipo} {c.xml}")
        return [(d.factura, d.parcialidad, flt(d.saldo_anterior), flt(d.importe_pagado), flt(d.saldo_insoluto))
                for d in c.documentos]

    agencia = cliente("Agencia PPD", "Agencia")
    o = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 10}])
    preparar_cfdi(o.company, agencia)
    si = enviar_con_cfdi(documentos.crear_facturas(o.name)[0])
    total, spei = flt(si.grand_total), {"forma_pago_sat": "03"}
    bloquea(lambda: pagar_factura(si.name, 1000, forma_pago_sat="", mode_of_payment=""), "forma de pago SAT")
    p1 = pagar_factura(si.name, 1000, **spei)
    verifica(estado(p1) == "Sin timbrar", f"al enviar el cobro de una PPD: {estado(p1)}")
    verifica(timbrado.pago_requiere_complemento(p1.name), "el cobro de una PPD lleva complemento")
    bloquea(lambda: timbrado.timbrar_pago(p1.name), "Timbra primero la factura")
    timbrado.timbrar_factura(si.name)

    # En orden, con parcialidad y saldos encadenados
    p2 = pagar_factura(si.name, 500.55, **spei)
    bloquea(lambda: timbrado.timbrar_pago(p2.name), f"complemento del cobro {p1.name}")
    uuid = timbrado.timbrar_pago(p1.name)
    verifica(uuid and estado(p1) == "Timbrado", f"complemento 1: {estado(p1)}")
    bloquea(lambda: timbrado.timbrar_pago(p1.name), "ya está timbrado")
    timbrado.timbrar_pago(p2.name)
    s1, s2 = flt(total - 1000, 2), flt(total - 1500.55, 2)
    verifica(renglones(p1) == [(si.name, 1, total, 1000, s1)], f"parcialidad 1: {renglones(p1)}")
    verifica(renglones(p2) == [(si.name, 2, s1, 500.55, s2)], f"parcialidad 2: {renglones(p2)}")
    url = frappe.db.get_value("Comprobante CFDI", {"uuid": uuid}, "xml")
    verifica(xml40.timbre_fiscal(frappe.get_doc("File", {"file_url": url}).get_content())["uuid"] == uuid, "XML del complemento")

    # Con complementos vigentes no se cancela ni el cobro ni el CFDI de la factura
    bloquea(lambda: frappe.get_doc("Payment Entry", p1.name).cancel(), "complemento de pago vigente")
    bloquea(lambda: timbrado.cancelar_cfdi(si.name, "02"), "complementos de pago vigentes")

    # Cancelado el complemento, el cobro se puede volver a timbrar o cancelar
    timbrado.cancelar_cfdi_pago(p2.name, "02")
    verifica(estado(p2) == "Cancelado", f"al cancelar: {estado(p2)}")
    timbrado.timbrar_pago(p2.name)
    verifica(renglones(p2) == [(si.name, 2, s1, 500.55, s2)], f"vuelto a timbrar: {renglones(p2)}")
    p3 = pagar_factura(si.name, **spei)
    timbrado.timbrar_pago(p3.name)
    verifica(renglones(p3)[0][1:] == (3, s2, s2, 0), f"liquidación: {renglones(p3)}")
    for p in (p3, p2, p1):
        timbrado.cancelar_cfdi_pago(p.name, "02")
        frappe.get_doc("Payment Entry", p.name).cancel()
    timbrado.cancelar_cfdi(si.name, "02")

    # Un cobro que paga una PPD y una PUE: solo entra la PPD
    ppd, pue = (documentos.crear_facturas(orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": q}]).name)[0]
                for q in (1, 2))
    ppd = enviar_con_cfdi(ppd)
    pue = frappe.get_doc("Sales Invoice", pue)
    pue.update({"uso_cfdi": ppd.uso_cfdi, "metodo_pago_sat": "PUE", "forma_pago_sat": "03"})
    pue.submit()
    timbrado.timbrar_factura(ppd.name)
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
    pe = get_payment_entry("Sales Invoice", ppd.name)
    pe.append("references", {"reference_doctype": "Sales Invoice", "reference_name": pue.name,
                             "allocated_amount": pue.grand_total})
    pe.paid_amount = pe.received_amount = flt(ppd.grand_total) + flt(pue.grand_total)
    pe.update({"reference_no": "REG", "reference_date": nowdate(), "forma_pago_sat": "03"})
    pe.insert().submit()
    timbrado.timbrar_pago(pe.name)
    verifica([r[0] for r in renglones(pe)] == [ppd.name], f"solo la PPD: {renglones(pe)}")
    solo_pue = pagar_factura(enviar_pue(agencia).name, **spei)
    verifica(not estado(solo_pue) and not timbrado.pago_requiere_complemento(solo_pue.name), "una PUE no lleva complemento")
    bloquea(lambda: timbrado.timbrar_pago(solo_pue.name), "no paga ninguna factura PPD")

    # Anticipo contra la orden de venta: se marca al enviar la factura PPD que lo aplica
    o = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 4}])
    anticipo = pagar(o, 300)
    verifica(not estado(anticipo), "un anticipo sin factura aún no lleva complemento")
    frappe.db.set_value("Payment Entry", anticipo.name, "forma_pago_sat", "03")
    o.reload()
    factura = enviar_con_cfdi(documentos.crear_facturas(o.name)[0])
    verifica(estado(anticipo) == "Sin timbrar", f"anticipo aplicado a una PPD: {estado(anticipo)}")
    timbrado.timbrar_factura(factura.name)
    timbrado.timbrar_pago(anticipo.name)
    verifica(renglones(anticipo)[0][:2] == (factura.name, 1), f"anticipo: {renglones(anticipo)}")


def enviar_pue(agencia):
    si = frappe.get_doc("Sales Invoice", documentos.crear_facturas(
        orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 1}]).name)[0])
    si.update({"uso_cfdi": frappe.db.get_value("Uso CFDI SAT", {}), "metodo_pago_sat": "PUE", "forma_pago_sat": "03"})
    return si.submit()


@caso
def aviso_al_cerrar_sin_timbrar():
    """Completar Facturación avisa (sin bloquear) si alguna factura de la orden no tiene CFDI vigente."""
    if "cfdi_mx" not in frappe.get_installed_apps():
        return
    from cfdi_mx import timbrado

    aviso = "sin CFDI vigente"
    aseguradora = cliente("Aseguradora Aviso", "Aseguradora")

    def cerrar(timbrar):
        """Orden de Aseguradora en Facturación con sus dos facturas enviadas; timbra las indicadas y la cierra."""
        o = orden(tipo_flujo="Aseguradora", aseguradora=aseguradora, deducible=1160,
                  conceptos=[{"item_code": "MO-HOJ", "qty": 10}])
        preparar_cfdi(o.company, aseguradora, o.cliente)
        for so in documentos.crear_ordenes_venta(o.name):
            enviar("Sales Order", so)
        documentos.crear_facturas(o.name)
        frappe.db.set_value("Orden Taller", o.name, "workflow_state", conf.estado("Facturación", conf.EN_PROCESO))
        o.reload()
        bloquea(lambda: avanza(o, "Completar"), "Envía la(s) factura(s)")
        o.reload()
        for campo in ("factura_venta", "factura_deducible"):
            si = enviar_con_cfdi(o.get(campo))
            if campo in timbrar:
                timbrado.timbrar_factura(si.name)
        o.reload()
        avisos()
        o = avanza(o, "Completar")
        verifica(o.docstatus == 1 and o.workflow_state == "Facturación - Completado", f"no debe bloquear: {o.workflow_state}")
        return o, avisos()

    o, mensajes = cerrar([])
    verifica(aviso in mensajes, f"sin timbrar debe avisar: {mensajes}")
    uuid = timbrado.timbrar_factura(o.factura_venta)
    verifica(cfdi_de(o)[:2] == ("Timbrado", uuid), "timbrar después de cerrar debe llegar a la orden")
    verifica(aviso in cerrar(["factura_venta"])[1], "con el deducible sin timbrar debe avisar")
    mensajes = cerrar(["factura_venta", "factura_deducible"])[1]
    verifica(aviso not in mensajes, f"con todo timbrado no debe avisar: {mensajes}")

    # Sin la app cfdi_mx (campos vacíos) no avisa
    regla = next(r for r in conf.REGLAS_EJEMPLO if r["descripcion"] == conf.REGLA_CFDI_TIMBRADO)
    verifica(frappe.safe_eval(regla["condicion"], None, {"doc": frappe._dict()}), "sin cfdi_mx no debe avisar")


@caso
def factura_de_varias_ordenes_se_cancela():
    agencia = cliente("Agencia Cancela", "Agencia")
    o1 = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 1}])
    o2 = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 3}])
    si = enviar("Sales Invoice", documentos.facturar_ordenes([o1.name, o2.name]))
    pagar_factura(si.name, flt(si.grand_total) / 2)
    o1.reload(), o2.reload()
    verifica(abs(flt(o2.monto_pagado) - 3 * flt(o1.monto_pagado)) <= 0.03,
             f"el pago parcial se reparte por importe: {o1.monto_pagado} y {o2.monto_pagado}")
    for pe in frappe.get_all("Payment Entry Reference", {"reference_name": si.name}, pluck="parent"):
        frappe.get_doc("Payment Entry", pe).cancel()
    frappe.get_doc("Sales Invoice", si.name).cancel()
    o1.reload()
    verifica(not o1.facturado and o1.estado_cobro == documentos.COBRO_CXC
             and abs(flt(o1.por_cobrar) - flt(frappe.db.get_value("Sales Order", o1.orden_venta, "grand_total"))) <= 0.01,
             f"tras cancelar: facturado={o1.facturado} {o1.estado_cobro} {o1.por_cobrar}")
    nueva = documentos.facturar_ordenes([o1.name, o2.name])
    verifica(frappe.db.exists("Sales Invoice", nueva), "no se pudo volver a facturar tras cancelar")


@caso
def estado_de_cobro():
    o = orden(conceptos=[{"item_code": "SRV-LAV", "qty": 1}])
    verifica(o.estado_cobro == documentos.COBRO_SIN_VENTA and not flt(o.por_cobrar), f"nueva: {o.estado_cobro}")
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    o.reload()
    verifica(o.estado_cobro == documentos.COBRO_CXC and flt(o.por_cobrar) == flt(so.grand_total),
             f"con orden de venta: {o.estado_cobro} {o.por_cobrar}")
    pagar(o, 100)
    o.reload()
    verifica(o.estado_cobro == documentos.COBRO_CXC and flt(o.por_cobrar) == flt(so.grand_total - 100, 2),
             f"con anticipo: {o.estado_cobro} {o.por_cobrar}")
    pagar(o)
    o.reload()
    verifica(o.estado_cobro == documentos.COBRO_COBRADO and flt(o.por_cobrar) == 0, f"pagada: {o.estado_cobro}")
    o.nota_cobranza = "Pendiente Carmen"
    o.save()
    verifica(frappe.db.get_value("Orden Taller", o.name, "nota_cobranza") == "Pendiente Carmen", "nota de cobranza")

    # Aseguradora: por cobrar suma lo de la aseguradora y el deducible
    a = orden(tipo_flujo="Aseguradora", aseguradora=cliente("Aseguradora CxC", "Aseguradora"), deducible=1160,
              conceptos=[{"item_code": "MO-HOJ", "qty": 10}])
    for nombre in documentos.crear_ordenes_venta(a.name):
        enviar("Sales Order", nombre)
    a.reload()
    verifica(flt(a.por_cobrar) == flt(a.monto_total) and flt(a.saldo_pendiente) == 1160,
             f"aseguradora: por cobrar {a.por_cobrar}, total {a.monto_total}, saldo cliente {a.saldo_pendiente}")
    pagar(a, deducible=1)
    a.reload()
    verifica(a.estado_cobro == documentos.COBRO_CXC and flt(a.saldo_pendiente) == 0,
             "con el deducible pagado sigue por cobrar lo de la aseguradora")


@caso
def fecha_de_deposito():
    from frappe.utils import add_days

    o = orden(conceptos=[{"item_code": "SRV-LAV", "qty": 1}])
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    meta = frappe.get_meta("Payment Entry").get_field(documentos.CAMPO_DEPOSITO)
    verifica(meta and meta.allow_on_submit, "falta fecha_deposito (editable tras enviar) en Payment Entry")
    bloquea(lambda: _pago_con_deposito(o, add_days(nowdate(), -1)), "anterior")
    pe = pagar(o, 100)
    verifica(str(documentos.fecha_de_deposito(pe)) == str(pe.posting_date), "sin depósito cuenta la fecha del pago")
    pe.fecha_deposito = add_days(nowdate(), 3)
    pe.save()
    verifica(str(frappe.db.get_value("Payment Entry", pe.name, "fecha_deposito")) == str(add_days(nowdate(), 3)),
             "no se guardó la fecha de depósito con el pago enviado")
    pe.reload()
    pe.fecha_deposito = add_days(nowdate(), -5)
    bloquea(lambda: pe.save(), "anterior")


def _pago_con_deposito(o, fecha):
    pe = frappe.get_doc(documentos.crear_pago(o.name))
    pe.reference_no, pe.reference_date = "REG", nowdate()
    pe.fecha_deposito = fecha
    pe.insert()


@caso
def formas_de_pago_y_cobro_dividido():
    from taller.erp.configuracion_empresa import GRUPO_EFECTIVO, GRUPO_TARJETA, GRUPO_TRANSFERENCIA

    grupos = dict(frappe.get_all("Mode of Payment", fields=["name", documentos.CAMPO_GRUPO_COBRANZA], as_list=True))
    esperado = {"Cash": GRUPO_EFECTIVO, "Credit Card": GRUPO_TARJETA, "Debit Card": GRUPO_TARJETA,
                "AMEX": GRUPO_TARJETA, "Wire Transfer": GRUPO_TRANSFERENCIA, "Cheque": GRUPO_TRANSFERENCIA}
    verifica(all(grupos.get(f) == g for f, g in esperado.items()), f"grupos de cobranza: {grupos}")

    o = orden(conceptos=[{"item_code": "MO-HOJ", "qty": 2}])
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    bloquea(lambda: documentos.crear_pagos_divididos(o.name, [{"forma_pago": "Cash", "monto": flt(so.grand_total) + 1}]),
            "saldo")
    pagos = documentos.crear_pagos_divididos(o.name, frappe.as_json([
        {"forma_pago": "AMEX", "monto": 600, "referencia": "T-1"},
        {"forma_pago": "Cash", "monto": flt(so.grand_total) - 600, "nota": "resto en efectivo"},
        {"forma_pago": "Wire Transfer", "monto": 0},
    ]))
    verifica(len(pagos) == 2, f"se esperaban 2 pagos ({pagos})")
    formas = {frappe.db.get_value("Payment Entry", p, "mode_of_payment"): p for p in pagos}
    verifica(set(formas) == {"AMEX", "Cash"}, f"formas {formas}")
    verifica(frappe.db.get_value("Payment Entry", formas["Cash"], "nota_cobro") == "resto en efectivo", "nota del cobro")
    o.reload()
    verifica(o.estado_cobro == documentos.COBRO_COBRADO, f"tras el cobro dividido: {o.estado_cobro} {o.por_cobrar}")


@caso
def reporte_de_cobranza_mensual():
    from frappe.utils import add_months, get_first_day, get_last_day, today

    from taller.erp.configuracion_empresa import ARTICULO_ESTETICA, GRUPO_TARJETA, GRUPO_TRANSFERENCIA
    from taller.taller.report.cobranza_mensual.cobranza_mensual import execute

    filtros = {"company": frappe.defaults.get_global_default("company"),
               "desde": get_first_day(today()), "hasta": get_last_day(today())}

    def correr_reporte():
        _columnas, filas, _m, _g, tarjetas = execute(filtros)
        return filas, {t["label"]: flt(t["value"]) for t in tarjetas}

    _filas, antes = correr_reporte()

    agencia = cliente(f"Agencia Reporte {frappe.generate_hash(length=5)}", "Agencia")
    a1 = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 2}])
    a2 = orden_con_venta(agencia, [{"item_code": "MO-PINT", "qty": 1}])
    pagada = enviar("Sales Invoice", documentos.facturar_ordenes([a1.name, a2.name]))
    pagar_factura(pagada.name, mode_of_payment="Wire Transfer")
    a3 = orden_con_venta(agencia, [{"item_code": "SRV-LAV", "qty": 1}])
    pendiente = enviar("Sales Invoice", documentos.crear_facturas(a3.name)[0])
    estetica = frappe.get_doc({"doctype": "Sales Invoice", "customer": agencia, "company": filtros["company"],
                               "items": [{"item_code": ARTICULO_ESTETICA, "qty": 16, "rate": 1000}]})
    documentos._agregar_impuestos(estetica, estetica.company)
    estetica.insert()
    estetica.submit()

    p1 = orden(conceptos=[{"item_code": "MO-HOJ", "qty": 4}])
    so1 = enviar("Sales Order", documentos.crear_ordenes_venta(p1.name)[0])
    documentos.crear_pagos_divididos(p1.name, [{"forma_pago": "Credit Card", "monto": 1000, "referencia": "T"},
                                               {"forma_pago": "Cash", "monto": 500}])
    p2 = orden(conceptos=[{"item_code": "SRV-LAV", "qty": 1}], nota_cobranza="Pendiente Carmen")
    so2 = enviar("Sales Order", documentos.crear_ordenes_venta(p2.name)[0])
    # Pago del mes pasado depositado en este mes: va aparte
    p3 = orden(conceptos=[{"item_code": "SRV-LAV", "qty": 1}])
    enviar("Sales Order", documentos.crear_ordenes_venta(p3.name)[0])
    anterior = pagar(p3, 100)
    frappe.db.set_value("Payment Entry", anterior.name, {"posting_date": add_months(today(), -1),
                                                         "fecha_deposito": today(), "mode_of_payment": "Cash"})

    filas, despues = correr_reporte()
    delta = lambda clave: flt(despues[clave] - antes[clave], 2)
    cobrado = flt(pagada.grand_total) + 1500
    verifica(delta("Cobrado del periodo") == flt(cobrado, 2), f"cobrado {delta('Cobrado del periodo')} vs {cobrado}")
    verifica(delta("Tarjeta") == 1000 and delta("Efectivo") == 500
             and delta("Transferencia y cheque") == flt(pagada.grand_total, 2),
             f"por forma: tarjeta {delta('Tarjeta')}, efectivo {delta('Efectivo')}, transferencia {delta('Transferencia y cheque')}")
    por_cobrar = flt(pendiente.grand_total) + flt(estetica.grand_total) + flt(so1.grand_total) - 1500 \
        + flt(so2.grand_total) + flt(frappe.db.get_value("Orden Taller", p3.name, "por_cobrar"))
    verifica(abs(delta("Total por cobrar") - por_cobrar) <= 0.02, f"por cobrar {delta('Total por cobrar')} vs {por_cobrar}")

    texto = lambda f: " | ".join(str(f.get(c) or "") for c in ("documento", "os", "cliente", "forma", "observacion", "estatus"))
    renglones = [texto(f) for f in filas]
    nombre_agencia = frappe.db.get_value("Customer", agencia, "customer_name")
    busca = lambda *partes: [r for r in renglones if all(p in r for p in partes)]
    verifica(busca(pagada.name, a1.name, a2.name, "Wire Transfer"), "la factura de agencia pagada no aparece con sus O.S.")
    verifica(busca(pendiente.name, a3.name, "C X C"), "la factura de agencia pendiente no aparece como C X C")
    verifica(busca(estetica.name, "16 estéticas", "C X C"), "las estéticas no aparecen")
    verifica(busca(p1.name, "Credit Card", "Cash"), f"el cobro dividido no se juntó en un renglón: {busca(p1.name)}")
    verifica(busca(p2.name, "Sin pago registrado", "Pendiente Carmen", "C X C"), f"particular por cobrar: {busca(p2.name)}")
    seccion_anteriores = renglones.index(next(r for r in renglones if "periodos anteriores depositados" in r))
    verifica(any(anterior.name in r for r in renglones[seccion_anteriores:seccion_anteriores + 50]),
             "el pago del mes pasado no aparece en pagos anteriores")
    verifica(busca(f"Total por cobrar {nombre_agencia} (incluye estéticas)"), "falta el total por cobrar de la agencia")
    total_agencia = next(f for f in filas if f.get("documento") == f"Total por cobrar {nombre_agencia} (incluye estéticas)")
    verifica(abs(flt(total_agencia["importe"]) - flt(pendiente.grand_total) - flt(estetica.grand_total)) <= 0.01,
             f"por cobrar de la agencia {total_agencia['importe']}")


def cuenta_de_prueba(root_type, **filtros):
    company = frappe.defaults.get_global_default("company")
    return frappe.db.get_value("Account", {"company": company, "root_type": root_type, "is_group": 0, **filtros})


def deposito(tipo, pagos, monto, **campos):
    d = frappe.get_doc({"doctype": "Deposito Bancario", "tipo": tipo, "fecha": nowdate(),
                        "company": frappe.defaults.get_global_default("company"), "referencia": "REG-DEP",
                        "monto_depositado": monto, "pagos": [{"pago": p} for p in pagos], **campos})
    d.insert()
    return d


@caso
def cuentas_de_cobro_y_deposito_de_tarjetas():
    from taller.erp import conciliacion

    company = frappe.defaults.get_global_default("company")
    cuentas = {f: conciliacion._cuenta_de_forma(f, company) for f in ("Cash", "Credit Card", "Debit Card", "AMEX", "Wire Transfer")}
    puente = cuentas["Credit Card"]
    verifica(puente and "TARJETAS POR DEPOSITAR" in puente and cuentas["AMEX"] == puente == cuentas["Debit Card"],
             f"las tarjetas deben ir a la cuenta puente: {cuentas}")
    verifica(frappe.db.get_value("Account", puente, "account_type") == "Bank", "la cuenta puente debe ser tipo Bank")
    verifica(cuentas["Wire Transfer"] != puente and cuentas["Cash"] not in (puente, cuentas["Wire Transfer"]),
             f"transferencia a banco y efectivo a caja: {cuentas}")

    o = orden(conceptos=[{"item_code": "MO-HOJ", "qty": 4}])
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    amex, credito = documentos.crear_pagos_divididos(o.name, [
        {"forma_pago": "AMEX", "monto": 1000, "referencia": "A1"},
        {"forma_pago": "Credit Card", "monto": 500, "referencia": "C1"}])
    verifica(frappe.db.get_value("Payment Entry", amex, "paid_to") == puente, "el cobro AMEX no entró a la puente")
    pendientes = [p.pago for p in conciliacion.cobros_pendientes(company, puente, nowdate())]
    verifica({amex, credito} <= set(pendientes), f"cobros pendientes {pendientes}")

    comisiones = cuenta_de_prueba("Expense")
    iva = frappe.db.get_value("Sales Taxes and Charges", {"parenttype": "Sales Taxes and Charges Template",
                                                          "parent": documentos.plantilla_impuestos(company)}, "account_head")
    bloquea(lambda: deposito("Tarjetas", [amex, credito], 1600, cuenta_comisiones=comisiones), "mayor")
    d = deposito("Tarjetas", [amex, credito], 1450, cuenta_comisiones=comisiones, cuenta_iva=iva)
    verifica(d.cuenta_origen == puente and flt(d.total_pagos) == 1500 and flt(d.comision) == 50
             and flt(d.iva_comision) == 6.9 and flt(d.comision_neta) == 43.1,
             f"montos {d.cuenta_origen} {d.total_pagos} {d.comision} {d.iva_comision} {d.comision_neta}")
    d.submit()
    asiento = {f.account: flt(f.debit) - flt(f.credit) for f in frappe.get_all(
        "GL Entry", filters={"voucher_no": d.journal_entry, "is_cancelled": 0}, fields=["account", "debit", "credit"])}
    verifica(asiento.get(d.cuenta_banco) == 1450 and asiento.get(comisiones) == 43.1 and asiento.get(iva) == 6.9
             and asiento.get(puente) == -1500, f"asiento del depósito {asiento}")
    for p in (amex, credito):
        verifica(str(frappe.db.get_value("Payment Entry", p, "fecha_deposito")) == nowdate()
                 and frappe.db.get_value("Payment Entry", p, "deposito_bancario") == d.name, f"{p} sin fecha de depósito")
    bloquea(lambda: deposito("Tarjetas", [amex], 1000), "ya está en el depósito")
    d.cancel()
    verifica(frappe.db.get_value("Journal Entry", d.journal_entry, "docstatus") == 2, "no se canceló el asiento")
    verifica(not frappe.db.get_value("Payment Entry", amex, "fecha_deposito")
             and not frappe.db.get_value("Payment Entry", amex, "deposito_bancario"), "al cancelar se limpian los cobros")


@caso
def deposito_de_efectivo_y_conciliacion_bancaria():
    from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import reconcile_vouchers
    from erpnext.accounts.doctype.bank_transaction.bank_transaction import unreconcile_transaction

    company = frappe.defaults.get_global_default("company")
    o = orden(conceptos=[{"item_code": "MO-HOJ", "qty": 4}])
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    efectivo, transferencia = documentos.crear_pagos_divididos(o.name, [
        {"forma_pago": "Cash", "monto": 500}, {"forma_pago": "Wire Transfer", "monto": 700, "referencia": "SPEI-1"}])

    bloquea(lambda: deposito("Efectivo", [efectivo], 499), "igual")
    d = deposito("Efectivo", [efectivo], 500)
    d.submit()
    banco = d.cuenta_banco
    verifica(d.cuenta_origen == frappe.db.get_value("Payment Entry", efectivo, "paid_to"), "el origen debe ser la caja")

    # Cuenta bancaria de ERPNext y estado de cuenta con dos movimientos: el SPEI y el depósito
    if not frappe.db.exists("Bank", "REG Banco"):
        frappe.get_doc({"doctype": "Bank", "bank_name": "REG Banco"}).insert()
    cuenta_bancaria = frappe.get_doc({"doctype": "Bank Account", "account_name": "REG Cuenta", "bank": "REG Banco",
                                      "account": banco, "is_company_account": 1, "company": company}).insert()
    movimiento = lambda monto, ref: frappe.get_doc({
        "doctype": "Bank Transaction", "date": nowdate(), "bank_account": cuenta_bancaria.name, "company": company,
        "deposit": monto, "reference_number": ref, "description": ref,
        "currency": frappe.get_cached_value("Company", company, "default_currency")}).insert().submit() or None
    movimiento(700, "SPEI-1")
    movimiento(500, "DEP-EFECTIVO")
    bt_spei = frappe.db.get_value("Bank Transaction", {"bank_account": cuenta_bancaria.name, "reference_number": "SPEI-1"})
    bt_dep = frappe.db.get_value("Bank Transaction", {"bank_account": cuenta_bancaria.name, "reference_number": "DEP-EFECTIVO"})

    reconcile_vouchers(bt_spei, frappe.as_json([{"payment_doctype": "Payment Entry", "payment_name": transferencia, "amount": 700}]))
    pe = frappe.db.get_value("Payment Entry", transferencia, ["clearance_date", "fecha_deposito", "deposito_por_conciliacion"], as_dict=True)
    verifica(pe.clearance_date and str(pe.fecha_deposito) == str(pe.clearance_date) and pe.deposito_por_conciliacion,
             f"al conciliar la transferencia: {pe}")
    unreconcile_transaction(bt_spei)
    verifica(not frappe.db.get_value("Payment Entry", transferencia, "fecha_deposito"), "al deshacer la conciliación se limpia")

    reconcile_vouchers(bt_dep, frappe.as_json([{"payment_doctype": "Journal Entry", "payment_name": d.journal_entry, "amount": 500}]))
    verifica(frappe.db.get_value("Deposito Bancario", d.name, "fecha_conciliacion"), "el depósito no quedó conciliado")
    bloquea(lambda: frappe.get_doc("Deposito Bancario", d.name).cancel(), "conciliado")

    # Una fecha capturada a mano no la pisa la conciliación
    manual = frappe.get_doc("Payment Entry", transferencia)
    manual.fecha_deposito = nowdate()
    manual.save()
    verifica(not frappe.db.get_value("Payment Entry", transferencia, "deposito_por_conciliacion"), "captura manual")


@caso
def cajero_registra_depositos():
    """Un usuario con solo el rol Cajero registra el depósito, pero no lo cancela."""
    from taller.erp import conciliacion

    company = frappe.defaults.get_global_default("company")
    o = orden(conceptos=[{"item_code": "MO-HOJ", "qty": 4}])
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    pago = documentos.crear_pagos_divididos(o.name, [{"forma_pago": "Cash", "monto": 500}])[0]
    caja = frappe.db.get_value("Payment Entry", pago, "paid_to")
    usuario = frappe.get_doc({"doctype": "User", "email": f"reg-{frappe.generate_hash(length=6)}@example.com",
                              "first_name": "REG Cajero", "send_welcome_email": 0}).insert()
    usuario.add_roles(conf.ROL_CAJERO)
    frappe.set_user(usuario.name)
    try:
        pendientes = [p.pago for p in conciliacion.cobros_pendientes(company, caja, nowdate())]
        verifica(pago in pendientes, f"el cajero no ve el cobro pendiente: {pendientes}")
        d = deposito("Efectivo", [pago], 500)
        d.submit()
        verifica(d.docstatus == 1 and d.journal_entry, "el cajero no pudo registrar el depósito")
        try:
            frappe.get_doc("Deposito Bancario", d.name).cancel()
        except frappe.PermissionError:
            pass
        else:
            raise Fallo("el cajero no debe cancelar depósitos")
    finally:
        frappe.set_user("Administrator")


def cuenta_bancaria_de_prueba(numero="0120042323"):
    """Bank Account de ERPNext sobre la cuenta contable del banco del taller."""
    company = frappe.defaults.get_global_default("company")
    banco = frappe.get_cached_doc("Configuracion Taller").cuenta_banco or frappe.get_cached_value(
        "Company", company, "default_bank_account")
    # ERPNext admite una sola Bank Account por cuenta contable: se reutiliza si ya existe
    existente = frappe.db.get_value("Bank Account", {"account": banco})
    if existente:
        frappe.db.set_value("Bank Account", existente, "bank_account_no", numero)
        return frappe.get_doc("Bank Account", existente)
    if not frappe.db.exists("Bank", "REG BBVA"):
        frappe.get_doc({"doctype": "Bank", "bank_name": "REG BBVA"}).insert()
    return frappe.get_doc({"doctype": "Bank Account", "account_name": f"REG BBVA {frappe.generate_hash(length=4)}",
                           "bank": "REG BBVA", "account": banco, "is_company_account": 1, "company": company,
                           "bank_account_no": numero}).insert()


def movimiento_bancario(cuenta, monto, descripcion, tipo=None, fecha=None, contraparte=None, cargo=False):
    bt = frappe.get_doc({
        "doctype": "Bank Transaction", "date": fecha or nowdate(), "bank_account": cuenta.name, "company": cuenta.company,
        "deposit": 0 if cargo else monto, "withdrawal": monto if cargo else 0, "description": descripcion,
        "reference_number": descripcion[:30], "transaction_type": tipo, "bank_party_name": contraparte,
        "currency": frappe.get_cached_value("Company", cuenta.company, "default_currency")}).insert()
    bt.submit()
    return bt


def cobro_por_transferencia(o, monto, referencia="REG"):
    return frappe.get_doc("Payment Entry", documentos.crear_pagos_divididos(o.name, [
        {"forma_pago": "Wire Transfer", "monto": monto, "referencia": referencia}])[0])


def orden_vendida(nombre_cliente="Cliente Banco", conceptos=None):
    o = orden(cliente=cliente(nombre_cliente), conceptos=conceptos or [{"item_code": "MO-HOJ", "qty": 20}])
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    o.reload()
    return o


@caso
def lectura_de_estado_de_cuenta_validaciones():
    from decimal import Decimal

    from taller.erp import estado_cuenta_bbva as bbva

    mov = lambda **k: {"fecha": nowdate(), "codigo": k.pop("codigo", "T20"), "descripcion": k.pop("descripcion", ""),
                       "detalle": k.pop("detalle", []), "cargo": Decimal(k.pop("cargo", 0)),
                       "abono": Decimal(k.pop("abono", 0)), "saldo": k.pop("saldo", None)}
    verifica(bbva.clasificar(mov(abono="100", descripcion="SPEI RECIBIDOSANTANDER",
                                 detalle=["x", "y", "z", "GETNET MEXICO SERVICIOS DE ADQUIRENCIA S"])) == bbva.TIPO_TARJETAS,
             "una liquidación de GETNET es de tarjetas")
    verifica(bbva.clasificar(mov(abono="100", codigo="AA7", descripcion="DEPOSITO EFECTIVO PRACTIC")) == bbva.TIPO_EFECTIVO,
             "practicaja es efectivo")
    verifica(bbva.clasificar(mov(abono="100", codigo="W02", descripcion="DEPOSITO DE TERCERO")) == bbva.TIPO_TRANSFERENCIA,
             "depósito de tercero es transferencia")
    verifica(bbva.clasificar(mov(abono="100", codigo="M97", descripcion="DEPOSITO CHEQUE BBVA")) == bbva.TIPO_CHEQUE, "cheque")
    verifica(bbva.clasificar(mov(cargo="20", codigo="C47", descripcion="EMISION LIBRAMIE CHQ")) == bbva.TIPO_COMISION,
             "comisión")
    for texto, os_ in (("OS 420 CARLOS GALARC", "420"), ("4282621OS482 EDGAR", "482"), ("0S 936 VERONICA", "936"),
                       ("BNET 1553395771 OS 904 STEVEN", "904"), ("PAGO MANTTO AUTO", None)):
        m = bbva.RE_OS.search(texto)
        verifica((m.group(1) if m else None) == os_, f"O.S. de {texto!r}: {m and m.group(1)}")
    estado = {"saldo_inicial": Decimal("1000"), "saldo_final": Decimal("1080"), "total_abonos": Decimal("100"),
              "total_cargos": Decimal("20"), "num_abonos": 1, "num_cargos": 1,
              "movimientos": [mov(abono="100", saldo=Decimal("1100")), mov(cargo="20", codigo="C47", saldo=Decimal("1080"))]}
    bbva.validar(estado)
    estado["total_abonos"] = Decimal("99")
    try:
        bbva.validar(estado)
        raise Fallo("un estado de cuenta que no cuadra debe rechazarse")
    except bbva.ErrorEstadoDeCuenta as e:
        verifica("abonos suman" in str(e), str(e))


@caso
def cruce_automatico_con_cobros_y_depositos():
    from taller.erp import conciliacion

    cuenta = cuenta_bancaria_de_prueba()
    # SPEI de un cliente: un solo cobro por ese monto -> se concilia solo
    o1 = orden_vendida("Romero Cardenas")
    pe1 = cobro_por_transferencia(o1, 7000, "TRF-AUDI")
    bt1 = movimiento_bancario(cuenta, 7000, "SPEI RECIBIDOBANORTE 0260907reparacion Audi", "Transferencia",
                              contraparte="MA PUEBLITO PATRICIA ROMERO CARDENAS")
    # Dos cobros del mismo monto: la O.S. en la referencia del banco decide
    o2, o3 = orden_vendida("Galarza"), orden_vendida("Sanchez")
    pe2, pe3 = cobro_por_transferencia(o2, 2500), cobro_por_transferencia(o3, 2500)
    bt2 = movimiento_bancario(cuenta, 2500, f"DEPOSITO DE TERCERO OS {o3.name.rsplit('-', 1)[-1]} EMILIO",
                              "Transferencia")
    # Liquidación de la terminal -> Deposito Bancario de tarjetas
    o4 = orden_vendida("Tarjeta")
    tarjeta = documentos.crear_pagos_divididos(o4.name, [{"forma_pago": "Credit Card", "monto": 1000, "referencia": "T"}])
    dep = deposito("Tarjetas", tarjeta, 965, cuenta_comisiones=cuenta_de_prueba("Expense"))
    dep.submit()
    bt3 = movimiento_bancario(cuenta, 965, "SPEI RECIBIDOSANTANDER GETNET MEXICO SERVICIOS DE ADQUIRENCIA", "Tarjetas",
                              contraparte="GETNET MEXICO SERVICIOS DE ADQUIRENCIA S")
    # Una agencia paga dos cobros en un solo abono: queda como sugerencia
    agencia = cliente(f"Toyomotors {frappe.generate_hash(length=4)}", "Agencia")
    a1, a2 = orden_con_venta(agencia, [{"item_code": "MO-HOJ", "qty": 3}]), orden_con_venta(agencia, [{"item_code": "MO-PINT", "qty": 5}])
    pa1, pa2 = cobro_por_transferencia(a1, 1111.11), cobro_por_transferencia(a2, 2222.22)
    bt4 = movimiento_bancario(cuenta, 3333.33, "SPEI RECIBIDOBAJIO TOTS HYP SERV STAREXPRESS", "Transferencia",
                              contraparte="TOYOMOTORS DE POLANCO S DE RL")
    # Abono sin nada registrado
    bt5 = movimiento_bancario(cuenta, 123.45, "DEPOSITO EN EFECTIVO", "Efectivo")

    r = conciliacion.conciliar_automaticamente([bt2.name, bt1.name, bt3.name, bt4.name, bt5.name])
    verifica(r[bt1.name].estado == conciliacion.ESTADO_CONCILIADO and pe1.name in r[bt1.name].documentos,
             f"SPEI: {r[bt1.name]}")
    verifica(str(frappe.db.get_value("Payment Entry", pe1.name, "fecha_deposito")) == nowdate(),
             "la conciliación automática no puso la fecha de depósito")
    verifica(r[bt2.name].estado == conciliacion.ESTADO_CONCILIADO and pe3.name in r[bt2.name].documentos
             and o3.name in r[bt2.name].ordenes, f"la O.S. de la referencia debía elegir {pe3.name}: {r[bt2.name]}")
    verifica(not frappe.db.get_value("Payment Entry", pe2.name, "clearance_date"), "el otro cobro de 2,500 quedó conciliado")
    verifica(r[bt3.name].estado == conciliacion.ESTADO_CONCILIADO and dep.journal_entry in r[bt3.name].documentos,
             f"terminal: {r[bt3.name]}")
    # La puente de tarjetas también es tipo Bank: el taller pone la fecha al asiento y al depósito
    verifica(frappe.db.get_value("Deposito Bancario", dep.name, "fecha_conciliacion")
             and frappe.db.get_value("Journal Entry", dep.journal_entry, "clearance_date"), "el depósito no quedó conciliado")
    verifica(r[bt4.name].estado == conciliacion.ESTADO_SUGERIDO and pa1.name in r[bt4.name].sugerencia
             and pa2.name in r[bt4.name].sugerencia, f"agencia: {r[bt4.name]}")
    verifica(r[bt5.name].estado == conciliacion.ESTADO_PENDIENTE, f"abono sin registro: {r[bt5.name]}")
    from erpnext.accounts.doctype.bank_transaction.bank_transaction import unreconcile_transaction
    unreconcile_transaction(bt3.name)
    verifica(not frappe.db.get_value("Deposito Bancario", dep.name, "fecha_conciliacion")
             and not frappe.db.get_value("Journal Entry", dep.journal_entry, "clearance_date"),
             "al deshacer la conciliación de la terminal se limpia el depósito")

    # La sugerencia se concilia a mano (como desde el diálogo)
    candidato = conciliacion.opciones_de_movimiento(bt4.name)["candidatos"][0]
    conciliacion.conciliar_movimiento(bt4.name, candidato["vouchers"])
    verifica(frappe.db.get_value("Bank Transaction", bt4.name, "status") == "Reconciled"
             and frappe.db.get_value("Payment Entry", pa2.name, "clearance_date"), "no se concilió la sugerencia")


@caso
def cobro_desde_movimiento_bancario():
    from taller.erp import conciliacion

    cuenta = cuenta_bancaria_de_prueba()
    o = orden_vendida("Valencia")
    saldo = flt(o.saldo_pendiente)
    bt = movimiento_bancario(cuenta, 500, f"DEPOSITO EFECTIVO PRACTIC OS {o.name.rsplit('-', 1)[-1]} ADRIAN VALENC",
                             "Efectivo", fecha=add_to_date(nowdate(), days=-1))
    sugeridas = [s["name"] for s in conciliacion.ordenes_sugeridas(bt.name)]
    verifica(o.name in sugeridas, f"la orden de la referencia no se sugirió: {sugeridas}")
    verifica(o.name in conciliacion.estado_del_movimiento(bt.name).sugerencia, "falta la sugerencia de crear el cobro")
    pe = conciliacion.crear_cobro_de_movimiento(bt.name, o.name)
    pago = frappe.db.get_value("Payment Entry", pe, ["paid_to", "posting_date", "mode_of_payment", "received_amount",
                                                    "clearance_date", "fecha_deposito"], as_dict=True)
    verifica(pago.paid_to == cuenta.account and str(pago.posting_date) == str(bt.date) and pago.mode_of_payment == "Cash"
             and flt(pago.received_amount) == 500 and str(pago.clearance_date) == str(bt.date)
             and str(pago.fecha_deposito) == str(bt.date), f"cobro creado: {pago}")
    o.reload()
    verifica(abs(flt(o.saldo_pendiente) - (saldo - 500)) < 0.01, f"saldo de la orden {o.saldo_pendiente} (antes {saldo})")
    bloquea(lambda: conciliacion.crear_cobro_de_movimiento(bt.name, o.name), "no es un abono pendiente")
    terminal = movimiento_bancario(cuenta, 100, "GETNET MEXICO SERVICIOS DE ADQUIRENCIA", "Tarjetas")
    bloquea(lambda: conciliacion.crear_cobro_de_movimiento(terminal.name, o.name), "Depósito Bancario")


@caso
def estado_de_cuenta_bancario_y_reporte():
    from taller.erp import conciliacion
    from taller.taller.report.conciliacion_bancaria.conciliacion_bancaria import execute

    cuenta = cuenta_bancaria_de_prueba()
    o = orden_vendida("Bennetts")
    pe = cobro_por_transferencia(o, 2840, "BENNETTS")
    # Los renglones ya vienen capturados: el archivo no se lee (la lectura del PDF se prueba aparte)
    archivo = frappe.get_doc({"doctype": "File", "file_name": "REG-estado.txt", "is_private": 1,
                              "content": b"prueba"}).insert()
    filas = [
        {"fecha": nowdate(), "tipo": "Transferencia", "descripcion": "SPEI RECIBIDOBANAMEX", "contraparte": "OSCAR BENNETTS",
         "concepto": "0141126Oscar Bennetts", "abono": 2840, "texto": "SPEI RECIBIDOBANAMEX 0141126Oscar Bennetts",
         "id_movimiento": "REG-1"},
        {"fecha": nowdate(), "tipo": "Comisión bancaria", "descripcion": "EMISION LIBRAMIE CHQ", "cargo": 20,
         "texto": "EMISION LIBRAMIE CHQ", "id_movimiento": "REG-2"},
    ]
    edc = frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name, "archivo": archivo.file_url,
                          "banco": "BBVA", "numero_cuenta": "0120042323", "desde": nowdate(), "hasta": nowdate(),
                          "movimientos": filas}).insert()
    resultado = edc.procesar()
    edc.reload()
    verifica(resultado["creados"] == 2 and all(m.movimiento_bancario for m in edc.movimientos), f"movimientos {resultado}")
    verifica(edc.movimientos[0].estado == conciliacion.ESTADO_CONCILIADO and pe.name in edc.movimientos[0].documentos
             and o.name in edc.movimientos[0].ordenes, f"renglón del SPEI: {edc.movimientos[0].as_dict()}")
    verifica(edc.conciliados == 1 and edc.sin_conciliar == 1 and flt(edc.abonos_conciliados) == 2840, "resumen")
    verifica(edc.procesar()["creados"] == 0, "volver a procesar no debe duplicar movimientos")
    bloquea(lambda: frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name,
                                    "archivo": archivo.file_url, "desde": nowdate(), "hasta": nowdate(),
                                    "numero_cuenta": "0120042323", "movimientos": filas}).insert(), "ya está cargado")
    bloquea(lambda: frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name,
                                    "archivo": archivo.file_url, "desde": add_to_date(nowdate(), days=-40),
                                    "hasta": add_to_date(nowdate(), days=-35), "numero_cuenta": "999999",
                                    "movimientos": filas}).insert(), "número")

    # Deshacer la conciliación en ERPNext se refleja en el renglón
    from erpnext.accounts.doctype.bank_transaction.bank_transaction import unreconcile_transaction
    unreconcile_transaction(edc.movimientos[0].movimiento_bancario)
    verifica(frappe.db.get_value("Movimiento Estado de Cuenta", edc.movimientos[0].name, "estado")
             != conciliacion.ESTADO_CONCILIADO, "el renglón no se actualizó al deshacer la conciliación")

    _c, datos, _m, _g, tarjetas = execute({"cuenta_bancaria": cuenta.name, "desde": nowdate(), "hasta": nowdate()})
    movs = [d for d in datos if d.get("movimiento")]
    verifica(len(movs) == 2, f"el reporte debe listar los 2 movimientos: {movs}")
    verifica(any(pe.name in (d.get("descripcion") or "") or pe.name in (d.get("sugerencia") or "") for d in datos),
             "el cobro debe aparecer como sugerencia o en tránsito")
    tarjeta = {t["label"]: t["value"] for t in tarjetas}
    verifica(flt(tarjeta["Abonos del banco"]) == 2840, f"tarjetas del reporte {tarjeta}")


def pdf_bbva(movimientos, saldo_inicial=1000):
    """PDF con el acomodo del estado de cuenta de BBVA (columnas por posición) y datos ficticios.
    movimientos: [(codigo, descripcion, [detalle], cargo, abono)], todos del 10 de septiembre."""
    from weasyprint import HTML

    piezas, y = [], 40
    izq = lambda x, y, t: piezas.append(f'<div style="left:{x}pt;top:{y}pt">{t}</div>')
    der = lambda x, y, t: piezas.append(f'<div style="right:{612 - x}pt;top:{y}pt">{t}</div>')
    dinero = lambda v: f"{v:,.2f}"
    cargos, abonos = [m[3] for m in movimientos if m[3]], [m[4] for m in movimientos if m[4]]
    final = saldo_inicial + sum(abonos) - sum(cargos)
    for texto in ("Estado de Cuenta BBVA", "Periodo DEL 01/09/2026 AL 30/09/2026", "No. de Cuenta 0120042323",
                  f"Saldo Inicial {dinero(saldo_inicial)}", f"Saldo Final {dinero(final)}"):
        izq(20, y, texto)
        y += 20
    y += 20
    izq(20, y, "OPER")
    izq(55, y, "LIQ")
    for x, texto in ((400, "CARGOS"), (460, "ABONOS"), (525, "OPERACIÓN"), (595, "LIQUIDACIÓN")):
        der(x, y, texto)
    for codigo, descripcion, detalle, cargo, abono in movimientos:
        y += 24
        izq(20, y, "10/SEP")
        izq(55, y, "10/SEP")
        izq(90, y, codigo)
        izq(115, y, descripcion)
        der(400 if cargo else 460, y, dinero(cargo or abono))
        for renglon in detalle:
            y += 11
            izq(115, y, renglon)
    y += 30
    izq(20, y, "Total de Movimientos")
    for texto in (f"TOTAL IMPORTE CARGOS {dinero(sum(cargos))} TOTAL MOVIMIENTOS CARGOS {len(cargos)}",
                  f"TOTAL IMPORTE ABONOS {dinero(sum(abonos))} TOTAL MOVIMIENTOS ABONOS {len(abonos)}"):
        y += 20
        izq(20, y, texto)
    return HTML(string="<style>@page{size:612pt 792pt;margin:0}div{position:absolute;white-space:nowrap;"
                       "font:8pt sans-serif}</style>" + "".join(piezas)).write_pdf()


@caso
def estado_de_cuenta_desde_pdf():
    """PDF -> renglones -> Bank Transaction -> cruce; borrarlo y volver a cargarlo no duplica."""
    from taller.erp import conciliacion

    cuenta = cuenta_bancaria_de_prueba()
    contenido = pdf_bbva([
        ("T20", "SPEI RECIBIDOBANORTE", ["0260907reparacion OS 777777 Ref. 0012345678", "00072180012345678901",
                                         "RASTREO123", "PEÑA MUÑOZ"], 0, 2840.5),
        ("AA7", "DEPOSITO EFECTIVO PRACTIC", ["Ref. 998877"], 0, 300),
        ("C47", "EMISION LIBRAMIE CHQ", [], 20, 0)])

    def cargar(datos=contenido):
        f = frappe.get_doc({"doctype": "File", "file_name": f"reg_{frappe.generate_hash(length=6)}.pdf",
                            "is_private": 1, "content": datos}).insert()
        return frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name,
                               "archivo": f.file_url}).insert()

    edc = cargar()
    leido = [(str(m.fecha), m.tipo, flt(m.abono), flt(m.cargo)) for m in edc.movimientos]
    verifica(leido == [("2026-09-10", "Transferencia", 2840.5, 0), ("2026-09-10", "Efectivo", 300, 0),
                       ("2026-09-10", "Comisión bancaria", 0, 20)], f"renglones del PDF: {leido}")
    spei = edc.movimientos[0]
    verifica(spei.contraparte == "PEÑA MUÑOZ" and spei.referencia == "0012345678" and spei.numero_os == "777777",
             f"SPEI: {spei.contraparte} / {spei.referencia} / {spei.numero_os}")
    verifica(flt(edc.saldo_final) == 4120.5 and edc.num_abonos == 2 and edc.num_cargos == 1, "encabezado del PDF")
    r = edc.procesar()
    verifica(r["creados"] == 3 and r["sin_conciliar"] == 3, f"{r}")
    viejos = [m.movimiento_bancario for m in edc.movimientos]

    edc.reload()
    edc.delete()
    verifica(all(frappe.db.get_value("Bank Transaction", v, "docstatus") == 2 for v in viejos),
             "al borrar el estado de cuenta se cancelan sus movimientos")
    otra = cargar()
    verifica(otra.procesar()["creados"] == 3, "volver a cargarlo debe crear los movimientos")
    vigentes = frappe.db.count("Bank Transaction", {"bank_account": cuenta.name, "docstatus": 1,
                                                    "date": "2026-09-10"})
    verifica(vigentes == 3, f"movimientos vigentes {vigentes}")
    verifica(otra.movimientos[0].estado == conciliacion.ESTADO_PENDIENTE, "sin cobro registrado queda pendiente")

    # El archivo llega al lector byte por byte (File.get_content intenta decodificarlo como texto)
    from unittest.mock import patch
    crudo = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n" + frappe.generate_hash().encode()
    texto = frappe.get_doc({"doctype": "File", "file_name": "reg_estado.txt", "is_private": 1, "content": crudo}).insert()
    nuevo = frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name, "archivo": texto.file_url})
    with patch("taller.erp.estado_cuenta_bbva.leer_estado_de_cuenta",
               return_value={"numero_cuenta": "0120042323", "movimientos": []}) as lector:
        nuevo.leer_archivo()
    verifica(lector.call_args.args[0] == crudo, f"el PDF se alteró al leerlo: {lector.call_args.args[0][:20]!r}")
    texto = frappe.get_doc({"doctype": "File", "file_name": "reg_no_pdf.txt", "is_private": 1, "content": b"hola"}).insert()
    bloquea(lambda: frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name,
                                    "archivo": texto.file_url}).insert(), "no es un PDF")


@caso
def configurar_deja_registro():
    """configurar() desde la terminal también queda en Configuracion Taller: los parches se
    basan en configurado_el para volver a correrlo."""
    from taller.erp import configuracion_empresa as ce
    from taller.patches.v0_14 import registrar_configuracion as parche

    company = frappe.defaults.get_global_default("company")
    usadas = parche.cuentas_en_uso(company)
    verifica(all(usadas.get(k) for k in ce.CUENTAS_SUGERIDAS), f"cuentas en uso {usadas}")
    frappe.db.set_single_value("Configuracion Taller", {"configurado_el": None, "cuenta_banco": None})
    ce.registrar_configuracion(company, usadas)
    c = frappe.get_single("Configuracion Taller")
    verifica(c.configurado_el and c.company == company and c.cuenta_banco == usadas["banco"], "no quedó registro")


def estados_de_cuenta_reales(rutas):
    """Con los PDF de BBVA reales: se leen, cuadran y se crean sus movimientos sin duplicar."""
    from taller.erp import estado_cuenta_bbva as bbva

    cuenta = None
    for ruta in rutas:
        contenido = open(ruta, "rb").read()
        leido = bbva.leer_estado_de_cuenta(contenido)
        verifica(len(leido["movimientos"]) == leido["num_abonos"] + leido["num_cargos"], f"{ruta}: movimientos")
        cuenta = cuenta or cuenta_bancaria_de_prueba(leido["numero_cuenta"])
        archivo = frappe.get_doc({"doctype": "File", "file_name": ruta.rsplit("/", 1)[-1], "is_private": 1,
                                  "content": contenido}).insert()
        edc = frappe.get_doc({"doctype": "Estado de Cuenta Bancario", "cuenta_bancaria": cuenta.name,
                              "archivo": archivo.file_url}).insert()
        verifica(len(edc.movimientos) == len(leido["movimientos"]) and flt(edc.saldo_final) == flt(leido["saldo_final"]),
                 f"{ruta}: {len(edc.movimientos)} renglones")
        r = edc.procesar()
        verifica(r["creados"] == len(edc.movimientos), f"{ruta}: {r}")
        print(f"   {ruta.rsplit('/', 1)[-1]}: {len(edc.movimientos)} movimientos, {r}")


@caso
def costeo_y_reporte():
    recibir_inventario("CONS-LIJA", 20, 12)
    o = orden(placas="REG4")
    consumo = frappe.get_doc(costeo.crear_consumo(o.name))
    consumo.append("items", {"item_code": "CONS-LIJA", "qty": 10, "s_warehouse": ALMACEN})
    consumo.insert()
    consumo.submit()
    o.reload()
    verifica(flt(o.costo_materiales) == 120, f"consumo de lija {o.costo_materiales}")
    from taller.taller.report.rentabilidad_orden_taller.rentabilidad_orden_taller import execute
    columnas, filas, _, _ = execute({"tipo_orden": HYP})
    verifica(any(c["fieldname"] == "tipo_orden" for c in columnas), "el reporte no tiene la columna Tipo de orden")
    verifica(any(f.orden == o.name for f in filas), "la orden no aparece en el reporte")
    _, filas_mec, _, _ = execute({"tipo_orden": MECANICA})
    verifica(all(f.tipo_orden == MECANICA for f in filas_mec), "el filtro de tipo de orden no funciona")


@caso
def vin():
    from taller.vehiculo.vin import consultar_vin

    datos = consultar_vin("2t3j-1rfv6 sw586811")
    verifica(datos["valido"] and datos["datos"].get("marca") == "TOYOTA", f"consultar_vin {datos}")
    v = frappe.get_doc({"doctype": "Vehiculo Taller", "placas": "REG5", "vin": "2t3j1rfv6sw586811"}).insert()
    verifica((v.vin, v.marca, v.modelo, v.anio) == (VIN_TOYOTA, "TOYOTA", "RAV4", 2025), f"prellenado {v.vin} {v.marca} {v.modelo} {v.anio}")
    bloquea(lambda: frappe.get_doc({"doctype": "Vehiculo Taller", "vin": "2T3J1RFV7SW586811"}).insert(), "debería ser 6")
    bloquea(lambda: orden(vin="2T3J1RFV6SW58681"), "17 caracteres")
    frappe.get_doc({"doctype": "Vehiculo Taller", "vin": "WVWZZZ1KZAW000001"}).insert()
    verifica("no es de Norteamérica" in avisos(), "el VIN europeo debe avisar, no bloquear")
    frappe.get_doc({"doctype": "Vehiculo Taller", "marca": "NISSAN", "vin": "3VWFE21C04M000001"}).insert()
    verifica("VOLKSWAGEN" in avisos(), "falta el aviso de marca distinta al VIN")


@caso
def valuacion_manual_y_candados():
    o = orden(placas="REG6")
    v = valuacion_manual(o, [
        {"tipo": "Refacción", "descripcion": "Calavera", "numero_pieza": "81560", "cantidad": 1,
         "precio_unitario": 2500, "descuento": 5},
        {"tipo": "Mano de obra pintura", "descripcion": "Pintar", "cantidad": 1.5, "precio_unitario": 400}])
    verifica(flt(v.subtotal) == 2975 and flt(v.total_deducciones) == 125, f"totales {v.subtotal} {v.total_deducciones}")
    verifica(o.valuacion_aprobada and flt(o.subtotal) == 2975, f"orden: aprobada={o.valuacion_aprobada} subtotal={o.subtotal}")
    bloquea(lambda: frappe.get_doc({"doctype": "Valuacion Taller", "orden_taller": o.name, "origen": "Captura manual",
                                    "partidas": [{"tipo": "Otro", "descripcion": "x", "cantidad": 1,
                                                  "precio_unitario": 1}]}).insert(), "ya tiene la valuación")


@caso
def estatus_catalogo_y_valor_inicial():
    catalogo = {e.name: e for e in frappe.get_all(conf.DOCTYPE_ESTATUS, fields=["name", "color", "sistema"])}
    for nombre, _color, _descripcion in conf.CATALOGO_ESTATUS:
        verifica(nombre in catalogo and catalogo[nombre].sistema, f"falta el estatus de sistema {nombre}")
    bloquea(lambda: frappe.delete_doc(conf.DOCTYPE_ESTATUS, conf.ESTATUS_ACTIVO), "no se puede borrar")
    sin_estatus = frappe.get_all(conf.DOCTYPE, filters={conf.CAMPO_ESTATUS: ["in", ["", None]]}, pluck="name")
    verifica(not sin_estatus, f"órdenes sin estatus: {sin_estatus}")
    for tipo in conf.TIPOS_ORDEN:
        verifica(orden(tipo_orden=tipo, inventario=False).estatus == conf.ESTATUS_ACTIVO, f"una orden nueva de {tipo} debe nacer Activa")
    campo = frappe.get_meta(conf.DOCTYPE).get_field(conf.CAMPO_ESTATUS)
    verifica(campo.in_standard_filter and campo.in_list_view and campo.allow_on_submit,
             "el estatus debe estar en filtros y lista, y ser editable en órdenes terminadas")


@caso
def estatus_manual_y_filtro():
    o = orden(placas="REG20")
    o.estatus = conf.ESTATUS_INACTIVO
    o.save()
    o = avanza(o, "Enviar a Recepción")
    verifica(o.estatus == conf.ESTATUS_INACTIVO, "avanzar un paso no debe cambiar un estatus capturado a mano")
    visibles = frappe.get_list(conf.DOCTYPE, filters={conf.CAMPO_ESTATUS: conf.ESTATUS_INACTIVO}, pluck="name")
    verifica(o.name in visibles, "el filtro por estatus de la lista no encuentra la orden")
    from taller.taller.report.rentabilidad_orden_taller.rentabilidad_orden_taller import execute
    _, filas, _, _ = execute({"estatus": conf.ESTATUS_INACTIVO})
    verifica(filas and all(f.estatus == conf.ESTATUS_INACTIVO for f in filas), "el filtro de estatus del reporte no funciona")
    bloquea(lambda: frappe.get_doc(conf.DOCTYPE, o.name).update({"estatus": "No existe"}).save(), "No existe")


@caso
def estatus_en_orden_terminada():
    o = orden(tipo_orden=MECANICA, vin=VIN_TOYOTA, conceptos=[{"item_code": "SRV-LAV", "qty": 1}],
              diagnostico="Revisión", hallazgo_adicional="", checklist_calidad_ok=1, recibido_por="Cliente",
              fecha_entrega=now_datetime())
    enviar("Quotation", documentos.crear_cotizacion(o.name)[0])
    enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    enviar("Sales Invoice", documentos.crear_facturas(o.name)[0])
    pagar(o)
    o.reload()
    o = avanza(o, "Enviar a Recepción", "Completar", "Enviar a Diagnóstico", "Completar", "Enviar a Cotización",
               "Completar", "Enviar a Autorización del cliente", "Completar", "Enviar a Refacciones", "Completar",
               "Enviar a Reparación", "Completar", "Enviar a Hallazgo adicional", "Anular",
               "Enviar a Control de calidad y ruta", "Completar", "Enviar a Lavado", "Completar", "Enviar a Entrega",
               "Completar", "Enviar a Cobro", "Completar", "Enviar a Facturación", "Completar")
    verifica(o.docstatus == 1 and o.estatus == conf.ESTATUS_TERMINADO, f"terminada: {o.docstatus} {o.estatus}")
    o.estatus = conf.ESTATUS_INACTIVO
    o.save()  # actualización después de enviar (allow_on_submit)
    verifica(frappe.db.get_value(conf.DOCTYPE, o.name, conf.CAMPO_ESTATUS) == conf.ESTATUS_INACTIVO,
             "no se pudo cambiar el estatus de una orden terminada")


@caso
def inventario_obligatorio_en_recepcion():
    o = orden(placas="REG30", inventario=False)
    inv = frappe.get_doc(conf.DOCTYPE_INVENTARIO, o.inventario)
    verifica(inv.orden_taller == o.name and inv.momento == conf.MOMENTO_RECEPCION and inv.docstatus == 0,
             f"inventario al crear la orden: {inv.orden_taller} {inv.momento} {inv.docstatus}")
    verifica(len(inv.accesorios) == len(conf.ACCESORIOS_INVENTARIO) == 28, f"accesorios precargados {len(inv.accesorios)}")
    verifica(inv.placas == "REG30" and inv.cliente == o.cliente, "el inventario no trajo los datos de la orden")
    bloquea(lambda: frappe.get_doc({"doctype": conf.DOCTYPE_INVENTARIO, "orden_taller": o.name}).insert(),
            "ya tiene el inventario")
    o = avanza(o, "Enviar a Recepción")
    valuacion_manual(o)
    bloquea(lambda: apply_workflow(o, "Completar"), "inventario")
    o.reload()
    bloquea(lambda: apply_workflow(o, "Anular"), "inventario")
    o.reload()

    sin_firmas = levantar_inventario(o, enviar=False, firma_entrega=None)
    bloquea(lambda: sin_firmas.submit(), "firma de quien entrega")
    sin_firmas.reload()
    sin_firmas.fotos = [f for f in sin_firmas.fotos if f.angulo != "Placas"]
    sin_firmas.firma_entrega = firma()
    sin_firmas.save()
    bloquea(lambda: sin_firmas.submit(), "Placas")
    sin_firmas.reload()
    sin_firmas.append("fotos", {"imagen": sin_firmas.fotos[0].imagen, "angulo": "Placas"})
    sin_firmas.append("danos", {"zona": "Cofre", "codigo": "G", "tamano_cm": 10})
    sin_firmas.save()
    bloquea(lambda: sin_firmas.submit(), "daños 1")
    sin_firmas.reload()
    sin_firmas.danos[0].foto = subir_foto(sin_firmas.doctype, sin_firmas.name)
    sin_firmas.update({"kilometraje": 45210, "numero_motor": "MOT123", "transmision": "Automática"})
    sin_firmas.save()
    sin_firmas.submit()

    foto = sin_firmas.fotos[0]
    verifica(foto.imagen.startswith("/private/") and foto.miniatura and foto.miniatura.startswith("/private/"),
             f"la foto debe quedar privada y con miniatura: {foto.imagen} {foto.miniatura}")
    verifica(foto.etapa == conf.MOMENTO_RECEPCION and foto.tomada_por and foto.fecha, "faltan etapa, autor o fecha de la foto")
    verifica(sin_firmas.danos[0].foto.startswith("/private/"), f"foto del daño pública: {sin_firmas.danos[0].foto}")
    o = avanza(frappe.get_doc(conf.DOCTYPE, o.name), "Completar")
    verifica(o.workflow_state == "Recepción - Completado", o.workflow_state)
    verifica(o.kilometraje == 45210, f"kilometraje en la orden {o.kilometraje}")
    if o.vehiculo:
        verifica(frappe.db.get_value(conf.DOCTYPE_VEHICULO, o.vehiculo, "numero_motor") == "MOT123",
                 "el número de motor no pasó al vehículo")


@caso
def inventario_en_recoleccion():
    o = orden(tipo_flujo="Agencia", requiere_recoleccion=1, cliente=cliente("Agencia Inv", "Agencia"),
              direccion_recoleccion="Av. Siempre Viva 742", inventario=False)
    inv = frappe.get_doc(conf.DOCTYPE_INVENTARIO, o.inventario)
    verifica(inv.momento == conf.MOMENTO_RECOLECCION and inv.direccion_recoleccion, f"momento {inv.momento}")
    o = avanza(o, "Programar Recolección")
    bloquea(lambda: apply_workflow(o, "Completar"), "inventario")
    inv = levantar_inventario(o, tipo_traslado="Grúa")
    o = avanza(frappe.get_doc(conf.DOCTYPE, o.name), "Completar", "Enviar a Recepción")
    verifica(o.workflow_state == "Recepción - En Proceso", o.workflow_state)
    llegada = add_to_date(now_datetime(), hours=-1)
    inv.reload()
    inv.update({"recibido_por": "Administrator", "fecha_recepcion": llegada, "firma_recepcion": firma()})
    inv.save()  # después de enviar (allow_on_submit)
    verifica(str(frappe.db.get_value(conf.DOCTYPE, o.name, "fecha_ingreso"))[:16] == str(llegada)[:16],
             "la llegada al taller no pasó a la fecha de ingreso de la orden")
    otra = orden(inventario=False)
    otra.requiere_recoleccion = 1
    otra.save()
    verifica(frappe.db.get_value(conf.DOCTYPE_INVENTARIO, otra.inventario, "momento") == conf.MOMENTO_RECOLECCION,
             "al pedir recolección, el inventario sin enviar debe pasar a Recolección")


@caso
def ambos_mecanica_y_carroceria():
    o = orden(tipo_orden=AMBOS, placas="REG31")
    verifica([p.paso for p in o.pasos] == conf.SECUENCIA_AMBOS, f"pasos de Ambos {[p.paso for p in o.pasos]}")
    o = avanza(o, "Enviar a Recepción")
    bloquea(lambda: apply_workflow(o, "Completar"), "valuación")  # regla de Hojalatería y Pintura
    o.reload()
    valuacion_manual(o)
    o = avanza(o, "Completar", "Enviar a Diagnóstico")
    bloquea(lambda: apply_workflow(o, "Completar"), "diagnóstico")  # regla de Mecánica
    o.reload()
    o.diagnostico = "Suspensión y golpe en cofre"
    o.save()
    o = avanza(o, "Completar", "Enviar a Cotización")
    enviar("Quotation", documentos.crear_cotizacion(o.name)[0])
    o.reload()
    o.presupuesto_aprobado = 1
    o.save()
    o = avanza(o, "Completar", "Enviar a Autorización del cliente", "Completar", "Enviar a Refacciones",
               "Completar", "Enviar a Reparación", "Completar", "Enviar a Hallazgo adicional", "Anular",
               "Enviar a Carrocería", "Completar", "Enviar a Preparación", "Completar", "Enviar a Pintura",
               "Completar", "Enviar a Armado", "Completar", "Enviar a Pulido", "Completar",
               "Enviar a Control de calidad y ruta")
    verifica({"Retrabajo a Reparación", "Retrabajo a Carrocería", "Retrabajo a Pintura"} <= acciones(o),
             f"retrabajo de Ambos: {acciones(o)}")
    o = avanza(o, "Retrabajo a Carrocería")
    verifica(estado_paso(o)["Carrocería"] == "En Proceso" and estado_paso(o)["Pulido"] is None,
             f"retrabajo a Carrocería: {estado_paso(o)}")
    from taller.flujo.reglas import obtener_reglas
    tipos = {r.name: frappe.db.get_value(conf.DOCTYPE_REGLAS, r.name, "tipo_orden") for r in obtener_reglas("Particular", AMBOS)}
    verifica({HYP, MECANICA, "Todos"} <= set(tipos.values()), f"reglas de Ambos {set(tipos.values())}")
    hyp = avanza(orden(placas="REG32"), "Enviar a Recepción")
    valuacion_manual(hyp)
    hyp = avanza(hyp, "Completar")
    verifica("Enviar a Diagnóstico" not in acciones(hyp), "Hojalatería y Pintura no debe pasar a Diagnóstico")


@caso
def costeo_solo_jefe_y_facturista():
    meta = frappe.get_meta(conf.DOCTYPE)
    for campo in costeo.CAMPOS_COSTEO + ["ingresos"]:
        verifica(meta.get_field(campo).permlevel == 1, f"{campo} debe tener nivel de permiso 1")
    con_nivel_1 = set(frappe.get_all("Custom DocPerm", filters={"parent": conf.DOCTYPE, "permlevel": 1, "read": 1},
                                     pluck="role"))
    verifica(set(conf.ROLES_COSTEO) <= con_nivel_1, f"roles con nivel 1: {con_nivel_1}")
    verifica("Hojalatero" not in con_nivel_1 and "Asesor de Servicio" not in con_nivel_1,
             f"técnicos y asesores no deben ver el costeo: {con_nivel_1}")


@caso
def zonas_y_fotos_de_la_orden():
    zonas = frappe.get_all(conf.DOCTYPE_ZONA, fields=["numero", "zona"], order_by="numero asc")
    verifica([z.numero for z in zonas] == list(range(1, 20)), f"zonas de carrocería {[z.numero for z in zonas]}")
    o = orden(placas="REG33")
    o = avanza(o, "Enviar a Recepción")
    original = foto_de_celular()
    o.append("fotos", {"imagen": subir_foto(o.doctype, o.name, original), "zona": "Cofre",
                       "comentario": "Golpe antes de reparar"})
    o.save()
    f = o.fotos[0]
    verifica(f.imagen.startswith("/private/") and f.miniatura and f.etapa == "Recepción" and f.paso == "Recepción",
             f"foto de la orden: {f.imagen} {f.miniatura} {f.etapa} {f.paso}")
    orden_campos = [c.fieldname for c in frappe.get_meta(conf.DOCTYPE).fields]
    verifica(orden_campos.index("sec_calidad") < orden_campos.index("fotos") < orden_campos.index("sec_factura"),
             "las fotos de la orden deben estar en Calidad y entrega")
    grande = frappe.get_doc("File", {"file_url": f.imagen})
    verifica(grande.is_private, "el File de la foto debe ser privado")
    verifica(len(original) > fotos_unidad.LIMITE_BYTES and grande.file_size < len(original) / 2,
             f"la foto grande no se optimizó: {len(original)} -> {grande.file_size} bytes")


def empleado(nombre, usuario=None):
    return frappe.get_doc({"doctype": "Employee", "first_name": f"REG {nombre}", "gender": "Male",
                           "date_of_birth": "1990-01-01", "date_of_joining": "2020-01-01", "status": "Active",
                           "company": frappe.defaults.get_global_default("company"), "user_id": usuario}).insert().name


@caso
def recoleccion_por_omision_y_direccion_de_agencia():
    verifica(frappe.new_doc(conf.DOCTYPE).requiere_recoleccion == 1, "Requiere recolección debe venir activado")
    agencia = cliente("Agencia Dirección", "Agencia")
    frappe.get_doc({"doctype": "Address", "address_title": "REG Agencia", "address_type": "Billing",
                    "address_line1": "Av. Reforma 100", "city": "CDMX", "country": "Mexico",
                    "is_primary_address": 1, "links": [{"link_doctype": "Customer", "link_name": agencia}]}).insert()
    o = orden(tipo_flujo="Agencia", cliente=agencia, requiere_recoleccion=1, inventario=False)
    verifica("Av. Reforma 100" in (o.direccion_recoleccion or ""), f"dirección de recolección: {o.direccion_recoleccion!r}")
    verifica(frappe.db.get_value(conf.DOCTYPE_INVENTARIO, o.inventario, "momento") == conf.MOMENTO_RECOLECCION,
             "el inventario de una orden con recolección se levanta en Recolección")
    a_mano = orden(tipo_flujo="Agencia", cliente=agencia, requiere_recoleccion=1, inventario=False,
                   direccion_recoleccion="Patio de la agencia, puerta 3")
    verifica(a_mano.direccion_recoleccion == "Patio de la agencia, puerta 3", "no debe pisar una dirección capturada")
    particular = orden(requiere_recoleccion=1, inventario=False)
    verifica(not particular.direccion_recoleccion, "en Particular la dirección no se llena sola")
    mec = orden(tipo_orden=MECANICA, requiere_recoleccion=1, inventario=False)
    verifica(frappe.db.get_value(conf.DOCTYPE_INVENTARIO, mec.inventario, "momento") == conf.MOMENTO_RECEPCION,
             "Mecánica no tiene Recolección: su inventario es de Recepción")
    mec = avanza(mec, "Enviar a Recepción")
    verifica(mec.workflow_state == "Recepción - En Proceso", mec.workflow_state)


@caso
def pasos_con_empleado_y_horas_editables():
    yo = empleado("Asesor", "Administrator")
    pintor = empleado("Pintor")
    o = avanza(orden(placas="REG40"), "Enviar a Recepción")
    fila = next(f for f in o.pasos if f.paso == "Recepción")
    verifica(fila.empleado == yo, f"empleado del paso {fila.empleado}, esperado {yo}")
    retrocede_inicio(o, "Recepción", 2)
    next(f for f in o.pasos if f.paso == "Recepción").empleado = pintor
    o.save()
    valuacion_manual(o)
    o = avanza(o, "Completar")
    fila = next(f for f in o.pasos if f.paso == "Recepción")
    verifica(fila.empleado == pintor and flt(fila.horas_reales) >= 1.9, f"paso: {fila.empleado} {fila.horas_reales}")
    empleados = frappe.get_all("Timesheet", filters={"parent_project": o.proyecto, "docstatus": 1}, pluck="employee")
    verifica(pintor in empleados, f"el Timesheet debe ir al empleado del paso: {empleados}")
    fila.horas_reales = 3.5
    o.save()
    verifica(flt(frappe.db.get_value("Paso Orden Taller", fila.name, "horas_reales")) == 3.5, "horas reales no editables")
    verifica(flt(o.total_horas_reales) == flt(sum(flt(f.horas_reales) for f in o.pasos), 2) >= 3.5
             and flt(o.total_horas_estimadas) == flt(sum(flt(f.horas_estimadas) for f in o.pasos), 2) > 0,
             f"totales de horas {o.total_horas_estimadas} / {o.total_horas_reales}")
    fila = next(f for f in o.pasos if f.paso == "Recepción")
    fila.horas_reales = -1
    bloquea(lambda: o.save(), "negativas")
    campos = {f.fieldname: f for f in frappe.get_meta("Paso Orden Taller").fields}
    verifica(campos["empleado"].in_list_view and not campos["usuario"].in_list_view and not campos["horas_reales"].read_only,
             "la tabla debe mostrar Empleado (no Usuario) y dejar editar las horas reales")



@caso
def agencia_en_inventario_y_empleado_por_nombre():
    orden_meta = frappe.get_meta(conf.DOCTYPE)
    verifica(not any(orden_meta.has_field(c) for c in ("sec_agencia", "orden_agencia", "asesor_agencia", "descripcion_danos")),
             "la Orden Taller ya no lleva la sección Agencia ni la descripción de daños")
    meta = frappe.get_meta(conf.DOCTYPE_INVENTARIO)
    campos = [f.fieldname for f in meta.fields]
    firmas = campos[campos.index("sec_firmas"):campos.index("sec_recepcion")]
    verifica({"orden_agencia", "asesor_agencia"} <= set(firmas), f"campos de Firmas y conformidad: {firmas}")
    verifica(all(not meta.get_field(c).read_only and meta.get_field(c).allow_on_submit
                 for c in ("orden_agencia", "asesor_agencia")), "los campos de agencia deben capturarse en el inventario")

    o = orden(tipo_flujo="Agencia", cliente=cliente("Agencia Inventario", "Agencia"), placas="REG50", inventario=False)
    inv = levantar_inventario(o, asesor_agencia="Asesor REG")
    o.reload()
    valuacion_manual(o)
    o = avanza(o, "Enviar a Recepción", "Completar")
    bloquea(lambda: avanza(o, "Enviar a Carrocería"), "orden de la agencia")
    inv.reload()
    inv.orden_agencia = "AG-123"
    inv.save()
    o.reload()
    o = avanza(o, "Enviar a Carrocería")
    verifica(o.workflow_state == "Carrocería - En Proceso", o.workflow_state)
    verifica(frappe.db.get_value(conf.DOCTYPE_INVENTARIO, inv.name, "asesor_agencia") == "Asesor REG", "asesor de la agencia")

    verifica(frappe.get_meta("Employee").show_title_field_in_link, "los Link a Employee deben mostrar el nombre")
    pintor = empleado("Nombre Apellido")
    titulo = frappe.db.get_value("Employee", pintor, "employee_name")
    verifica(titulo == "REG Nombre Apellido", f"nombre del empleado {titulo}")



@caso
def valuacion_ligada_desde_que_se_crea():
    o = orden(placas="REG60")
    v = frappe.get_doc({"doctype": "Valuacion Taller", "orden_taller": o.name, "origen": "Captura manual",
                        "partidas": [{"tipo": "Otro", "descripcion": "Lavado", "cantidad": 1, "precio_unitario": 250}]}).insert()
    o.reload()
    verifica(o.valuacion == v.name and not o.valuacion_aprobada and flt(o.valuacion_total) == flt(v.total) > 0,
             f"borrador: {o.valuacion} aprobada={o.valuacion_aprobada} total={o.valuacion_total}")
    v.delete()
    verifica(not frappe.db.get_value(conf.DOCTYPE, o.name, "valuacion"), "al borrar la valuación la orden queda sin link")
    v = valuacion_manual(o)
    verifica(o.valuacion == v.name and o.valuacion_aprobada and flt(o.valuacion_total) == flt(v.total),
             f"enviada: {o.valuacion} aprobada={o.valuacion_aprobada} total={o.valuacion_total}/{v.total}")
    v.cancel()
    o.reload()
    verifica(not o.valuacion and not o.valuacion_aprobada, f"cancelada: {o.valuacion} aprobada={o.valuacion_aprobada}")
    meta = frappe.get_meta(conf.DOCTYPE)
    verifica(meta.get_field("valuacion").fieldtype == "Link" and meta.get_field("inventario").fieldtype == "Link",
             "valuación e inventario son links")



@caso
def conceptos_ligados_a_la_valuacion():
    from taller.patches.v0_12 import conceptos_de_valuacion

    o = orden(placas="REG70")
    v = valuacion_manual(o)
    partidas = {p.name for p in v.partidas}
    verifica(len(o.conceptos) == 2 and all(c.de_valuacion and c.partida_valuacion in partidas for c in o.conceptos),
             f"conceptos de la valuación: {[(c.de_valuacion, c.partida_valuacion) for c in o.conceptos]}")
    o.conceptos[0].rate = flt(o.conceptos[0].rate) + 10
    bloquea(lambda: o.save(), "no se pueden cambiar")
    o.reload()
    o.remove(o.conceptos[1])
    bloquea(lambda: o.save(), "se quitó")
    o.reload()
    o.append("conceptos", {"item_code": "SRV-LAV", "qty": 1, "descripcion": "Hallazgo"})
    o.save()
    verifica(len(o.conceptos) == 3 and not o.conceptos[2].de_valuacion, "los extras se agregan sin ligar")

    # El parche liga los conceptos de órdenes anteriores si no se editaron
    frappe.db.sql("""update `tabConcepto Orden Taller` set de_valuacion = 0, partida_valuacion = null
                     where parent = %s""", o.name)
    conceptos_de_valuacion.execute()
    o.reload()
    verifica([c.de_valuacion for c in o.conceptos] == [1, 1, 0], f"parche: {[c.de_valuacion for c in o.conceptos]}")

    v.cancel()
    o.reload()
    verifica(not any(c.de_valuacion or c.partida_valuacion for c in o.conceptos), "al cancelar la valuación se desligan")
    o.conceptos[0].rate = 100
    o.save()


@caso
def borrar_datos_de_prueba():
    from taller.erp import limpieza

    recibir_inventario("MAT-BASE", 5, 600)
    existencia = lambda: flt(frappe.db.get_value("Bin", {"item_code": "MAT-BASE", "warehouse": ALMACEN}, "actual_qty"))
    antes = existencia()
    estatus, reglas = frappe.db.count(conf.DOCTYPE_ESTATUS), frappe.db.count(conf.DOCTYPE_REGLAS)
    o = orden(placas="LIMP1", checklist_calidad_ok=1, recibido_por="Cliente", fecha_entrega=now_datetime())
    valuacion_manual(o)
    o.append("conceptos", {"item_code": "MAT-BASE", "qty": 1})
    o.save()
    subir_foto(o.doctype, o.name)
    enviar("Quotation", documentos.crear_cotizacion(o.name)[0])
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    pagar(o, 1000)
    si = enviar("Sales Invoice", documentos.crear_facturas(o.name)[0])
    pagar(o)
    o.reload()
    o = avanza(o, "Enviar a Recepción", "Completar", "Enviar a Carrocería")
    retrocede_inicio(o, "Carrocería", 2)
    o = avanza(o, "Completar", "Enviar a Preparación", "Anular", "Enviar a Pintura", "Anular", "Enviar a Armado",
               "Anular", "Enviar a Pulido", "Anular", "Enviar a Control de calidad", "Completar", "Enviar a Lavado",
               "Completar", "Enviar a Entrega", "Completar", "Enviar a Cobro", "Completar", "Enviar a Facturación",
               "Completar")
    verifica(o.docstatus == 1, f"la orden debía quedar enviada ({o.workflow_state})")
    # Otra orden del mismo cliente que no se borra
    ajena = orden(cliente=o.cliente, placas="LIMP2")
    verifica(existencia() == antes - 1, f"la factura no descontó inventario ({antes} -> {existencia()})")

    objetivos = dict(limpieza.objetivos([o.name], clientes=True))
    verifica(all(objetivos.get(dt) for dt in ("Payment Entry", "Sales Invoice", "Sales Order", "Quotation",
                                              "Timesheet", "Valuacion Taller", "Inventario", "Project")),
             f"faltan documentos por borrar: { {dt: len(n) for dt, n in objetivos.items()} }")
    bloquea(lambda: limpieza.borrar("borrar", ordenes=[o.name], commit=False), "BORRAR")
    limpieza.borrar(limpieza.CONFIRMACION, clientes=True, ordenes=[o.name], commit=False)

    quedan = {dt: [n for n in nombres if frappe.db.exists(dt, n)] for dt, nombres in objetivos.items()
              if dt != "Customer"}
    verifica(not any(quedan.values()), f"quedaron documentos: {quedan}")
    vouchers = objetivos["Sales Invoice"] + objetivos["Payment Entry"]
    verifica(not frappe.db.exists("GL Entry", {"voucher_no": ["in", vouchers]}), "quedaron asientos contables")
    verifica(not frappe.db.exists("Stock Ledger Entry", {"voucher_no": ["in", objetivos["Sales Invoice"]]}),
             "quedaron movimientos de inventario")
    verifica(not frappe.db.exists("File", {"attached_to_doctype": ["in", limpieza.DOCTYPES_TALLER],
                                           "attached_to_name": ["in", [o.name] + objetivos["Inventario"]]}),
             "quedaron fotos de la orden")
    verifica(existencia() == antes, f"el inventario no regresó ({existencia()} y antes {antes})")
    verifica(frappe.db.exists("Orden Taller", ajena.name) and frappe.db.exists(conf.DOCTYPE_INVENTARIO, ajena.inventario),
             "se borró una orden que no estaba en la lista")
    verifica(frappe.db.exists("Customer", o.cliente), "se borró un cliente que aún usa otra orden")
    verifica(frappe.db.exists("Item", "MAT-BASE") and frappe.db.count(conf.DOCTYPE_ESTATUS) == estatus
             and frappe.db.count(conf.DOCTYPE_REGLAS) == reglas, "se tocaron los catálogos")
    verifica(not frappe.db.exists("Sales Order", so.name) and not frappe.db.exists("Sales Invoice", si.name),
             "quedó la venta")


def valuacion_audatex(pdf):
    from taller.taller.doctype.valuacion_taller.valuacion_taller import leer_pdf

    o = orden(tipo_flujo="Aseguradora", aseguradora=cliente("Aseguradora PDF", "Aseguradora"))
    v = frappe.get_doc({"doctype": "Valuacion Taller", "orden_taller": o.name, "origen": "Audatex"})
    v.flags.ignore_mandatory = True
    v.insert()
    archivo = frappe.get_doc({"doctype": "File", "file_name": "VALUACION.pdf", "is_private": 1,
                              "attached_to_doctype": "Valuacion Taller", "attached_to_name": v.name,
                              "content": open(pdf, "rb").read()}).insert()
    v.archivo_pdf = archivo.file_url
    v.save()
    leer_pdf(v.name)
    v.reload()
    verifica(len(v.partidas) > 0 and abs(flt(v.diferencia)) <= 1, f"partidas={len(v.partidas)} diferencia={v.diferencia}")
    original = v.partidas[0].precio_unitario
    v.partidas[0].precio_unitario = flt(original) + 100
    v.save()
    bloquea(lambda: v.submit(), "Corrige las partidas")
    v.reload()
    v.partidas[0].precio_unitario = original
    v.save()
    v.submit()
    o.reload()
    verifica(o.valuacion_aprobada and o.numero_siniestro and o.vehiculo, "la valuación no llenó la orden")
    so = enviar("Sales Order", documentos.crear_ordenes_venta(o.name)[0])
    verifica(abs(flt(so.grand_total) - flt(v.total_documento)) <= 1, f"orden de venta {so.grand_total} vs PDF {v.total_documento}")


# ==========================================================================
# Ejecución
# ==========================================================================
def archivos_en_disco():
    """URL de cada archivo físico del sitio (/files/... y /private/files/...)."""
    import os

    urls = set()
    for carpeta, prefijo in ((("public", "files"), "/files/"), (("private", "files"), "/private/files/")):
        ruta = frappe.get_site_path(*carpeta)
        if os.path.isdir(ruta):
            urls |= {prefijo + n for n in os.listdir(ruta) if os.path.isfile(os.path.join(ruta, n))}
    return urls


def borrar_archivos_huerfanos(antes):
    """La regresión revierte la base de datos, pero las fotos que subió siguen en disco.
    Borra las que no tienen File: las nuevas de esta corrida y las reg_* de corridas viejas."""
    import os

    borrados = 0
    for url in archivos_en_disco():
        nombre = url.rsplit("/", 1)[-1]
        if (url in antes and not nombre.startswith("reg_")) or frappe.db.exists("File", {"file_url": url}):
            continue
        carpeta = ("private", "files") if url.startswith("/private/") else ("public", "files")
        os.remove(frappe.get_site_path(*carpeta, nombre))
        borrados += 1
    return borrados


def desactivar_emisores():
    """Apaga el Emisor CFDI dentro de la transacción: el resultado no depende de que el sitio ya timbre.

    Los clientes de prueba no tienen datos fiscales; los casos de CFDI activan su emisor con preparar_cfdi().
    """
    if frappe.db.exists("DocType", "Emisor CFDI"):
        frappe.db.set_value("Emisor CFDI", {"activo": 1}, "activo", 0, update_modified=False)


def uno(nombre):
    """Corre un solo caso con traceback completo (para depurar)."""
    global ALMACEN
    frappe.set_user("Administrator")
    from taller.erp.configuracion_empresa import almacen_predeterminado
    ALMACEN = almacen_predeterminado()
    try:
        desactivar_emisores()
        globals()[nombre]()
        print("OK")
    finally:
        frappe.db.rollback()


def correr(pdf=None, estados=None):
    global ALMACEN
    archivos_antes = archivos_en_disco()
    frappe.set_user("Administrator")
    frappe.get_doc("User", "Administrator").add_roles(conf.ROL_SUPERVISOR)
    from taller.erp.configuracion_empresa import almacen_predeterminado
    ALMACEN = almacen_predeterminado()
    estados = [estados] if isinstance(estados, str) else (estados or [])
    casos = list(CASOS) + ([lambda: valuacion_audatex(pdf)] if pdf else []) \
        + ([lambda: estados_de_cuenta_reales(estados)] if estados else [])
    nombres = [c.__name__ for c in CASOS] + (["valuacion_audatex"] if pdf else []) \
        + (["estados_de_cuenta_reales"] if estados else [])

    resultados = []
    try:
        desactivar_emisores()
        for nombre, funcion in zip(nombres, casos):
            frappe.db.savepoint("regresion")
            frappe.local.message_log = []
            try:
                funcion()
                resultados.append((nombre, "OK", ""))
            except Fallo as e:
                resultados.append((nombre, "FALLA", str(e)))
            except Exception:
                resultados.append((nombre, "ERROR", traceback.format_exc(limit=3).strip().splitlines()[-1]))
            finally:
                frappe.db.rollback(save_point="regresion")
                frappe.local.message_log = []
    finally:
        frappe.db.rollback()
        huerfanos = borrar_archivos_huerfanos(archivos_antes)

    for nombre, estado, detalle in resultados:
        print(f"{estado:6} {nombre}" + (f"  ->  {detalle}" if detalle else ""))
    ok = sum(1 for _, estado, _ in resultados if estado == "OK")
    print(f"\n{ok}/{len(resultados)} casos correctos" + ("" if pdf else " (sin PDF: se omitió valuacion_audatex)"))
    if huerfanos:
        print(f"{huerfanos} archivo(s) de prueba borrados del disco")
    return ok == len(resultados)
