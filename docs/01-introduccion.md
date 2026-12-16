# 1. Introducción: conceptos, roles y navegación

[← Índice](README.md)

## Qué hace el sistema

El taller trabaja dos tipos de servicio: **mecánica** y **hojalatería y pintura**. Cada
vehículo que entra tiene una **Orden Taller** (O.S.) que recorre un flujo de pasos, desde
la recolección o recepción hasta la facturación. La orden no lleva contabilidad propia:
crea y sigue los documentos estándar de ERPNext (cotización, orden de venta, factura, pago),
que hacen los asientos contables. La factura se timbra como **CFDI 4.0**.

## Glosario

| Término | Qué significa |
|---|---|
| **Orden Taller (O.S.)** | La orden de servicio del vehículo. Es el documento central. |
| **Tipo de orden** | `Hojalatería y Pintura` (predeterminado), `Mecánica` o `Ambos` (primero mecánica y luego carrocería). Define los pasos. |
| **Tipo de cliente** (tipo de flujo) | Quién paga: `Particular`, `Agencia` (la agencia es el cliente) o `Aseguradora` (la aseguradora paga y el asegurado paga el deducible). |
| **Paso** | Una etapa del trabajo (Recepción, Carrocería, Pintura…). |
| **Estado del paso** | Cada paso está `En Proceso`, `Completado` o `Anulado` (paso omitido). |
| **Estatus** | Situación general de la orden: `Activo`, `Inactivo`, `Cancelado`, `Terminado`. Es distinto del paso. |
| **Inventario** | La hoja de recepción del vehículo: datos, accesorios, daños, fotos y firmas. |
| **Valuación** | El presupuesto de daños: viene del PDF de Audatex o se captura a mano. |
| **Conceptos** | Los renglones que se cobran en la orden (mano de obra, refacciones, materiales). |
| **Regla de transición** | Una condición que bloquea o advierte antes de pasar a otro paso. |
| **Deducible** | Lo que paga el asegurado en un siniestro; se captura **con IVA**. |
| **C X C** | Cuentas por cobrar: la orden tiene saldo pendiente. |
| **Estéticas** | Facturas de agencia sin orden (artículo `ESTETICA`). Cuentan como ingreso, no como cobranza. |
| **Depósito bancario** | Pasa al banco los cobros con tarjeta o en efectivo, con la comisión de la terminal. |
| **Estado de cuenta bancario** | El PDF mensual de BBVA cargado al sistema, con un renglón por movimiento. |
| **Conciliación** | Cruzar los movimientos del banco con los cobros, depósitos y pagos registrados. |
| **Costeo** | Ingresos, materiales y mano de obra de cada orden: su margen. |
| **CFDI** | Comprobante Fiscal Digital por Internet: la factura electrónica del SAT. |

## Roles

Cada usuario tiene uno o varios roles. El rol decide qué pasos puede mover.

| Rol | Pasos que mueve | Además |
|---|---|---|
| **Jefe de Taller** | Todos | Es el único que **cancela** y **reactiva** órdenes. Administra reglas, estatus y zonas. Registra depósitos, concilia el banco y ve el costeo. |
| **Asesor de Servicio** | Recepción, Cotización, Autorización del cliente, Entrega | Crea órdenes, levanta inventarios y carga y aprueba valuaciones. |
| **Chofer** | Recolección | Levanta el inventario en la recolección. |
| **Hojalatero** | Carrocería | |
| **Preparador** | Preparación | |
| **Pintor** | Pintura | |
| **Armador** | Armado | |
| **Pulidor** | Pulido | |
| **Inspector de Calidad** | Control de calidad, Control de calidad y ruta | Puede regresar la unidad a retrabajo. |
| **Mecánico** | Diagnóstico, Reparación, Hallazgo adicional | |
| **Almacenista** | Refacciones | |
| **Lavador** | Lavado | |
| **Cajero** | Cobro | Registra depósitos bancarios. |
| **Facturista** | Facturación | Envía órdenes, registra depósitos bancarios, carga estados de cuenta, concilia y ve el costeo. |

```mermaid
flowchart TB
    JT[Jefe de Taller<br/>todo + cancelar/reactivar]
    JT --- AS[Asesor de Servicio]
    JT --- OP[Operarios<br/>Hojalatero · Preparador · Pintor<br/>Armador · Pulidor · Lavador]
    JT --- ME[Mecánico · Almacenista]
    JT --- IC[Inspector de Calidad]
    JT --- CA[Cajero]
    JT --- FA[Facturista]
    JT --- CH[Chofer]
```

> Para crear cobros, registrar depósitos y conciliar, el usuario necesita además el rol
> **Accounts User** de ERPNext. Lo asigna el administrador.

> Para que las horas de cada paso se registren a nombre de una persona, su **Empleado**
> debe tener ligado su **usuario** (campo *User ID* del Employee). Ver
> [Costeo](14-costeo.md).

## Navegación

En el Desk, la app **Taller** aparece en el selector de apps y en el menú lateral.
La pantalla de inicio tiene accesos directos: **Órdenes activas**, **En proceso**,
**Facturas pendientes**, **Nueva Orden Taller**, **Inventario** y **Valuación Taller**.

| Sección del menú | Opciones |
|---|---|
| **Operación** | Orden Taller, Inventario, Valuación Taller, Vehículo Taller |
| **Ventas** | Cotización, Orden de venta, Factura de venta, Pago, Depósito bancario, Estado de cuenta bancario, Conciliación bancaria, Reporte de conciliación, Cobranza mensual, Rentabilidad por orden |
| **Configuración** | Configuración Taller, Estatus Orden Taller, Regla Transición Taller, Concepto Orden Taller, Zona de Carrocería, Daño de Carrocería |

Siguiente: [2. La Orden Taller →](02-orden-taller.md)
