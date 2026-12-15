// Estado de cuenta bancario (taller/erp/conciliacion.py): PDF del banco -> movimientos de
// ERPNext -> cruce con cobros, depósitos y órdenes.
// El diálogo "Conciliar este movimiento" está en public/js/conciliacion.js (también lo usa el reporte)
const DIALOGO_CONCILIAR = "/assets/taller/js/conciliacion.js";
const COLORES_ESTADO = { Conciliado: "green", Parcial: "blue", "Con sugerencia": "orange", "Sin conciliar": "red" };

frappe.ui.form.on("Estado de Cuenta Bancario", {
	setup(frm) {
		frm.set_query("cuenta_bancaria", () => ({ filters: { is_company_account: 1 } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const pendientes = (frm.doc.movimientos || []).some((m) => !m.movimiento_bancario);
		frm.add_custom_button(pendientes ? __("Crear movimientos y conciliar") : __("Volver a cruzar"), () =>
			frm.call({ doc: frm.doc, method: "procesar", freeze: true, freeze_message: __("Conciliando...") }).then(({ message }) => {
				frm.reload_doc();
				frappe.show_alert({
					indicator: "green",
					message: __("{0} movimientos creados, {1} conciliados ahora. Conciliados: {2}, con sugerencia: {3}, sin conciliar: {4}.", [
						message.creados, message.conciliados_ahora, message.conciliados, message.con_sugerencia, message.sin_conciliar,
					]),
				}, 10);
			})
		).addClass("btn-primary");
		frm.add_custom_button(__("Reporte de conciliación"), () =>
			frappe.set_route("query-report", "Conciliacion Bancaria", {
				company: frm.doc.company, cuenta_bancaria: frm.doc.cuenta_bancaria, desde: frm.doc.desde, hasta: frm.doc.hasta,
			}), __("Ver"));
		frm.add_custom_button(__("Bank Reconciliation Tool"), () => frappe.set_route("bank-reconciliation-tool"), __("Ver"));
		if (frm.doc.desde) {
			frm.dashboard.add_indicator(__("Conciliados {0}", [frm.doc.conciliados || 0]), "green");
			frm.dashboard.add_indicator(__("Con sugerencia {0}", [frm.doc.con_sugerencia || 0]), "orange");
			frm.dashboard.add_indicator(__("Sin conciliar {0}", [frm.doc.sin_conciliar || 0]), "red");
		}
	},
});

frappe.ui.form.on("Movimiento Estado de Cuenta", {
	form_render(frm, cdt, cdn) {
		const fila = locals[cdt][cdn];
		const grid_form = frm.fields_dict.movimientos.grid.grid_rows_by_docname[cdn].grid_form;
		const wrapper = grid_form.wrapper.find(".grid-form-body");
		wrapper.find(".taller-conciliar").remove();
		if (fila.movimiento_bancario && fila.estado !== "Conciliado") {
			$(`<div class="taller-conciliar" style="padding: var(--padding-sm) var(--padding-md)">
				<button class="btn btn-sm btn-primary">${__("Conciliar este movimiento")}</button></div>`)
				.prependTo(wrapper)
				.find("button")
				.on("click", () => frappe.require(DIALOGO_CONCILIAR, () =>
					taller_conciliar_movimiento(fila.movimiento_bancario, () => frm.reload_doc())));
		}
	},
});
