# 3. Flujo de trabajo: pasos y estados

[← Índice](README.md)

Cada orden recorre una **secuencia de pasos** según su tipo de orden. Todos los flujos
empiezan en **Nueva** y terminan en **Facturación**.

## Estados de un paso

Cada paso entra **En Proceso** y sale **Completado** o **Anulado** (si el paso no aplica y
se omite). Desde cualquiera de los dos la orden puede avanzar al siguiente paso.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> EnProceso: Enviar a paso
    EnProceso --> Completado: Completar
    EnProceso --> Anulado: Anular
    Completado --> [*]: Enviar al siguiente paso
    Anulado --> [*]: Enviar al siguiente paso
    EnProceso: En Proceso
```

En el sistema cada estado se llama `<Paso> - <Estado>`, por ejemplo `Pintura - En Proceso`
o `Recepción - Completado`.

- El último paso (**Facturación**) no se puede anular. Al completarlo la orden queda
  **enviada** (cerrada), su estatus pasa a **Terminado** y su proyecto a *Completed*.
- Recolección y Recepción no se pueden completar ni anular sin el
  [inventario](06-inventario.md) enviado.

## Cómo mover la orden

1. Abre la orden.
2. Menú **Acciones** (arriba a la derecha): solo aparecen las acciones que tu rol puede hacer
   en el paso actual.
3. Elige la acción: **Enviar a …**, **Completar**, **Anular** o **Retrabajo a …**.
4. Si una [regla de transición](09-reglas-de-transicion.md) no se cumple, el sistema muestra
   el mensaje y no deja avanzar (o solo advierte).

```mermaid
sequenceDiagram
    actor U as Usuario del paso
    participant O as Orden Taller
    participant R as Reglas de transición
    participant T as Tabla de pasos / Timesheet
    U->>O: Acciones → Completar
    O->>R: ¿Se cumplen las reglas?
    alt Alguna regla "Bloquear" no se cumple
        R-->>U: Mensaje, la orden no cambia
    else Se cumplen (o solo "Advertir")
        R-->>O: OK (y avisos naranjas, si hay)
        O->>T: Cierra el tramo En Proceso: suma horas reales y crea Timesheet
        O-->>U: Paso Completado
    end
```

## Primer paso: Recolección o Recepción

Desde **Nueva**:

- Si la orden tiene **Requiere recolección** → acción **Programar Recolección** (Chofer).
- Si no → acción **Enviar a Recepción**.

Mecánica no tiene Recolección: siempre empieza en Recepción.
Solo el **Asesor de Servicio** o el **Jefe de Taller** arrancan el flujo.

## Tabla de pasos y horas

La sección **Flujo de la orden** tiene la tabla **Pasos**, que mantiene el sistema:

| Columna | Qué es |
|---|---|
| Paso | Nombre del paso |
| Estado | En Proceso / Completado / Anulado / vacío (por iniciar) |
| Empleado | Quien hace el paso. Se llena con el empleado del usuario que lo inicia; **se puede cambiar**. Su Timesheet va a su nombre. |
| Movido por | Usuario que hizo el último cambio |
| Fecha y hora | Del último cambio |
| Hrs est. | Horas estimadas (editable) |
| Hrs reales | Se suman solas mientras el paso está En Proceso; **se pueden corregir a mano** |

Reglas de la tabla:

- Al entrar a un paso, su fila queda **En Proceso**. Los pasos anteriores que no se tocaron
  (p. ej. Recolección si no se requirió) quedan **Anulados**.
- Las **horas reales** suman todo el tiempo En Proceso, incluyendo retrabajos.
- Un **retrabajo** limpia los pasos posteriores al paso al que regresa la unidad.
- Debajo de la tabla están el **Total hrs estimadas** y el **Total hrs reales**.
- Las horas se pueden corregir incluso con la orden terminada.

Horas estimadas por omisión:

| Paso | Hrs | Paso | Hrs |
|---|---|---|---|
| Recolección | 0.5 | Diagnóstico | 1 |
| Recepción | 0.5 | Cotización | 0.5 |
| Carrocería | 8 | Autorización del cliente | 0 |
| Preparación | 4 | Refacciones | 0.5 |
| Pintura | 4 | Reparación | 3 |
| Armado | 3 | Hallazgo adicional | 0.5 |
| Pulido | 2 | Control de calidad y ruta | 0.5 |
| Control de calidad | 1 | Lavado | 1 |
| Entrega | 0.5 | Cobro / Facturación | 0.5 c/u |

## Retrabajo

El paso de calidad puede regresar la unidad a un paso anterior con **Retrabajo a …**
(estando En Proceso):

| Tipo de orden | Paso de calidad | Puede regresar a |
|---|---|---|
| Hojalatería y Pintura | Control de calidad | Carrocería, Preparación, Pintura, Armado, Pulido |
| Mecánica | Control de calidad y ruta | Reparación |
| Ambos | Control de calidad y ruta | Reparación, Carrocería, Preparación, Pintura, Armado, Pulido |

## Cancelar y reactivar

Solo el **Jefe de Taller**.

```mermaid
stateDiagram-v2
    direction LR
    Cualquier: Cualquier estado abierto
    Cualquier --> Cancelada: Cancelar
    Cancelada --> Nueva: Reactivar
    Nueva --> Cualquier: Enviar a Recolección / Recepción
```

- **Cancelar** se puede desde cualquier estado mientras la orden no esté cerrada. Anula el
  paso en curso, pone el estatus en **Cancelado** y el proyecto en *Cancelled*.
- **Reactivar** regresa la orden a **Nueva** con estatus **Activo**. Limpia los estados de los
  pasos pero **conserva las horas reales** acumuladas.

## Responsable de cada paso

| Paso | Rol |
|---|---|
| Recolección | Chofer |
| Recepción, Cotización, Autorización del cliente, Entrega | Asesor de Servicio |
| Carrocería | Hojalatero |
| Preparación | Preparador |
| Pintura | Pintor |
| Armado | Armador |
| Pulido | Pulidor |
| Control de calidad, Control de calidad y ruta | Inspector de Calidad |
| Diagnóstico, Reparación, Hallazgo adicional | Mecánico |
| Refacciones | Almacenista |
| Lavado | Lavador |
| Cobro | Cajero |
| Facturación | Facturista |

El **Jefe de Taller** puede hacer cualquier transición. Quien completa un paso también
puede enviarlo al siguiente.

Los detalles de cada tipo de orden están en:
- [4. Flujo de Hojalatería y Pintura](04-flujo-hojalateria-pintura.md)
- [5. Flujo de Mecánica y Ambos](05-flujo-mecanica.md)

[← 2. La Orden Taller](02-orden-taller.md) · [4. Hojalatería y Pintura →](04-flujo-hojalateria-pintura.md)
