// Depósito bancario (taller/erp/conciliacion.py): junta cobros con tarjeta o efectivo que
// llegaron juntos al banco, con la comisión de la terminal.
const CONCILIACION = "taller.erp.conciliacion";

frappe.ui.form.on("Deposito Bancario", {
	setup(frm) {
		["cuenta_origen", "cuenta_banco", "cuenta_comisiones", "cuenta_iva"].forEach((campo) =>
			frm.set_query(campo, () => ({ filters: { company: frm.doc.company, is_group: 0 } }))
		);
		frm.set_query("pago", "pagos", () => ({
			filters: { docstatus: 1, payment_type: "Receive", paid_to: frm.doc.cuenta_origen, deposito_bancario: ["is", "not set"] },
		}));
	},
	onload(frm) {
		if (frm.is_new()) frm.trigger("cuentas");
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Traer cobros pendientes"), () => traer_cobros(frm)).addClass("btn-primary");
		}
		if (frm.doc.journal_entry) {
			frm.add_custom_button(__("Asiento"), () => frappe.set_route("Form", "Journal Entry", frm.doc.journal_entry), __("Ver"));
			frm.add_custom_button(__("Conciliación bancaria"), () => frappe.set_route("bank-reconciliation-tool"), __("Ver"));
		}
		if (frm.doc.docstatus === 1) {
			frm.dashboard.add_indicator(
				frm.doc.fecha_conciliacion ? __("Conciliado el {0}", [frappe.datetime.str_to_user(frm.doc.fecha_conciliacion)]) : __("Sin conciliar"),
				frm.doc.fecha_conciliacion ? "green" : "orange"
			);
		}
	},
	tipo(frm) {
		frm.set_value("cuenta_origen", "");
		frm.trigger("cuentas");
	},
	company(frm) {
		["cuenta_origen", "cuenta_banco", "cuenta_comisiones", "cuenta_iva"].forEach((c) => frm.set_value(c, ""));
		frm.trigger("cuentas");
	},
	cuentas(frm) {
		if (!frm.doc.company || !frm.doc.tipo) return;
		frappe.call({ method: `${CONCILIACION}.cuentas_del_deposito`, args: { company: frm.doc.company, tipo: frm.doc.tipo } }).then(({ message }) => {
			["cuenta_origen", "cuenta_banco", "cuenta_comisiones", "cuenta_iva"].forEach((c) => {
				if (!frm.doc[c] && message[c]) frm.set_value(c, message[c]);
			});
		});
	},
	monto_depositado: calcular,
	comision_incluye_iva: calcular,
});

frappe.ui.form.on("Pago Deposito Bancario", {
	monto: calcular,
	pagos_remove: calcular,
});

// Vista previa; el servidor recalcula al guardar
function calcular(frm) {
	const total = (frm.doc.pagos || []).reduce((t, p) => t + flt(p.monto), 0);
	frm.set_value("total_pagos", total);
	frm.set_value("comision", flt(total - flt(frm.doc.monto_depositado), 2));
}

function traer_cobros(frm) {
	if (!frm.doc.cuenta_origen || !frm.doc.fecha) {
		frappe.msgprint(__("Elige la fecha del depósito y la cuenta de origen."));
		return;
	}
	frappe.call({
		method: `${CONCILIACION}.cobros_pendientes`,
		args: { company: frm.doc.company, cuenta_origen: frm.doc.cuenta_origen, hasta: frm.doc.fecha },
	}).then(({ message }) => {
		const ya = new Set((frm.doc.pagos || []).map((p) => p.pago));
		const nuevos = (message || []).filter((p) => !ya.has(p.pago));
		if (!nuevos.length) {
			frappe.show_alert({ message: __("No hay cobros pendientes de depositar en {0}", [frm.doc.cuenta_origen]), indicator: "orange" });
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Cobros pendientes de depositar"),
			size: "extra-large",
			fields: [{
				fieldname: "cobros", fieldtype: "Table", cannot_add_rows: true, in_place_edit: false, data: nuevos,
				fields: [
					{ fieldname: "pago", fieldtype: "Link", options: "Payment Entry", label: __("Pago"), in_list_view: 1, read_only: 1, columns: 2 },
					{ fieldname: "fecha", fieldtype: "Date", label: __("Fecha"), in_list_view: 1, read_only: 1, columns: 1 },
					{ fieldname: "forma_pago", fieldtype: "Data", label: __("Forma"), in_list_view: 1, read_only: 1, columns: 2 },
					{ fieldname: "cliente", fieldtype: "Data", label: __("Cliente"), in_list_view: 1, read_only: 1, columns: 2 },
					{ fieldname: "referencia", fieldtype: "Data", label: __("Referencia"), in_list_view: 1, read_only: 1, columns: 1 },
					{ fieldname: "monto", fieldtype: "Currency", label: __("Monto"), in_list_view: 1, read_only: 1, columns: 2 },
				],
			}],
			primary_action_label: __("Agregar seleccionados"),
			primary_action() {
				// Sin el renglón vacío que trae el formulario nuevo
				const con_pago = (frm.doc.pagos || []).filter((p) => p.pago).map((p) => ({ ...p }));
				frm.clear_table("pagos");
				con_pago.forEach((p) =>
					frm.add_child("pagos", { pago: p.pago, fecha: p.fecha, forma_pago: p.forma_pago, cliente: p.cliente, referencia: p.referencia, monto: p.monto })
				);
				const elegidos = d.fields_dict.cobros.grid.get_selected_children();
				(elegidos.length ? elegidos : nuevos).forEach((p) =>
					frm.add_child("pagos", { pago: p.pago, fecha: p.fecha, forma_pago: p.forma_pago, cliente: p.cliente, referencia: p.referencia, monto: p.monto })
				);
				frm.refresh_field("pagos");
				calcular(frm);
				d.hide();
			},
		});
		d.show();
	});
}
