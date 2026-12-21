# 13. Facturación electrónica CFDI 4.0

[← Índice](README.md)

La factura de venta de ERPNext se timbra como **CFDI 4.0** con la app **cfdi_mx**, que está
instalada junto a Taller.

> **Alcance de este capítulo.** La app `cfdi_mx` está en un repositorio aparte y su código no
> se incluyó al escribir este manual. Aquí se describe **cómo encaja el CFDI en el flujo del
> taller** y los **datos fiscales del SAT** que hay que tener listos. Las pantallas y botones
> propios de `cfdi_mx` (timbrar, cancelar, descargar XML/PDF) están marcados como
> **pendiente de documentar** y se completarán con esa app a la vista.

## Dónde entra el CFDI en el flujo

```mermaid
flowchart LR
    SO[Orden de venta<br/>enviada] --> SI[Factura de venta<br/>borrador]
    SI -->|Enviar| SIE[Factura enviada]
    SIE -->|cfdi_mx| CFDI[CFDI timbrado<br/>UUID · XML · PDF]
    CFDI --> CL[Se entrega al cliente]
    SIE --> OT[Orden Taller:<br/>Facturado ✔]
    OT --> FAC[Paso Facturación<br/>→ Completar]
    CFDI -.->|pago posterior| REP[Complemento de pago<br/>si el método es PPD]
```

1. El facturista crea la factura desde la orden (**Crear → Factura**) o con
   **Facturar juntas** para agencias. Ver [Ventas](10-ventas-y-facturacion.md).
2. Revisa los datos fiscales del cliente y de los artículos.
3. **Envía** la factura en ERPNext.
4. Timbra el CFDI con `cfdi_mx`. *(Pendiente de documentar: botón y pantalla de timbrado.)*
5. Con todas las facturas de la orden enviadas, la orden marca **Facturado** y el facturista
   completa el paso **Facturación**.

### El CFDI en la orden

La sección **Facturación** de la orden muestra el **Estado CFDI** (Sin timbrar, Timbrado,
Cancelación en proceso, Cancelado o Error) y el **Folio fiscal (UUID)** de la factura. En
Aseguradora aparecen además los de la factura del **deducible**. Se llenan solos desde la
factura: aparecen al enviarla y cambian al timbrar o cancelar el CFDI.

En la lista de órdenes puedes filtrar por **Estado CFDI**; p. ej. *Sin timbrar* para ver lo que
falta. Ese filtro no revisa la factura del deducible.

Al completar **Facturación** con una factura sin timbrar aparece un aviso, pero la orden sí se
cierra. La factura se puede timbrar después y la orden se actualiza sola. Para exigir el
timbrado, cambia la regla *Facturación: aviso de CFDI sin timbrar* a **Bloquear**
(ver [Reglas](09-reglas-de-transicion.md)).

## Lo que Taller ya deja listo para el CFDI

| Punto | Qué hace Taller |
|---|---|
| **Centavos** | La configuración de la compañía desactiva el redondeo al peso: los totales de cotizaciones, órdenes de venta y facturas quedan con centavos, como los exige el CFDI |
| **IVA** | Todos los documentos usan la plantilla de impuestos **predeterminada** de la compañía (IVA 16 %) |
| **Moneda** | MXN |
| **Un documento por pagador** | En Aseguradora salen dos facturas (aseguradora y asegurado/deducible), cada una con su receptor |
| **Facturas de varias órdenes** | Una factura con renglones de varias O.S. (agencias); cada renglón conserva su orden |
| **Anticipos** | Los anticipos cobrados contra la orden de venta se aplican al crear la factura |

## Datos fiscales a revisar antes de timbrar

Estos son requisitos del SAT para el CFDI 4.0 (aplican sin importar la app):

### Del cliente (receptor)

| Dato | Nota |
|---|---|
| **RFC** | Persona física 13 caracteres, moral 12. Público en general: `XAXX010101000` |
| **Nombre o razón social** | Exactamente como en la Constancia de Situación Fiscal, sin régimen societario (p. ej. sin "S.A. de C.V.") |
| **Código postal fiscal** | El del domicilio fiscal de la constancia |
| **Régimen fiscal** | El de la constancia (p. ej. 601 General de Ley PM, 612 Personas físicas con actividad empresarial, 616 Sin obligaciones fiscales) |
| **Uso del CFDI** | P. ej. `G03` Gastos en general; `S01` Sin efectos fiscales |

En Taller el cliente es un **Customer** de ERPNext en el grupo *Particular*, *Agencia* o
*Aseguradora*. Captura sus datos fiscales antes de facturarle por primera vez.
*(Pendiente de documentar: en qué campos los guarda `cfdi_mx`.)*

### De la factura

| Dato | Valores comunes en el taller |
|---|---|
| **Método de pago** | `PUE` Pago en una sola exhibición (ya pagado al facturar). `PPD` Pago en parcialidades o diferido (agencias y aseguradoras a crédito) |
| **Forma de pago** | `01` Efectivo, `03` Transferencia, `04` Tarjeta de crédito, `28` Tarjeta de débito, `02` Cheque. Con `PPD` va `99` Por definir |
| **Exportación** | `01` No aplica |

### De los artículos

Cada artículo facturado necesita su **clave de producto o servicio** y su **clave de unidad**
del catálogo del SAT. Artículos que usa el taller:

| Código | Artículo | Unidad en ERPNext |
|---|---|---|
| `MO-HOJ`, `MO-PREP`, `MO-PINT`, `MO-ARM` | Mano de obra (hojalatería, preparación, pintura, armado) | Hora |
| `SRV-PUL`, `SRV-LAV`, `SRV-REC` | Pulido, lavado, recolección/grúa | Unidad |
| `DEDUCIBLE` | Deducible de seguro | Unidad |
| `ESTETICA` | Estética (agencias) | Unidad |
| `VAL-REF`, `VAL-MATP`, `VAL-MATR`, `VAL-OTRO` | Partidas de la valuación | Pieza |
| `MAT-*` | Materiales (primer, pintura, barniz, masilla) | Litro / pieza |

*(Pendiente de documentar: dónde se capturan las claves SAT en `cfdi_mx` y las claves que se
acordaron para cada artículo. Revísalas con tu contador.)*

## Pagos y complemento de pago

```mermaid
flowchart TD
    F{¿Método de pago<br/>de la factura?}
    F -->|PUE: ya pagada| N[No requiere complemento]
    F -->|PPD: a crédito| P[Cada pago posterior<br/>Payment Entry]
    P --> C[Complemento de pago<br/>CFDI tipo P]
```

Con método **PPD** (agencias, aseguradoras), cada cobro posterior requiere un **complemento
de pago** (Recibo Electrónico de Pago). El cobro se registra en Taller como siempre
([Cobros](11-cobros.md)). 

1. Envía la factura con método **PPD** y tímbrala.
2. Registra y envía el cobro. Su sección **CFDI (complemento de pago)** queda en *Sin timbrar*.
3. En el cobro: **CFDI → Timbrar complemento de pago**.

La parcialidad, los saldos y el IVA de lo cobrado se calculan solos. Si el cobro paga varias
facturas, el complemento incluye solo las PPD.

- Timbra los cobros de una misma factura **en orden de fecha**; si falta uno anterior, el sistema dice cuál.
- El cobro necesita **forma de pago SAT** (sale de la forma de pago; no puede ser `99`).
- Para corregir un cobro timbrado: **CFDI → Cancelar CFDI** en el cobro y después cancela el cobro.
- El CFDI de la factura no se puede cancelar mientras tenga complementos vigentes.
- Si el cobro es **anterior** a la factura (anticipo), el complemento se timbra pero aparece un aviso:
  confirma con tu contador si corresponde.
- En la lista de cobros, filtra **Estado CFDI** = *Sin timbrar* para ver los complementos que faltan.

## Ventas a público en general

Si el cliente no da su RFC, captura `XAXX010101000` en **RFC (Tax ID)**. No hace falta régimen, código
postal ni uso del CFDI. Pregunta a tu contador cuál de las dos formas usa el taller:

- **Una factura por venta**: tímbrala como cualquier otra; sale con el nombre del cliente.
- **Factura global**: abre **Factura Global CFDI**, elige la periodicidad y la fecha, usa **Traer
  facturas del periodo**, guarda, envía y **CFDI → Timbrar**. Cada orden muestra el folio fiscal de la global.

Las ventas a crédito (PPD) y las que tienen devolución no entran en la global. El SAT da un plazo corto
para emitirla al terminar el periodo: confírmalo con tu contador.

Si el cliente devuelve algo de una venta que ya va en una global timbrada, haz la nota de crédito como
siempre (**Crear → Devolución / Nota de crédito** en la factura) con método **PUE** y la forma en que le devolviste el
dinero, y tímbrala. Sale a nombre de PUBLICO EN GENERAL y ligada a la factura global. Mientras esa nota
esté vigente, la global no se puede cancelar.

## PDF para el cliente

En la factura o el cobro timbrado: **CFDI → PDF**. Trae los datos fiscales, los sellos y el código
QR para verificar el CFDI en el SAT. Mándalo al cliente junto con el XML (**CFDI → Comprobante y XML**).
Si el CFDI está cancelado o es de prueba, el PDF lo dice arriba.

## Cancelar una factura

Para el SAT, cancelar un CFDI requiere un **motivo**: `01` con errores con relación (se emite
una que la sustituye), `02` con errores sin relación, `03` no se llevó a cabo la operación,
`04` operación nominativa en factura global.

En ERPNext, al cancelar la factura la orden se recalcula sola: deja de estar **Facturada** y
su estado de cobro cambia. Después se crea la factura corregida desde la orden.
*(Pendiente de documentar: flujo de cancelación ante el SAT en `cfdi_mx`.)*

## Estéticas

Las **estéticas** de agencia se facturan directo, **sin Orden Taller**: una factura de venta a
la agencia con el artículo `ESTETICA` (grupo *Estéticas*). Se timbran como cualquier factura.
En el [reporte de cobranza](15-reportes.md) aparecen como **ingreso generado**, no como
cobranza de órdenes.

[← 12. Depósitos y conciliación](12-depositos-y-conciliacion.md) · [14. Costeo →](14-costeo.md)
