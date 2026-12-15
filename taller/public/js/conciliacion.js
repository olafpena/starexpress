// Conciliar un movimiento bancario (taller/erp/conciliacion.py): elegir un candidato (cobros,
// depósitos, pagos) o crear el cobro de una orden con saldo. Lo usan el Estado de Cuenta
// Bancario y el reporte "Conciliacion Bancaria" con frappe.require.
const CONCILIACION_EDC = "taller.erp.conciliacion";

window.taller_conciliar_movimiento = function (movimiento, al_terminar) {
	frappe.call({ method: `${CONCILIACION_EDC}.opciones_de_movimiento`, args: { movimiento } }).then(({ message }) => {
		const { movimiento: mov, candidatos, ordenes } = message;
		const dinero = (v) => format_currency(v);
		const opciones = candidatos.map((c, i) => ({ value: `c${i}`, label: `${c.descripcion} · ${__("puntaje")} ${c.puntaje}` }));
		if (mov.abono && mov.tipo !== "Tarjetas") {
			ordenes.forEach((o) => opciones.push({
				value: `o${o.name}`,
				label: __("Crear cobro de {0} ({1}, por cobrar {2})", [o.name, o.cliente_nombre || o.cliente, dinero(o.por_cobrar)]),
			}));
			opciones.push({ value: "otra", label: __("Crear cobro de otra orden...") });
		}
		const d = new frappe.ui.Dialog({
			title: __("Conciliar {0}", [dinero(mov.monto)]),
			fields: [
				{ fieldtype: "HTML", options: `<p class="text-muted">${frappe.datetime.str_to_user(mov.fecha)} · ${mov.tipo || ""}<br>${frappe.utils.escape_html(mov.descripcion || "")}</p>` },
				opciones.length
					? { fieldname: "opcion", fieldtype: "Select", label: __("Conciliar con"), options: opciones, reqd: 1, default: opciones[0].value }
					: { fieldtype: "HTML", options: `<p>${__("No hay cobros, depósitos ni órdenes que coincidan. Regístralo en Bank Reconciliation Tool.")}</p>` },
				{ fieldname: "orden", fieldtype: "Link", options: "Orden Taller", label: __("Orden"), depends_on: "eval:doc.opcion=='otra'" },
				{ fieldname: "deducible", fieldtype: "Check", label: __("Es el deducible (aseguradora)"), depends_on: "eval:doc.opcion && doc.opcion!='otra' ? doc.opcion[0]=='o' : doc.opcion=='otra'" },
			],
			primary_action_label: __("Conciliar"),
			primary_action(v) {
				if (!v.opcion) return d.hide();
				let llamada;
				if (v.opcion[0] === "c") {
					const c = candidatos[cint(v.opcion.slice(1))];
					llamada = { method: `${CONCILIACION_EDC}.conciliar_movimiento`, args: { movimiento, vouchers: c.vouchers } };
				} else {
					const orden = v.opcion === "otra" ? v.orden : v.opcion.slice(1);
					if (!orden) return frappe.msgprint(__("Elige la orden."));
					llamada = { method: `${CONCILIACION_EDC}.crear_cobro_de_movimiento`, args: { movimiento, orden, deducible: v.deducible ? 1 : 0 } };
				}
				frappe.call({ ...llamada, freeze: true }).then(() => {
					d.hide();
					frappe.show_alert({ indicator: "green", message: __("Movimiento conciliado") });
					al_terminar && al_terminar();
				});
			},
		});
		d.show();
	});
};
