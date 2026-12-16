# 7. Valuación (Audatex o captura manual)

[← Índice](README.md)

La **Valuación** es el presupuesto de los daños. Es parte del flujo de **Hojalatería y
Pintura** y de **Ambos** (Mecánica no lleva valuación). Para completar **Recepción** la orden
necesita su valuación **aprobada** (enviada).

| Tipo de cliente | Origen de la valuación |
|---|---|
| Agencia, Aseguradora | **Audatex**: se adjunta el *Reporte Completo* en PDF y el sistema lo lee |
| Particular | **Captura manual** de las partidas |

## Flujo de la valuación

```mermaid
flowchart TD
    A[Orden: Crear → Valuación] --> B{Origen}
    B -->|Audatex| C[Adjuntar PDF<br/>Leer PDF de Audatex]
    C --> D[Se llenan expediente, vehículo,<br/>partidas y totales del PDF]
    D --> E{¿Partidas = Suma total<br/>sin IVA del PDF ±$1?}
    E -->|No| F[Corregir partidas] --> E
    B -->|Captura manual| G[Capturar partidas a mano]
    E -->|Sí| H[Enviar = Aprobar]
    G --> H
    H --> I[Orden: Valuación aprobada ✔]
    H --> J[Partidas → Conceptos de la orden]
    H --> K[Vehículo → Inventario]
    H --> L[Aseguradora: siniestro, póliza,<br/>autorización, monto autorizado]
```

## Paso a paso

1. En la orden: **Crear → Valuación**. La valuación queda ligada a la orden desde ese momento.
2. Elige el **Origen**.
3. **Audatex**:
   1. Adjunta el PDF en *PDF de Audatex*.
   2. Botón **Leer PDF de Audatex**. Se llenan expediente (reclamo, expediente, póliza,
      versión, proveedor, causa, fechas, autorizado por), vehículo, UT por hora, tarifa por
      hora, partidas, totales del documento y notas.
   3. El tablero muestra **Cuadra con Audatex** o **Diferencia con Audatex**.
4. **Captura manual**: agrega las partidas una por una.
5. Revisa y **Envía** (aprueba) la valuación.

## Partidas

| Tipo de partida | Artículo en la orden | Nota |
|---|---|---|
| Refacción | `VAL-REF` | Con número de pieza y descuento |
| Mano de obra hojalatería | `MO-HOJ` | Cantidad en **horas** = UT ÷ UT por hora |
| Mano de obra pintura | `MO-PINT` | Cantidad en horas |
| Material de pintura | `VAL-MATP` | |
| Material de reparación | `VAL-MATR` | |
| Otro | `VAL-OTRO` | |

Cada partida lleva cantidad, precio unitario y **descuento %**. Totales: refacciones, mano de
obra, materiales, otros, deducciones (descuentos), subtotal sin IVA, IVA y total con IVA.

## Aprobar (enviar)

Para aprobarla:

- debe tener al menos una partida;
- si es de Audatex, el PDF debe estar adjunto y la **diferencia** entre el subtotal de las
  partidas y la *Suma total sin IVA* del PDF debe ser de **$1 o menos**;
- si la orden es de Agencia o Aseguradora y la captura es manual, solo se advierte.

Al aprobarla:

- la orden queda con **Valuación aprobada**;
- los datos del vehículo llenan lo vacío del **inventario**; si no hay vehículo registrado
  con ese VIN o placas, se crea;
- en **Aseguradora**: número de siniestro (reclamo o expediente), póliza, *Autorizado por la
  aseguradora* (si el estado en Audatex es *Autorizado*) y **monto autorizado**;
- las partidas con importe pasan a los **conceptos** de la orden, **si aún no hay orden de
  venta**. Si ya la hay, los conceptos no se tocan y se avisa.

## Conceptos ligados a la valuación

Los conceptos que vienen de la valuación quedan **bloqueados** en la orden: no se cambia el
artículo, el detalle, la cantidad ni el precio, y no se quitan. Sí se agregan renglones
nuevos para extras.

## Cambiar una valuación aprobada

Solo hay **una valuación vigente** por orden.

```mermaid
sequenceDiagram
    actor JT as Jefe de Taller
    participant V as Valuación
    participant O as Orden
    JT->>V: Cancelar
    V->>O: Valuación aprobada = No, conceptos se desligan
    JT->>V: Modificar (Amend) → nueva versión
    JT->>V: Corregir y Enviar
    V->>O: Valuación aprobada ✔, conceptos reemplazados
```

Mientras no se apruebe la nueva, los conceptos anteriores quedan como capturados a mano.

## Permisos

| Rol | Puede |
|---|---|
| Asesor de Servicio | Crear, editar y aprobar (enviar) |
| Jefe de Taller | Además cancelar, modificar y borrar |
| Demás roles | Solo consultar |

[← 6. Inventario](06-inventario.md) · [8. Vehículos y VIN →](08-vehiculos-vin.md)
