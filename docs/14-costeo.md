# 14. Costeo y rentabilidad por orden

[← Índice](README.md)

Cada orden sabe cuánto ingresó, cuánto costó y cuál fue su **margen**. La sección **Costeo**
de la orden solo la ven el **Jefe de Taller**, el **Facturista** y el **System Manager**.

## De dónde sale cada número

```mermaid
flowchart LR
    P[(Proyecto<br/>de la orden)]
    SI[Facturas enviadas<br/>sin IVA] --> ING[Ingresos]
    SE[Salidas de inventario<br/>materiales facturados<br/>y consumibles] --> MAT[Materiales]
    TS[Timesheets<br/>un tramo por paso] --> MO[Mano de obra]
    SI & SE & TS -.-> P
    ING --> MG[Margen = Ingresos − Materiales − Mano de obra]
    MAT --> MG
    MO --> MG
```

| Concepto | De dónde sale |
|---|---|
| **Ingresos (sin IVA)** | Facturas enviadas de la orden (en una factura de varias órdenes, solo la parte de esta) |
| **Costo de materiales** | Salidas de inventario con el proyecto de la orden: materiales facturados y consumibles, menos devoluciones |
| **Costo de mano de obra** | Timesheets del proyecto: horas reales × costo por hora |
| **Costo total** | Materiales + mano de obra |
| **Margen** y **Margen %** | Ingresos − costo total |

El tablero de la orden muestra el margen en verde o rojo.

## El proyecto de la orden

Al crear la orden se crea un **Proyecto** de ERPNext (centro de costo *Taller*). Todo lo que
genera la orden lleva ese proyecto: cotización, orden de venta, factura, pagos, consumos y
horas. Por eso también puedes ver la orden en los reportes estándar de ERPNext (Estado de
resultados filtrado por proyecto).

| La orden | El proyecto queda |
|---|---|
| Abierta | *Open* |
| Cerrada (Facturación completada) | *Completed* |
| Cancelada | *Cancelled* |

## Mano de obra automática

No hay que capturar horas. Cada vez que un paso **sale de En Proceso** (se completa, se anula,
va a retrabajo o se cancela la orden), el sistema:

1. suma el tiempo a **Hrs reales** del paso;
2. crea y envía un **Timesheet** por ese tramo, con el tipo de actividad `Taller - <paso>`, a
   nombre del **Empleado** del paso.

```mermaid
sequenceDiagram
    actor PI as Pintor
    participant O as Orden
    participant TS as Timesheet
    PI->>O: Enviar a Pintura (09:00)
    Note over O: Pintura En Proceso, empleado = pintor
    PI->>O: Completar (13:30)
    O->>O: Hrs reales Pintura += 4.5
    O->>TS: Timesheet 4.5 h · "Taller - Pintura" · empleado pintor
    TS-->>O: Costo de mano de obra actualizado
```

- El empleado se toma del usuario que inicia el paso (el **Employee** debe tener su usuario
  en *User ID*). Se puede cambiar en la columna *Empleado* de la tabla de pasos.
- Tramos de menos de un minuto no generan Timesheet.
- Si el Timesheet falla, el paso avanza igual y aparece un aviso para revisar el *Error Log*.
- Un trabajador puede tener varias órdenes abiertas a la vez (p. ej. mientras seca la pintura):
  el sistema permite horas encimadas.

### Costo por hora

El costo sale del tipo de actividad `Taller - <paso>` o, si existe, del costo por empleado
(*Activity Cost*). Valores de referencia instalados:

| Paso | $/hora | Paso | $/hora |
|---|---|---|---|
| Recolección | 90 | Diagnóstico | 150 |
| Carrocería | 150 | Reparación | 150 |
| Preparación | 120 | Hallazgo adicional | 150 |
| Pintura | 150 | Control de calidad y ruta | 120 |
| Armado | 120 | Lavado | 80 |
| Pulido | 110 | Recepción, Cotización, Autorización, Refacciones, Entrega, Cobro, Facturación | 0 |
| Control de calidad | 120 | | |

Ajústalos en **Activity Type** o por empleado en **Activity Cost**.

## Consumo de materiales

Los materiales que se usan pero **no se facturan** (lija, cinta, thinner…) se registran
como consumo:

1. En la orden: **Crear → Consumo de materiales**.
2. Se abre una **salida de material** (*Stock Entry*, Material Issue) con el proyecto de la
   orden y el almacén del taller.
3. Agrega los artículos y cantidades y **envíala**.

El costo se suma a **Costo de materiales**. Los materiales facturados (con artículo de
inventario) se descargan solos al enviar la factura.

## Ver el detalle

En la orden, menú **Ver**: **Proyecto** y **Timesheets**. Para comparar órdenes usa el
reporte [Rentabilidad Orden Taller](15-reportes.md#rentabilidad-orden-taller).

[← 13. CFDI](13-cfdi.md) · [15. Reportes →](15-reportes.md)
