# 2. La Orden Taller

[← Índice](README.md)

La **Orden Taller** (O.S.) es el expediente del vehículo en el taller. Todo lo demás
(inventario, valuación, cotización, factura, cobros, horas) cuelga de ella.

## Crear una orden

1. **Taller → Orden Taller → + Nuevo** (o el acceso *Nueva Orden Taller* del inicio).
2. Llena la sección **General**:
   - **Tipo de orden**: `Hojalatería y Pintura`, `Mecánica` o `Ambos`.
   - **Tipo de cliente**: `Particular`, `Agencia` o `Aseguradora`.
   - **Estatus**: nace en `Activo`.
3. En **Cliente** elige el Customer que **recibe la factura**:
   - Particular: el dueño del vehículo.
   - Agencia: la agencia (el campo se llama *Agencia (cliente)*).
   - Aseguradora: el asegurado (paga el deducible); la aseguradora va en la sección *Aseguradora*.
4. Si la unidad se recoge fuera del taller, marca **Requiere recolección** y captura la
   **Dirección de recolección**. En Agencia se llena sola con la dirección registrada de la agencia.
5. **Guarda**. Al guardar, el sistema:
   - genera la tabla de **Pasos** según el tipo de orden y de cliente;
   - crea el **Inventario** de la unidad (vacío, con accesorios precargados);
   - crea un **Proyecto** de ERPNext para el costeo de la orden.

```mermaid
sequenceDiagram
    actor A as Asesor
    participant O as Orden Taller
    participant I as Inventario
    participant P as Proyecto (ERPNext)
    A->>O: Captura tipo de orden, tipo de cliente, cliente
    A->>O: Guardar
    O->>O: Genera la tabla de pasos
    O->>I: Crea el inventario (accesorios precargados)
    O->>P: Crea el proyecto de costeo
    O-->>A: Orden en estado "Nueva"
```

> El **tipo de orden** y el **tipo de cliente** solo se cambian mientras la orden está en
> **Nueva**. Si los cambias, guarda para que el flujo de pasos se vuelva a generar
> (el formulario lo avisa con una nota azul).

## Secciones del formulario

| Sección | Qué contiene |
|---|---|
| **General** | Tipo de orden, tipo de cliente, estatus, fecha de ingreso, compañía |
| **Cliente** | Cliente, nombre, teléfono, correo |
| **Flujo de la orden** | Tarjetas de los pasos y la tabla **Pasos**; vehículo y placas (vienen del inventario) |
| **Mecánica** | Diagnóstico y Hallazgo adicional (solo Mecánica y Ambos) |
| **Valuación** | Valuación ligada, si está aprobada y su total con IVA (solo Hojalatería y Pintura y Ambos) |
| **Conceptos** | Renglones a cobrar y subtotal sin IVA |
| **Aseguradora** | Aseguradora, siniestro, póliza, ajustador, autorización, monto autorizado, deducible |
| **Presupuesto y cobro** | Presupuesto aprobado, total facturable, forma de pago, cobrado, saldo, estado de cobro, nota de cobranza |
| **Costeo** | Ingresos, materiales, mano de obra, margen (solo Jefe de Taller, Facturista y System Manager) |
| **Calidad y entrega** | Checklist de calidad, observaciones, fecha de entrega, recibido por |
| **Facturación** | Folios y fecha de las facturas, estado del CFDI y folio fiscal (UUID) |
| **Documentos ERPNext** | Proyecto, cotización, órdenes de venta, facturas |
| **Inventario de la unidad** | Inventario ligado y kilometraje al llegar |
| **Fotos de calidad y entrega** | Fotos de cómo sale la unidad y firma de quien la recibe |

### Encabezado y tarjetas del flujo

- El encabezado muestra **Tipo de cliente · Paso actual** con un color por tipo
  (Agencia azul, Particular verde, Aseguradora morado). En Mecánica/Ambos muestra también
  el tipo de orden. Si el estatus no es *Activo*, muestra el estatus con su color.
- **Flujo de la orden** dibuja una tarjeta por paso: número, nombre y estado. La tarjeta del
  paso actual va resaltada; los pasos anulados se ven en gris.
- En el tablero aparecen indicadores de **C X C** (con el monto por cobrar), **Cobrado** y
  **Margen**.

### Botones

| Menú | Botón | Cuándo aparece |
|---|---|---|
| **Crear** | Cotización | Hay conceptos y aún no hay cotización ni orden de venta |
| | Orden de venta | Hay conceptos y falta la orden de venta (o la del deducible) |
| | Factura | Hay orden de venta sin factura |
| | Cobro / Cobro aseguradora | Hay orden de venta |
| | Cobro deducible | Hay orden de venta del deducible (Aseguradora) |
| | Cobro dividido | Hay orden de venta |
| | Valuación | Hojalatería y Pintura o Ambos, sin valuación |
| | Consumo de materiales | La orden tiene proyecto |
| **Ver** | Valuación, Inventario, Proyecto, Timesheets | Cuando existen |

Los botones de acción del flujo (*Enviar a…*, *Completar*, *Anular*, *Retrabajo a…*,
*Cancelar*) están en el menú **Acciones** del workflow. Ver [Flujo de trabajo](03-flujo-de-trabajo.md).

## Conceptos

Los conceptos son lo que se cobra. Cada renglón tiene **Artículo**, detalle, cantidad,
unidad, precio e importe. El precio se toma de la lista de precios de venta al elegir el
artículo.

- Los conceptos que vienen de la **valuación aprobada** (columna *Valuación* marcada) **no se
  pueden cambiar ni quitar** desde la orden. Para corregirlos se cancela y corrige la
  valuación. Sí puedes **agregar renglones nuevos** (hallazgos, complementos).
- En cuanto la orden tiene **orden de venta**, la tabla de conceptos queda de solo lectura.
  Un trabajo adicional se agrega en la orden de venta con **Actualizar artículos**.

## Estatus de la orden

El estatus es independiente del paso del flujo. Sirve para filtrar y para ver órdenes
detenidas.

| Estatus | Color | Cuándo |
|---|---|---|
| **Activo** | Verde | Toda orden nace así; al **reactivar** vuelve a Activo |
| **Inactivo** | Gris | A mano: orden detenida (p. ej. esperando al cliente o una pieza) |
| **Cancelado** | Rojo | Automático al **cancelar** la orden |
| **Terminado** | Azul | Automático al completar el **último paso** (Facturación) |

```mermaid
stateDiagram-v2
    [*] --> Activo: se crea la orden
    Activo --> Inactivo: a mano
    Inactivo --> Activo: a mano
    Activo --> Cancelado: Cancelar
    Inactivo --> Cancelado: Cancelar
    Cancelado --> Activo: Reactivar
    Activo --> Terminado: Facturación Completado
    Inactivo --> Terminado: Facturación Completado
```

- Se cambia desde el formulario (también en órdenes terminadas) o en bloque desde la lista
  (**Acciones → Editar**).
- El Jefe de Taller puede agregar estatus nuevos con su color en **Estatus Orden Taller**.
  Los cuatro de arriba son de sistema y no se pueden borrar.

## La lista de órdenes

- La columna **Estatus** se ve con su color y se puede filtrar haciendo clic.
- El indicador de la izquierda muestra el estado del workflow (paso y estado).
- El filtro **Paso actual** permite ver, por ejemplo, todas las unidades en Pintura.
- **Acciones → Facturar juntas**: una sola factura para varias órdenes de la misma agencia.
  Ver [Ventas](10-ventas-y-facturacion.md#facturar-varias-órdenes-juntas-agencias).

[← 1. Introducción](01-introduccion.md) · [3. Flujo de trabajo →](03-flujo-de-trabajo.md)
