const COLORES_TIPO = { Agencia: "blue", Particular: "green", Aseguradora: "purple" };
const COLORES_ESTADO = {
	"En Proceso": "var(--blue-500)",
	Completado: "var(--green-500)",
	Anulado: "var(--gray-400)",
};

const METODOS = "taller.erp.documentos";
// Tipos de orden con sección de Mecánica / con valuación (como en flujo/configuracion.py)
const TIPOS_CON_MECANICA = ["Mecánica", "Ambos"];
const TIPOS_CON_VALUACION = ["Hojalatería y Pintura", "Ambos"];

frappe.ui.form.on("Orden Taller", {
	setup(frm) {
		frm.set_query("aseguradora", () => ({ filters: { customer_group: "Aseguradora" } }));
		frm.set_query("item_code", "conceptos", () => ({ filters: { disabled: 0, is_sales_item: 1 } }));
	},
	refresh(frm) {
		frm.trigger("botones_erpnext");
		frm.set_df_property("conceptos", "read_only", frm.doc.orden_venta ? 1 : 0);
		bloquear_conceptos_de_valuacion(frm);
		// La tabla de pasos la mantiene el servidor según el flujo (cannot_add_rows en el
		// JSON no aplica: DocField de Frappe v16 no tiene esas propiedades)
		frm.set_df_property("pasos", "cannot_add_rows", true);
		frm.set_df_property("pasos", "cannot_delete_rows", true);
		frm.set_df_property("cliente", "label", frm.doc.tipo_flujo === "Agencia" ? __("Agencia (cliente)") : __("Cliente"));
		if (frm.doc.estatus && frm.doc.estatus !== "Activo") {
			// Inactivo, Cancelado, Terminado (u otro del catálogo) se ve en el encabezado con su color
			color_estatus(frm.doc.estatus).then((color) => frm.page.set_indicator(__(frm.doc.estatus), color));
		} else if (TIPOS_CON_MECANICA.includes(frm.doc.tipo_orden)) {
			frm.page.set_indicator(
				`${__(frm.doc.tipo_orden)} · ${frm.doc.tipo_flujo || ""} · ${frm.doc.paso_actual || __("Nueva")}`,
				frm.doc.tipo_orden === "Ambos" ? "cyan" : "orange"
			);
		} else if (frm.doc.tipo_flujo) {
			frm.page.set_indicator(
				`${frm.doc.tipo_flujo} · ${frm.doc.paso_actual || "Nueva"}`,
				COLORES_TIPO[frm.doc.tipo_flujo] || "gray"
			);
		}
		if (!frm.is_dirty()) {
			frm.taller_tipo_guardado = { tipo_orden: frm.doc.tipo_orden, tipo_flujo: frm.doc.tipo_flujo };
		}
		frm.trigger("dibujar_flujo");
		frm.trigger("aviso_guardar");
		taller_fotos.pintar(frm);
	},
	tipo_flujo(frm) {
		frm.trigger("direccion_agencia");
		frm.trigger("refresh");
	},
	cliente(frm) {
		frm.trigger("direccion_agencia");
	},
	requiere_recoleccion(frm) {
		frm.trigger("direccion_agencia");
	},
	// En Agencia la unidad se recoge en la agencia: su dirección registrada
	direccion_agencia(frm) {
		const doc = frm.doc;
		if (doc.docstatus !== 0 || doc.tipo_flujo !== "Agencia" || !doc.cliente || !doc.requiere_recoleccion) return;
		frappe.call({
			method: "taller.taller.doctype.orden_taller.orden_taller.direccion_de_cliente",
			args: { cliente: doc.cliente },
			callback(r) {
				if (r.message) frm.set_value("direccion_recoleccion", r.message);
			},
		});
	},
	estatus(frm) {
		frm.trigger("refresh");
	},
	tipo_orden(frm) {
		frm.trigger("refresh");
	},
	// El flujo de pasos lo genera el servidor al guardar, según el tipo de orden y de flujo
	aviso_guardar(frm) {
		frm.set_intro("");
		if (frm.doc.docstatus === 0 && falta_guardar_flujo(frm)) {
			frm.set_intro(mensaje_guardar(frm), "blue");
		}
	},
	dibujar_flujo(frm) {
		const $wrapper = frm.get_field("flujo_html").$wrapper;
		const pasos = frm.doc.pasos || [];
		if (falta_guardar_flujo(frm) || !pasos.length) {
			$wrapper.html(`<div class="text-muted small">${frappe.utils.escape_html(mensaje_guardar(frm))}</div>`);
			return;
		}

		const esc = frappe.utils.escape_html;
		const tarjetas = pasos.map((p) => {
			const clases = ["taller-paso"];
			if (p.estado === "Anulado") clases.push("anulado");
			if (p.paso === frm.doc.paso_actual) clases.push("actual");
			const color = COLORES_ESTADO[p.estado] || "var(--border-color)";
			return `<div class="${clases.join(" ")}" style="border-left-color: ${color}">
				<div class="taller-paso-num">${p.idx}</div>
				<div class="taller-paso-nombre">${esc(p.paso)}</div>
				<div class="taller-paso-estado">${esc(p.estado || __("Por iniciar"))}</div>
			</div>`;
		});

		$wrapper.html(`
			<style>
				.taller-flujo { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 8px; margin-bottom: 8px; }
				.taller-flecha { color: var(--text-muted); }
				.taller-paso { min-width: 150px; padding: 10px 14px; border-radius: var(--border-radius-md);
					background: var(--subtle-fg); border: 1px solid var(--border-color); border-left-width: 4px; }
				.taller-paso.actual { box-shadow: 0 0 0 2px var(--primary); }
				.taller-paso.anulado { opacity: 0.55; }
				.taller-paso-num { font-size: var(--text-xs); color: var(--text-muted); }
				.taller-paso-nombre { font-size: var(--text-lg); color: var(--heading-color); }
				.taller-paso.anulado .taller-paso-nombre { color: var(--text-muted); }
				.taller-paso-estado { font-size: var(--text-sm); color: var(--text-color); }
			</style>
			<div class="taller-flujo">${tarjetas.join('<span class="taller-flecha">→</span>')}</div>
		`);
	},
	botones_erpnext(frm) {
		if (frm.is_new() || frm.doc.docstatus === 2) return;
		const doc = frm.doc;
		const crear = __("Crear");
		const aseguradora = doc.tipo_flujo === "Aseguradora";
		const tiene_conceptos = (doc.conceptos || []).length > 0;

		if (tiene_conceptos && !doc.cotizacion && !doc.orden_venta) {
			frm.add_custom_button(__("Cotización"), () => crear_documentos(frm, "crear_cotizacion"), crear);
		}
		const falta_so = !doc.orden_venta || (aseguradora && doc.deducible && !doc.orden_venta_deducible);
		if (tiene_conceptos && falta_so) {
			frm.add_custom_button(__("Orden de venta"), () => crear_documentos(frm, "crear_ordenes_venta"), crear);
		}
		const falta_si =
			(doc.orden_venta && !doc.factura_venta) || (doc.orden_venta_deducible && !doc.factura_deducible);
		if (falta_si) {
			frm.add_custom_button(__("Factura"), () => crear_documentos(frm, "crear_facturas"), crear);
		}
		if (doc.orden_venta) {
			const etiqueta = aseguradora ? __("Cobro aseguradora") : __("Cobro");
			frm.add_custom_button(etiqueta, () => crear_pago(frm, 0), crear);
		}
		if (doc.orden_venta_deducible) {
			frm.add_custom_button(__("Cobro deducible"), () => crear_pago(frm, 1), crear);
		}
		if (doc.orden_venta) {
			frm.add_custom_button(__("Cobro dividido"), () => cobro_dividido(frm), crear);
		}
		if (doc.valuacion) {
			frm.add_custom_button(__("Valuación"), () => frappe.set_route("Form", "Valuacion Taller", doc.valuacion), __("Ver"));
		}
		if (doc.inventario) {
			frm.add_custom_button(__("Inventario"), () => frappe.set_route("Form", "Inventario", doc.inventario), __("Ver"));
		}
		if (!doc.valuacion && doc.docstatus === 0 && TIPOS_CON_VALUACION.includes(doc.tipo_orden)) {
			frm.add_custom_button(
				__("Valuación"),
				() => frappe.new_doc("Valuacion Taller", { orden_taller: doc.name }),
				crear
			);
		}
		if (doc.proyecto) {
			frm.add_custom_button(__("Consumo de materiales"), () => abrir_nuevo(frm, "taller.erp.costeo.crear_consumo"), crear);
			frm.add_custom_button(__("Proyecto"), () => frappe.set_route("Form", "Project", doc.proyecto), __("Ver"));
			frm.add_custom_button(
				__("Timesheets"),
				() => frappe.set_route("List", "Timesheet", { parent_project: doc.proyecto }),
				__("Ver")
			);
		}
		if (doc.estado_cobro === "C X C") {
			frm.dashboard.add_indicator(__("C X C: {0}", [format_currency(doc.por_cobrar)]), "orange");
		} else if (doc.estado_cobro === "Cobrado") {
			frm.dashboard.add_indicator(__("Cobrado"), "green");
		}
		if (doc.costo_total || doc.ingresos) {
			frm.dashboard.add_indicator(
				__("Margen: {0} ({1}%)", [format_currency(doc.margen), flt(doc.margen_porcentaje, 1)]),
				doc.margen >= 0 ? "green" : "red"
			);
		}
	},
});

const COLORES_ESTATUS = {};

function color_estatus(estatus) {
	if (COLORES_ESTATUS[estatus]) return Promise.resolve(COLORES_ESTATUS[estatus]);
	return frappe.db.get_value("Estatus Orden Taller", estatus, "color").then(({ message }) => {
		COLORES_ESTATUS[estatus] = ((message && message.color) || "gray").toLowerCase();
		return COLORES_ESTATUS[estatus];
	});
}

// Nueva sin guardar, o con tipo de orden / de flujo distinto al guardado
function falta_guardar_flujo(frm) {
	const guardado = frm.taller_tipo_guardado;
	return (
		frm.is_new() ||
		(!!guardado && (guardado.tipo_orden !== frm.doc.tipo_orden || guardado.tipo_flujo !== frm.doc.tipo_flujo))
	);
}

function mensaje_guardar(frm) {
	const tipo = frm.doc.tipo_orden || __("Hojalatería y Pintura");
	return frm.doc.tipo_flujo
		? __("Guarda la orden para que aparezca el flujo de {0}.", [tipo])
		: __("Elige el tipo de flujo y guarda la orden para que aparezca el flujo de {0}.", [tipo]);
}

function crear_documentos(frm, metodo) {
	const continuar = () =>
		frappe.call({
			method: `${METODOS}.${metodo}`,
			args: { orden: frm.doc.name },
			freeze: true,
			callback(r) {
				const nombres = r.message || [];
				frm.reload_doc();
				frappe.show_alert({ message: __("Creado: {0}", [nombres.join(", ")]), indicator: "green" });
				if (nombres.length === 1) {
					const doctype = { crear_cotizacion: "Quotation", crear_ordenes_venta: "Sales Order" }[metodo] || "Sales Invoice";
					frappe.set_route("Form", doctype, nombres[0]);
				}
			},
		});
	frm.is_dirty() ? frm.save().then(continuar) : continuar();
}

// Un cobro con varias formas de pago (tarjeta + efectivo...): un pago enviado por cada una
function cobro_dividido(frm) {
	const aseguradora = frm.doc.tipo_flujo === "Aseguradora" && frm.doc.orden_venta_deducible;
	const d = new frappe.ui.Dialog({
		title: __("Cobro dividido"),
		size: "large",
		fields: [
			{
				fieldname: "deducible",
				fieldtype: "Check",
				label: __("Es el cobro del deducible (al cliente)"),
				hidden: aseguradora ? 0 : 1,
			},
			{
				fieldname: "pagos",
				fieldtype: "Table",
				label: __("Formas de pago"),
				in_place_edit: true,
				reqd: 1,
				data: [{}, {}],
				fields: [
					{ fieldname: "forma_pago", fieldtype: "Link", options: "Mode of Payment", label: __("Forma de pago"), in_list_view: 1, reqd: 1 },
					{ fieldname: "monto", fieldtype: "Currency", label: __("Monto"), in_list_view: 1, reqd: 1 },
					{ fieldname: "referencia", fieldtype: "Data", label: __("Referencia"), in_list_view: 1 },
					{ fieldname: "fecha_deposito", fieldtype: "Date", label: __("Fecha de depósito"), in_list_view: 1 },
					{ fieldname: "nota", fieldtype: "Data", label: __("Nota"), in_list_view: 1 },
				],
			},
		],
		primary_action_label: __("Registrar pagos"),
		primary_action(valores) {
			frappe.call({
				method: `${METODOS}.crear_pagos_divididos`,
				args: { orden: frm.doc.name, pagos: valores.pagos || [], deducible: valores.deducible ? 1 : 0 },
				freeze: true,
				callback(r) {
					d.hide();
					frm.reload_doc();
					frappe.show_alert({ message: __("Pagos registrados: {0}", [(r.message || []).join(", ")]), indicator: "green" });
				},
			});
		},
	});
	d.show();
}

function crear_pago(frm, deducible) {
	abrir_nuevo(frm, `${METODOS}.crear_pago`, { deducible });
}

function abrir_nuevo(frm, metodo, args = {}) {
	frappe.call({
		method: metodo,
		args: { orden: frm.doc.name, ...args },
		freeze: true,
		callback(r) {
			const doc = frappe.model.sync(r.message)[0];
			frappe.set_route("Form", doc.doctype, doc.name);
		},
	});
}

frappe.ui.form.on("Concepto Orden Taller", {
	item_code(frm, cdt, cdn) {
		const fila = locals[cdt][cdn];
		if (!fila.item_code) return;
		frappe.call({
			method: `${METODOS}.precio_articulo`,
			args: { item_code: fila.item_code },
			callback: (r) => frappe.model.set_value(cdt, cdn, "rate", r.message || 0),
		});
	},
	qty: calcular_importe,
	rate: calcular_importe,
	conceptos_remove(frm) {
		calcular_subtotal(frm);
	},
	before_conceptos_remove(frm, cdt, cdn) {
		if (locals[cdt][cdn].partida_valuacion) {
			frappe.throw(__("Este concepto viene de la valuación: para quitarlo cancela y corrige la valuación."));
		}
	},
});

// Los conceptos que vienen de la valuación aprobada no se editan desde la orden (el
// servidor también lo valida); los renglones agregados a mano sí.
const CAMPOS_LIGADOS_A_VALUACION = ["item_code", "descripcion", "qty", "rate"];

function bloquear_conceptos_de_valuacion(frm) {
	(frm.doc.conceptos || []).forEach((fila) => {
		CAMPOS_LIGADOS_A_VALUACION.forEach((campo) => {
			frappe.meta.get_docfield("Concepto Orden Taller", campo, fila.name).read_only = fila.partida_valuacion ? 1 : 0;
		});
	});
	frm.fields_dict.conceptos.grid.refresh();
}

function calcular_importe(frm, cdt, cdn) {
	const fila = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "amount", flt(fila.qty) * flt(fila.rate));
	calcular_subtotal(frm);
}

function calcular_subtotal(frm) {
	frm.set_value("subtotal", (frm.doc.conceptos || []).reduce((t, c) => t + flt(c.amount), 0));
}

frappe.ui.form.on("Paso Orden Taller", {
	horas_estimadas(frm) {
		totalizar_horas(frm);
		frm.trigger("dibujar_flujo");
	},
	horas_reales(frm) {
		totalizar_horas(frm);
	},
});

// Totales informativos debajo de la tabla de pasos (el servidor los recalcula al guardar)
function totalizar_horas(frm) {
	const pasos = frm.doc.pasos || [];
	frm.set_value("total_horas_estimadas", pasos.reduce((t, p) => t + flt(p.horas_estimadas), 0));
	frm.set_value("total_horas_reales", pasos.reduce((t, p) => t + flt(p.horas_reales), 0));
}
