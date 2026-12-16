# 10. Ventas: cotización, orden de venta y factura

[← Índice](README.md)

La orden no lleva contabilidad propia. Desde el botón **Crear** genera los documentos
estándar de ERPNext, que hacen los asientos contables. Todos quedan ligados a la orden (campo
*Orden Taller*) y a su proyecto, y tienen un botón **Orden de taller** para regresar a ella.

```mermaid
flowchart LR
    C[Conceptos<br/>de la orden] --> Q[Cotización<br/>Quotation]
    Q -->|enviada| SO[Orden de venta<br/>Sales Order]
    C -->|sin cotización| SO
    SO -->|Enviar| PA[Presupuesto<br/>aprobado ✔]
    SO --> AN[Anticipos<br/>Payment Entry]
    SO --> SI[Factura<br/>Sales Invoice]
    AN -.->|se aplican| SI
    SI --> CF[CFDI timbrado]
    SI --> PG[Cobro del saldo<br/>Payment Entry]
```

## Quién paga

| Tipo de cliente | Documentos | A nombre de |
|---|---|---|
| **Particular** | 1 orden de venta, 1 factura | El cliente |
| **Agencia** | 1 orden de venta, 1 factura (o una factura de varias órdenes) | La agencia |
| **Aseguradora** | **2** órdenes de venta y **2** facturas | La aseguradora: los conceptos **menos el deducible**. El asegurado: el **deducible** (artículo `DEDUCIBLE`) |

### Aseguradora y deducible

El deducible se captura en la orden **con IVA** (lo que paga el asegurado). El sistema lo
convierte a importe sin IVA para las órdenes de venta.

```mermaid
flowchart TD
    O[Orden Aseguradora<br/>Conceptos: $20,000 + IVA<br/>Deducible: $5,800 con IVA]
    O --> A[Orden de venta Aseguradora<br/>Conceptos $20,000<br/>Descuento $5,000<br/>= $15,000 + IVA]
    O --> D[Orden de venta Deducible<br/>al asegurado<br/>DEDUCIBLE $5,000 + IVA = $5,800]
    A --> FA[Factura aseguradora]
    D --> FD[Factura deducible]
```

*(Ejemplo con IVA 16 %.)*

## 1. Cotización

**Crear → Cotización** (aparece si hay conceptos y no hay cotización ni orden de venta).

- Se crea en borrador a nombre de quien paga, con los conceptos de la orden y la plantilla
  de impuestos predeterminada de la compañía.
- Revísala, envíala y mándala al cliente desde ERPNext.
- En Mecánica, crearla completa el requisito del paso **Cotización**.

## 2. Orden de venta

**Crear → Orden de venta**.

- Si la cotización está **enviada**, la orden de venta sale de ella; si no, de los conceptos.
- Fecha de entrega: la de la orden (o hoy).
- En Aseguradora con deducible se crean las dos órdenes de venta.
- Al **Enviar** la orden de venta, la orden marca **Presupuesto aprobado** (requisito de
  Carrocería en Particular y de Autorización del cliente en Mecánica).
- Con orden de venta, los conceptos de la orden quedan de solo lectura. Un trabajo adicional
  se agrega en la orden de venta con **Actualizar artículos** (los montos de la orden se
  recalculan solos).

## 3. Factura

**Crear → Factura** (aparece si hay una orden de venta sin factura). La orden de venta debe
estar **enviada**.

- Se crea una factura por cada orden de venta pendiente (en Aseguradora, dos).
- **Aplica los anticipos** automáticamente.
- Si hay artículos de inventario, la factura **descarga el inventario** (actualiza stock).
- Revísala y **envíala**. Después se timbra el CFDI (ver [CFDI](13-cfdi.md)).
- Los totales **no se redondean al peso**: el CFDI necesita centavos.

Al enviar o cancelar la factura, la orden actualiza **Facturas** (folios), **Fecha de
factura** y **Facturado**. *Facturado* se marca cuando todas las facturas requeridas están
enviadas; es el requisito para completar **Facturación**.

> Si creas la factura directamente desde la orden de venta en ERPNext, también se liga sola a
> la orden.

## Facturar varias órdenes juntas (agencias)

Las agencias suelen recibir una sola factura con varias O.S. del periodo.

1. **Taller → Orden Taller** (lista).
2. Marca las órdenes (al menos dos).
3. **Acciones → Facturar juntas** y confirma.
4. Se abre una **factura en borrador** con los renglones de todas; revísala y envíala.

Requisitos:

- mismas **compañía** y **cliente**;
- cada orden con su **orden de venta enviada** y **sin factura**;
- ninguna orden cancelada;
- ninguna orden de venta con descuento por deducible (esas se facturan solas).

```mermaid
flowchart LR
    O1[O.S. 001] --> SI
    O2[O.S. 002] --> SI
    O3[O.S. 003] --> SI[Factura única<br/>cada renglón lleva su O.S. y proyecto]
    SI --> R[A cada orden le toca la parte de sus renglones;<br/>los pagos se reparten en la misma proporción]
```

En la factura, el campo *Órdenes de taller* lista las órdenes, y el menú **Órdenes de taller**
tiene un botón por cada una.

## Montos de la orden

La orden **no** guarda montos a mano: se recalculan solos cada vez que se envía, cancela o
borra una cotización, orden de venta, factura o pago.

| Campo | Cómo se calcula |
|---|---|
| **Total facturable (con IVA)** | Facturas enviadas (o, si aún no hay, órdenes de venta enviadas) |
| **Cobrado** | Pagado contra facturas y anticipos contra órdenes de venta |
| **Saldo a cargo del cliente** | Lo que debe quien paga en el paso Cobro. En Aseguradora, el saldo del **deducible**. Sin orden de venta, el importe esperado |
| **Por cobrar (total)** | Lo que falta cobrar de toda la orden (cliente y aseguradora) |
| **Estado de cobro** | Ver [Cobros](11-cobros.md#estado-de-cobro) |
| **Facturado** | Todas las facturas requeridas enviadas |
| **Presupuesto aprobado** | Orden de venta enviada |

[← 9. Reglas](09-reglas-de-transicion.md) · [11. Cobros →](11-cobros.md)
