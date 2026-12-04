// Botón para regresar a la Orden Taller desde los documentos de ERPNext que genera
// (taller/erp/documentos.py). Se carga en Quotation, Sales Order y Sales Invoice (hooks.py).
// En una factura de varias órdenes hay un botón por orden.
["Quotation", "Sales Order", "Sales Invoice"].forEach((doctype) => {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			if (frm.doc.orden_taller) {
				frm.add_custom_button(__("Orden de taller"), () =>
					frappe.set_route("Form", "Orden Taller", frm.doc.orden_taller)
				);
			} else if (doctype === "Sales Invoice") {
				// Factura de varias órdenes: cada renglón lleva la suya
				const ordenes = [...new Set((frm.doc.items || []).map((i) => i.orden_taller).filter(Boolean))];
				ordenes.forEach((orden) =>
					frm.add_custom_button(orden, () => frappe.set_route("Form", "Orden Taller", orden), __("Órdenes de taller"))
				);
			}
		},
	});
});
