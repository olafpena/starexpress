// Reporte de cobranza del mes, con las secciones del reporte de Excel de STAREXPRESS
// (taller/taller/report/cobranza_mensual/cobranza_mensual.py).
frappe.query_reports["Cobranza Mensual"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Compañía"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "desde",
			label: __("Desde"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			fieldname: "hasta",
			label: __("Hasta"),
			fieldtype: "Date",
			default: frappe.datetime.month_end(),
			reqd: 1,
		},
	],
	formatter(value, row, column, data, default_formatter) {
		// Renglones de título y de espacio: solo el texto de la primera columna
		if (data && (data.estilo === "titulo" || data.estilo === "espacio") && column.fieldname !== "documento") return "";
		if (data && ["subtotal", "resumen"].includes(data.estilo) && !["documento", "importe"].includes(column.fieldname)) return "";
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (data.estilo === "titulo") return `<b style="color: var(--heading-color)">${value}</b>`;
		if (data.estilo === "subtotal" || data.estilo === "resumen") return `<b>${value}</b>`;
		if (column.fieldname === "estatus" && data.estatus === "C X C") {
			return `<span style="color: var(--orange-600)">${value}</span>`;
		}
		return value;
	},
};
