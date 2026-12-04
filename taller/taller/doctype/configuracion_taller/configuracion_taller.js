// Configuración de la compañía del taller sin terminal: elige la compañía y sus cuentas
// y corre taller.erp.configuracion_empresa.configurar (botón "Configurar compañía").
const CAMPOS_CUENTA = [
	"cuenta_por_cobrar", "cuenta_por_pagar", "cuenta_ingreso_materiales", "cuenta_ingreso_servicios",
	"cuenta_costo", "cuenta_redondeo", "cuenta_caja", "cuenta_banco",
	"cuenta_tarjetas", "cuenta_comisiones", "cuenta_iva_acreditable",
];

frappe.ui.form.on("Configuracion Taller", {
	setup(frm) {
		CAMPOS_CUENTA.forEach((campo) =>
			frm.set_query(campo, () => ({ filters: { company: frm.doc.company, is_group: 0 } }))
		);
	},
	refresh(frm) {
		frm.add_custom_button(__("Configurar compañía"), () =>
			frappe.confirm(
				__("Se configurará la compañía {0} para el taller (cuentas, almacén, centro de costo, artículos y actividades). ¿Continuar?", [frm.doc.company || ""]),
				() => frm.call({ doc: frm.doc, method: "configurar_compania", freeze: true }).then((r) => {
					frm.reload_doc();
					frappe.msgprint(r.message);
				})
			)
		).addClass("btn-primary");
	},
	company(frm) {
		if (!frm.doc.company) return;
		frappe.call({
			method: "taller.taller.doctype.configuracion_taller.configuracion_taller.cuentas_sugeridas",
			args: { company: frm.doc.company },
		}).then(({ message }) => {
			// Las que no existen con el nombre sugerido quedan vacías para elegirlas
			CAMPOS_CUENTA.forEach((campo) => frm.set_value(campo, message[campo] || ""));
		});
	},
});

// Borrar datos de prueba (taller/erp/limpieza.py): primero el conteo, luego escribir BORRAR.
// Desde la pantalla de inicio del taller se llega con ?limpiar=1.
frappe.ui.form.on("Configuracion Taller", {
	refresh(frm) {
		frm.add_custom_button(__("Borrar datos de prueba del taller"), () => borrar_datos_de_prueba(), __("Datos de prueba"));
		if (new URLSearchParams(window.location.search).get("limpiar")) {
			window.history.replaceState(null, "", window.location.pathname);
			borrar_datos_de_prueba();
		}
	},
});

function borrar_datos_de_prueba() {
	const METODO = "taller.erp.limpieza";
	const d = new frappe.ui.Dialog({
		title: __("Borrar datos de prueba del taller"),
		fields: [
			{ fieldtype: "HTML", fieldname: "conteo" },
			{
				fieldtype: "Check", fieldname: "clientes",
				label: __("También los clientes que solo usan órdenes del taller"),
				onchange: () => pintar(),
			},
			{
				fieldtype: "Data", fieldname: "confirmar", reqd: 1,
				label: __("Escribe BORRAR para confirmar"),
				description: __("No se puede deshacer. Saca un respaldo antes."),
			},
		],
		primary_action_label: __("Borrar"),
		primary_action: ({ confirmar, clientes }) => {
			if (confirmar !== "BORRAR") {
				frappe.msgprint(__("Escribe BORRAR para confirmar."));
				return;
			}
			frappe.call({ method: `${METODO}.iniciar_borrado`, args: { confirmar, clientes }, freeze: true })
				.then(({ message }) => {
					d.hide();
					frappe.show_alert({ message, indicator: "orange" });
				});
		},
	});
	d.get_primary_btn().addClass("btn-danger");
	const pintar = () =>
		frappe.call({ method: `${METODO}.resumen`, args: { clientes: d.get_value("clientes") ? 1 : 0 } })
			.then(({ message }) => {
				const filas = message.filter((r) => r.cantidad)
					.map((r) => `<tr><td>${frappe.utils.escape_html(r.etiqueta)}</td><td class="text-right">${r.cantidad}</td></tr>`)
					.join("");
				d.fields_dict.conteo.$wrapper.html(filas
					? `<p>${__("Se borrarán:")}</p><table class="table table-bordered table-sm">${filas}</table>`
					: `<p>${__("No hay datos del taller que borrar.")}</p>`);
			});
	pintar();
	d.show();
}
