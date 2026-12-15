// Conciliación bancaria del periodo (taller/taller/report/conciliacion_bancaria/conciliacion_bancaria.py).
const COLOR_ESTADO_CONCILIACION = { Conciliado: "green", Parcial: "blue", "Con sugerencia": "orange", "Sin conciliar": "red" };

frappe.query_reports["Conciliacion Bancaria"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Compañía"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
		},
		{
			fieldname: "cuenta_bancaria",
			label: __("Cuenta bancaria"),
			fieldtype: "Link",
			options: "Bank Account",
			reqd: 1,
			get_query: () => ({ filters: { is_company_account: 1, company: frappe.query_report.get_filter_value("company") } }),
		},
		{ fieldname: "desde", label: __("Desde"), fieldtype: "Date", default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "hasta", label: __("Hasta"), fieldtype: "Date", default: frappe.datetime.month_end(), reqd: 1 },
		{ fieldname: "solo_pendientes", label: __("Solo pendientes"), fieldtype: "Check" },
	],
	onload(report) {
		// Botón "Conciliar" de cada movimiento pendiente (columna Movimiento bancario)
		window.taller_conciliar_desde_reporte = (movimiento) =>
			frappe.require("/assets/taller/js/conciliacion.js", () => taller_conciliar_movimiento(movimiento, () => report.refresh()));
	},
	formatter(value, row, column, data, default_formatter) {
		if (data && (data.estilo === "titulo" || data.estilo === "espacio") && column.fieldname !== "descripcion") return "";
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (data.estilo === "titulo") return `<b style="color: var(--heading-color)">${value}</b>`;
		if (column.fieldname === "estado" && data.estado_clave) {
			return `<span class="indicator-pill ${COLOR_ESTADO_CONCILIACION[data.estado_clave] || "gray"}">${value}</span>`;
		}
		if (column.fieldname === "movimiento" && data.movimiento && data.estado_clave !== "Conciliado") {
			return `${value} <a class="btn btn-xs btn-default" onclick="taller_conciliar_desde_reporte('${data.movimiento}')">${__("Conciliar")}</a>`;
		}
		return value;
	},
};
