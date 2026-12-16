# 11. Cobros y estado de cobro

[← Índice](README.md)

Los cobros son **Pagos** (Payment Entry) de ERPNext ligados a la orden de venta (anticipo) o
a la factura (pago del saldo).

## Registrar un cobro

Desde la orden, menú **Crear**:

| Botón | Para |
|---|---|
| **Cobro** | Particular y Agencia |
| **Cobro aseguradora** | Lo que paga la aseguradora |
| **Cobro deducible** | Lo que paga el asegurado (Aseguradora) |
| **Cobro dividido** | Un cobro con varias formas de pago |

- Si la factura ya está **enviada**, el pago va contra la factura; si no, es un **anticipo**
  contra la orden de venta (que debe estar enviada).
- Se abre el pago en borrador: elige la **forma de pago**, revisa el monto y **envíalo**.

```mermaid
flowchart TD
    A[Crear → Cobro] --> B{¿Factura<br/>enviada?}
    B -->|Sí| C[Pago contra la factura]
    B -->|No| D{¿Orden de venta<br/>enviada?}
    D -->|Sí| E[Anticipo contra la orden de venta<br/>se aplica al facturar]
    D -->|No| X[❌ Envía primero la orden de venta]
```

### Cobro dividido

Para un cliente que paga, por ejemplo, $20,000 con tarjeta y $32,000 en efectivo:

1. **Crear → Cobro dividido**.
2. En Aseguradora, marca *Es el cobro del deducible* si es lo que paga el asegurado.
3. Un renglón por forma de pago: **forma de pago**, **monto**, referencia, fecha de depósito
   y nota.
4. **Registrar pagos**: se crea y **envía** un pago por cada renglón.

La suma no puede ser mayor que el saldo del documento. Cada forma de pago debe tener cuenta
configurada para la compañía.

### Campos del taller en el pago

| Campo | Uso |
|---|---|
| **Fecha de depósito** | Cuándo llegó el dinero al banco. Se puede capturar **con el pago ya enviado**. No puede ser anterior a la fecha del pago |
| **Nota del cobro** | Aparece en el reporte de cobranza (p. ej. "Anticipo faros") |
| **Depósito bancario** | Lo llena el sistema: el depósito que pasó este cobro al banco |

Si la fecha de depósito está vacía, cuenta la fecha de **conciliación** bancaria y, si no hay,
la del pago. Ver [Depósitos y conciliación](12-depositos-y-conciliacion.md).

### Cobros desde el estado de cuenta

Si una transferencia, un cheque o un depósito en efectivo llegó al banco y nadie capturó el cobro,
se puede crear desde el movimiento del estado de cuenta: toma la fecha, la referencia y el monto
del banco y queda conciliado. Ver
[Resolver un pendiente](12-depositos-y-conciliacion.md#resolver-un-pendiente).

## A dónde entra cada forma de pago

| Forma de pago | Cuenta | Grupo en el reporte |
|---|---|---|
| Cash (efectivo) | Caja | Efectivo |
| Credit Card, Debit Card, AMEX | Tarjetas por depositar (cuenta puente) | Tarjeta |
| Wire Transfer, Cheque, Bank Draft | Banco | Transferencia y cheque |

## Estado de cobro

Cada orden tiene un **Estado de cobro** calculado con todas sus órdenes de venta, facturas y
pagos (aseguradora y cliente):

```mermaid
stateDiagram-v2
    direction LR
    SV: Sin venta
    CXC: C X C
    COB: Cobrado
    [*] --> SV
    SV --> CXC: orden de venta o factura enviada
    CXC --> COB: todo pagado
    COB --> CXC: se cancela un pago<br/>o se agrega trabajo
```

| Estado | Significado |
|---|---|
| **Sin venta** | Aún no tiene orden de venta ni factura enviadas |
| **C X C** | Tiene saldo por cobrar (con o sin anticipos). El tablero muestra el monto |
| **Cobrado** | Todo pagado |

Usa la **Nota de cobranza** de la orden para anotar acuerdos de pago.

## El paso Cobro

| Tipo de cliente | Para completar Cobro |
|---|---|
| Particular | Saldo del cliente en cero |
| Aseguradora | Deducible cobrado completo (lo de la aseguradora puede seguir en C X C) |
| Agencia | No bloquea; advierte si hay saldo y la forma de pago no es *Crédito* |

[← 10. Ventas](10-ventas-y-facturacion.md) · [12. Depósitos y conciliación →](12-depositos-y-conciliacion.md)
