"""
Borra los datos de prueba del taller: las órdenes y todo lo que cuelga de ellas.

Desde el Desk: Configuracion Taller > "Borrar datos de prueba del taller" (solo
System Manager). Desde la terminal:

    bench --site <sitio> execute taller.erp.limpieza.borrar --kwargs "{'confirmar': 'BORRAR'}"

Solo toca documentos ligados a una Orden Taller (campo orden_taller o el proyecto de
la orden), nunca otras transacciones de ERPNext. Lo enviado se cancela antes de
borrarse, así ERPNext revierte y elimina sus asientos y movimientos de inventario.
Conserva catálogos, cuentas, usuarios, roles, estatus, reglas y Configuracion Taller.
Con clientes=True borra también los clientes de las órdenes que ya no usa nada más.
"""

import frappe
from frappe import _

ORDEN = "Orden Taller"
CONFIRMACION = "BORRAR"
# Asientos que ERPNext deja (marcados como cancelados) al cancelar y borrar un documento
LIBROS = ["GL Entry", "Payment Ledger Entry", "Stock Ledger Entry", "Advance Payment Ledger Entry"]
# Doctypes del taller que llevan fotos y firmas adjuntas
DOCTYPES_TALLER = ["Valuacion Taller", "Inventario", ORDEN, "Vehiculo Taller"]


def objetivos(ordenes=None, clientes=False):
    """Documentos a borrar, en el orden en que se borran (lo que depende va primero).
    `ordenes` limita a esas órdenes (la regresión limpia solo lo suyo); sin ella, todas."""
    if ordenes is None:
        ordenes = frappe.get_all(ORDEN, pluck="name")
    ordenes = list(ordenes) or ["-"]
    datos = frappe.get_all(ORDEN, {"name": ["in", ordenes]},
                           ["proyecto", "vehiculo", "cliente", "aseguradora"])
    proyectos = [d.proyecto for d in datos if d.proyecto] or ["-"]
    ligados = {"orden_taller": ["in", ordenes]}

    so = frappe.get_all("Sales Order", ligados, pluck="name")
    # Las facturas de varias órdenes llevan la orden en cada renglón, no en el encabezado
    si = sorted({*frappe.get_all("Sales Invoice", ligados, pluck="name"),
                 *frappe.get_all("Sales Invoice Item", {"orden_taller": ["in", ordenes],
                                                         "parenttype": "Sales Invoice"}, pluck="parent")})
    pagos = frappe.get_all("Payment Entry Reference", {"reference_name": ["in", so + si or ["-"]]},
                           pluck="parent", distinct=True)
    hojas = {*frappe.get_all("Timesheet", {"parent_project": ["in", proyectos]}, pluck="name"),
             *frappe.get_all("Timesheet Detail", {"project": ["in", proyectos]}, pluck="parent")}
    inventarios = frappe.get_all("Inventario", ligados, ["name", "vehiculo"])
    vehiculos = {d.vehiculo for d in datos} | {i.vehiculo for i in inventarios}

    lista = [
        ("Payment Entry", sorted(pagos)),
        ("Sales Invoice", si),
        ("Sales Order", so),
        ("Quotation", frappe.get_all("Quotation", ligados, pluck="name")),
        ("Stock Entry", frappe.get_all("Stock Entry", {"project": ["in", proyectos]}, pluck="name")),
        ("Timesheet", sorted(hojas)),
        ("Valuacion Taller", frappe.get_all("Valuacion Taller", ligados, pluck="name")),
        ("Inventario", [i.name for i in inventarios]),
        (ORDEN, [o for o in ordenes if o != "-"]),
        ("Vehiculo Taller", sorted(v for v in vehiculos if v)),
        ("Task", frappe.get_all("Task", {"project": ["in", proyectos]}, pluck="name")),
        ("Project", [p for p in proyectos if p != "-"]),
    ]
    if clientes:
        lista.append(("Customer", sorted({c for d in datos for c in (d.cliente, d.aseguradora) if c})))
    return lista


@frappe.whitelist()
def resumen(clientes=False):
    """Cuántos documentos de cada tipo se borrarían."""
    frappe.only_for("System Manager")
    return [{"doctype": dt, "etiqueta": _(dt), "cantidad": len(nombres)}
            for dt, nombres in objetivos(clientes=frappe.parse_json(clientes))]


@frappe.whitelist()
def iniciar_borrado(confirmar=None, clientes=False):
    """Encola el borrado (puede tardar con muchas fotos y facturas)."""
    frappe.only_for("System Manager")
    _validar_confirmacion(confirmar)
    frappe.enqueue("taller.erp.limpieza.borrar", queue="long", timeout=3600,
                   confirmar=confirmar, clientes=frappe.parse_json(clientes), avisar=frappe.session.user)
    return _("El borrado de los datos de prueba empezó. Te avisaremos al terminar.")


def borrar(confirmar=None, clientes=False, ordenes=None, avisar=None, commit=True):
    """Borra los documentos de objetivos(). Devuelve {doctype: cantidad borrada}.
    commit=False deja la transacción abierta (la regresión la revierte)."""
    if frappe.session.user != "Administrator":
        frappe.only_for("System Manager")
    _validar_confirmacion(confirmar)

    # Los hooks de documentos.py y costeo.py no recalculan órdenes que se van a borrar
    frappe.flags.taller_limpieza = True
    borrados, conservados = {}, []
    try:
        for doctype, nombres in objetivos(ordenes, clientes):
            for nombre in nombres:
                if not frappe.db.exists(doctype, nombre):
                    continue
                if doctype == "Customer":
                    # Un cliente con otros documentos (fuera del taller) se queda
                    try:
                        frappe.delete_doc(doctype, nombre, ignore_permissions=True, delete_permanently=True)
                    except frappe.LinkExistsError:
                        frappe.clear_last_message()
                        conservados.append(nombre)
                        continue
                elif doctype == "Vehiculo Taller" and _vehiculo_en_uso(nombre):
                    continue
                else:
                    _borrar_documento(doctype, nombre)
                borrados[doctype] = borrados.get(doctype, 0) + 1
        sueltos = frappe.get_all("File", {"attached_to_doctype": ["in", DOCTYPES_TALLER],
                                          "attached_to_name": ["is", "set"]}, ["name", "attached_to_doctype", "attached_to_name"])
        for f in sueltos:
            if not frappe.db.exists(f.attached_to_doctype, f.attached_to_name):
                frappe.delete_doc("File", f.name, force=1, ignore_permissions=True, delete_permanently=True)
                borrados["File"] = borrados.get("File", 0) + 1
    finally:
        frappe.flags.taller_limpieza = False

    mensaje = _("Datos de prueba borrados: {0}").format(
        ", ".join(f"{_(dt)} {n}" for dt, n in borrados.items()) or _("nada"))
    if conservados:
        mensaje += ". " + _("Clientes conservados por tener otros documentos: {0}").format(", ".join(conservados))
    frappe.db.set_single_value("Configuracion Taller", "ultima_limpieza", mensaje)
    if commit:
        frappe.db.commit()
    if avisar:
        frappe.publish_realtime("msgprint", {"message": mensaje, "title": _("Datos de prueba")}, user=avisar)
    return borrados


def _borrar_documento(doctype, nombre):
    if doctype in DOCTYPES_TALLER:
        # Documentos del taller: sin asientos que revertir, y cancelarlos pasaría por el workflow
        if frappe.db.get_value(doctype, nombre, "docstatus") == 1:
            frappe.db.set_value(doctype, nombre, "docstatus", 2, update_modified=False)
    else:
        doc = frappe.get_doc(doctype, nombre)
        if doc.docstatus == 1:
            doc.flags.ignore_permissions = True
            doc.flags.ignore_links = True
            if doctype == "Sales Order" and doc.status == "Closed":
                doc.update_status("Draft")
                doc.reload()
            doc.cancel()
    frappe.delete_doc(doctype, nombre, force=1, ignore_permissions=True, delete_permanently=True)
    for libro in LIBROS:
        # Ya cancelados: no cambian saldos ni existencias
        if frappe.db.table_exists(libro):
            frappe.db.delete(libro, {"voucher_type": doctype, "voucher_no": nombre})


def _vehiculo_en_uso(vehiculo):
    """Un vehículo que sigue en otra orden, inventario o valuación no se borra."""
    return any(frappe.get_meta(dt).has_field("vehiculo") and frappe.db.exists(dt, {"vehiculo": vehiculo})
               for dt in ("Valuacion Taller", "Inventario", ORDEN))


def _validar_confirmacion(confirmar):
    if confirmar != CONFIRMACION:
        frappe.throw(_("Escribe {0} para confirmar el borrado.").format(CONFIRMACION))
