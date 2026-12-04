// Lista de Orden Taller: la columna Estatus con el color de su catálogo (Estatus Orden Taller).
// El indicador de la izquierda sigue mostrando el paso del workflow.
frappe.listview_settings["Orden Taller"] = {
	add_fields: ["estatus", "estado_cobro"],
	onload(listview) {
		// Una sola factura para varias órdenes del mismo cliente (agencias)
		listview.page.add_actions_menu_item(__("Facturar juntas"), () => facturar_juntas(listview), false);
		frappe.db.get_list("Estatus Orden Taller", { fields: ["name", "color"], limit: 0 }).then((filas) => {
			listview.taller_colores = Object.fromEntries(filas.map((f) => [f.name, (f.color || "gray").toLowerCase()]));
			listview.refresh();
		});
	},
	formatters: {
		estatus(value, df, doc) {
			if (!value) return "";
			const lista = cur_list && cur_list.doctype === "Orden Taller" ? cur_list : null;
			const color = (lista && lista.taller_colores && lista.taller_colores[value]) || "gray";
			const texto = frappe.utils.escape_html(__(value));
			return `<span class="indicator-pill ${color} filterable no-indicator-dot ellipsis"
				data-filter="estatus,=,${frappe.utils.escape_html(value)}" title="${texto}"><span class="ellipsis">${texto}</span></span>`;
		},
	},
};

function facturar_juntas(listview) {
	const ordenes = listview.get_checked_items(true);
	if (ordenes.length < 2) {
		frappe.msgprint(__("Selecciona al menos dos órdenes del mismo cliente con su orden de venta enviada."));
		return;
	}
	frappe.confirm(__("¿Crear una sola factura (borrador) con las {0} órdenes seleccionadas?", [ordenes.length]), () =>
		frappe.call({
			method: "taller.erp.documentos.facturar_ordenes",
			args: { ordenes },
			freeze: true,
			callback(r) {
				listview.clear_checked_items();
				listview.refresh();
				frappe.set_route("Form", "Sales Invoice", r.message);
			},
		})
	);
}
