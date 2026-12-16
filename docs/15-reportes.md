# 15. Reportes

[← Índice](README.md)

Los tres reportes del taller están en **Taller → Ventas**.

## Cobranza Mensual

Reproduce las secciones del reporte de cobranza en Excel del taller.

**Filtros**: Compañía, Desde, Hasta (por omisión, el mes en curso).

**Tarjetas de resumen** (arriba): Cobrado del periodo, Tarjeta, Efectivo, Transferencia y
cheque, Total por cobrar.

### Secciones

```mermaid
flowchart TB
    subgraph S1 [Cobrado del periodo]
        A1[Por agencia: cobrado en el periodo<br/>un renglón por factura]
        A2[Particulares y seguros: cobros del periodo<br/>un renglón por O.S. y fecha]
    end
    subgraph S2 [Aparte]
        A3[Pagos de periodos anteriores<br/>depositados en este periodo]
    end
    subgraph S3 [Cuentas por cobrar al día de hoy]
        B1[Por agencia: facturas con saldo]
        B2[Particulares y seguros:<br/>órdenes en C X C]
    end
    subgraph S4 [Ingreso no cobranza]
        C1[Estéticas del periodo]
    end
    R[Resumen general]
    A1 & A2 & A3 & B1 & B2 & C1 --> R
```

| Sección | Qué muestra |
|---|---|
| **[Agencia]: cobrado en el periodo** | Pagos de clientes del grupo *Agencia*, un renglón por factura (marca anticipos, estéticas y montos sin aplicar), con subtotal por agencia |
| **Particulares y seguros: cobros del periodo** | Pagos del resto de clientes, un renglón por O.S. y fecha. Los pagos divididos se juntan: "Tarjeta $20,000; Efectivo $32,000" |
| **Pagos de periodos anteriores depositados en este periodo** | Pagos de meses anteriores cuya fecha de depósito cae en el periodo. **No suman** al cobrado |
| **[Agencia]: cuentas por cobrar** | Facturas de cada agencia con saldo (incluye estéticas) |
| **Estéticas del periodo** | Facturas con artículos del grupo *Estéticas*: ingreso generado, no cobro; con su estatus C X C o Cobrado |
| **Particulares y seguros: cuentas por cobrar** | Órdenes de clientes que no son agencia en estado C X C, con sus pagos |
| **Resumen general** | Pagos anteriores, total bruto cobrado, cobrado por tarjeta, efectivo y transferencia, por cobrar por agencia, por cobrar particulares y total general |

Columnas: Documento/concepto, O.S., Fecha, Depósito, Cliente/vehículo, Importe, Forma de
pago, Observación, Estatus.

Reglas del reporte:

- Lo **cobrado** usa la **fecha del pago**; la fecha de depósito solo separa los pagos de meses
  anteriores.
- Las **cuentas por cobrar** son saldos **al día de hoy**.
- Los importes son **con IVA**.
- Cada forma de pago suma en su grupo según el campo **Grupo en el reporte de cobranza** de la
  forma de pago (Efectivo, Tarjeta, Transferencia y cheque).

## Conciliación Bancaria

Compara los movimientos del banco con lo registrado en el taller. Está en el menú como **Reporte
de conciliación**, y en el estado de cuenta en **Ver → Reporte de conciliación**. Requiere el rol
**Accounts User**.

**Filtros**: Compañía, Cuenta bancaria, Desde, Hasta (por omisión, el mes en curso) y **Solo
pendientes**.

| Sección | Qué muestra |
|---|---|
| **Movimientos del banco** | Cada movimiento del periodo con su estado, con qué se concilió, sus O.S. y la sugerencia si falta. En los pendientes, el botón **Conciliar** abre el mismo diálogo que el estado de cuenta |
| **Cobros y depósitos registrados que el banco no muestra** | Lo que está *En tránsito*: cobros directos a Banco y depósitos bancarios sin conciliar hasta la fecha *Hasta*, aunque sean de meses anteriores |

**Tarjetas de resumen**: Abonos del banco, Abonos conciliados, Abonos sin conciliar, Cargos sin
conciliar, Cobros y depósitos en tránsito, Saldo en libros, Saldo según el banco y Diferencia
banco - libros.

> Las dos últimas tarjetas solo aparecen si la fecha **Hasta** es la misma en que termina un estado
> de cuenta cargado.

Cómo resolver los pendientes: [Depósitos y conciliación](12-depositos-y-conciliacion.md#resolver-un-pendiente).

## Rentabilidad Orden Taller

Una fila por orden con su costeo. Ver [Costeo](14-costeo.md).

**Filtros**: Compañía, Desde, Hasta (por omisión el último mes), Tipo de orden, Tipo
(de cliente), Estatus, Cliente y **Solo facturadas**.

| Columna | |
|---|---|
| Orden, Ingreso, Tipo de orden, Tipo, Estatus, Cliente, Paso | Datos de la orden |
| Ingresos, Materiales, Mano de obra, Costo total | Montos sin IVA |
| Margen, Margen % | En **rojo** si es negativo |
| Hrs est., Hrs reales | Totales de la tabla de pasos |

Útil para encontrar órdenes con margen negativo o con horas reales muy por encima de las
estimadas.

## Otras vistas útiles

| Necesito ver… | Dónde |
|---|---|
| Unidades en un paso | Lista de Orden Taller, filtro **Paso actual** |
| Órdenes detenidas | Lista de Orden Taller, filtro **Estatus = Inactivo** |
| Órdenes con saldo | Lista de Orden Taller, filtro **Estado de cobro = C X C** |
| Facturas pendientes | Acceso **Facturas pendientes** en el inicio del taller |
| Movimientos del banco por resolver | Reporte de conciliación, filtro **Solo pendientes** |
| Depósitos sin conciliar | Lista de Depósito bancario (indicador *Sin conciliar*) |
| Estado de resultados de una orden | Reporte estándar de ERPNext filtrado por el **Proyecto** de la orden |

[← 14. Costeo](14-costeo.md) · [16. Configuración →](16-configuracion.md)
