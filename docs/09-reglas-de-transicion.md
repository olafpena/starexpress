# 9. Reglas de transición

[← Índice](README.md)

Las **reglas de transición** son las condiciones que el sistema revisa cada vez que una orden
cambia de estado. Las administra el **Jefe de Taller** desde el Desk, sin programar ni
desplegar: **Taller → Configuración → Regla Transición Taller**.

## Cómo funcionan

```mermaid
flowchart TD
    A[La orden cambia de estado] --> B[Se buscan las reglas activas que aplican:<br/>tipo de orden, tipo de cliente,<br/>estado origen, destino o paso]
    B --> C[Se evalúan en orden de prioridad]
    C --> D{¿La condición<br/>es verdadera?}
    D -->|Sí| OK[Sigue]
    D -->|No, regla Advertir| W[⚠ Aviso naranja y sigue]
    D -->|No, regla Bloquear| X[❌ Se junta el mensaje]
    X --> Y[Si hubo bloqueos: se muestran todos<br/>juntos y la orden NO cambia]
```

## Campos de una regla

| Campo | Uso |
|---|---|
| **Activa** | Desmárcala para apagar la regla sin borrarla |
| **Descripción** | Nombre de la regla |
| **Si no se cumple** | **Bloquear** (frena la transición) o **Advertir** (solo avisa) |
| **Prioridad** | Menor número = se evalúa primero |
| **Tipo de orden** | Todos / Hojalatería y Pintura / Mecánica / Ambos. Una orden *Ambos* toma también las reglas de Mecánica y de Hojalatería y Pintura |
| **Tipo de flujo** | Todos / Agencia / Particular / Aseguradora |
| **Paso** | Aplica al **entrar** a cualquier estado de ese paso |
| **Estado origen** | Opcional: solo si la orden viene de ese estado |
| **Estado destino** | Opcional: tiene prioridad sobre *Paso* (p. ej. `Recepción - Completado`) |
| **Condición** | Expresión que **debe ser verdadera** |
| **Mensaje si no se cumple** | Lo que verá el usuario |

## Escribir la condición

La condición es una expresión de Python. Variables disponibles:

| Variable | Qué es |
|---|---|
| `doc` | La orden con los valores nuevos (`doc.saldo_pendiente`, `doc.tipo_flujo`, …) |
| `anterior` | La orden antes de guardar |
| `origen` | Estado anterior, p. ej. `"Pintura - En Proceso"` |
| `destino` | Estado nuevo |
| `inventario` | Los campos del inventario de la orden (`inventario.placas`, `inventario.orden_agencia`…) |
| `frappe.db.get_value`, `frappe.utils` | Funciones seguras de consulta |

Ejemplos:

```python
doc.numero_siniestro and doc.autorizacion_aseguradora
doc.saldo_pendiente <= 0 or doc.forma_pago == "Crédito"
frappe.utils.date_diff(frappe.utils.today(), doc.fecha_ingreso) < 30
inventario and (inventario.placas or inventario.vin)
```

Si la condición tiene un error, el sistema lo muestra con un enlace a la regla.

## Reglas instaladas

| Regla | Tipo de orden | Tipo de cliente | Cuándo | Tipo |
|---|---|---|---|---|
| Diagnóstico registrado | Mecánica | Todos | Diagnóstico - Completado | Bloquear |
| Cotización creada | Mecánica | Todos | Cotización - Completado | Bloquear |
| Autorización del cliente | Mecánica | Todos | Autorización del cliente - Completado | Bloquear |
| Hallazgo documentado | Mecánica | Todos | Hallazgo adicional - Completado | Bloquear |
| Control de calidad y prueba de ruta | Mecánica | Todos | Control de calidad y ruta - Completado | Bloquear |
| Valuación aprobada | Hojalatería y Pintura | Todos | Recepción - Completado | Bloquear |
| Identificar el vehículo (placas o VIN) | Todos | Todos | Recepción - Completado | Bloquear |
| Siniestro autorizado antes de Carrocería | Hojalatería y Pintura | Aseguradora | Al entrar a Carrocería | Bloquear |
| Orden de la agencia antes de Carrocería | Hojalatería y Pintura | Agencia | Al entrar a Carrocería | Bloquear |
| Presupuesto aprobado antes de Carrocería | Hojalatería y Pintura | Particular | Al entrar a Carrocería | Bloquear |
| Checklist de calidad aprobado | Hojalatería y Pintura | Todos | Control de calidad - Completado | Bloquear |
| Entrega: quién recibe y cuándo | Todos | Todos | Entrega - Completado | Bloquear |
| Cobro liquidado | Todos | Particular | Cobro - Completado | Bloquear |
| Deducible cobrado | Todos | Aseguradora | Cobro - Completado | Bloquear |
| Aviso de saldo a crédito | Todos | Agencia | Cobro - Completado | **Advertir** |
| Facturas enviadas | Todos | Todos | Facturación - Completado | Bloquear |
| Aviso de CFDI sin timbrar | Todos | Todos | Facturación - Completado | **Advertir** |

Además de las reglas, hay dos controles fijos que no se pueden apagar:
el **inventario enviado** para salir de Recolección/Recepción, y la **valuación cuadrada con
Audatex** para aprobarla.

## Otra opción: condición en el workflow

En **Workflow → Flujo Hojalatería y Pintura → Transitions → Condition** se puede poner una
condición directamente en una transición. La diferencia: ahí la condición **oculta el
botón** en lugar de mostrar un mensaje. Sirve para acciones que no deben ni aparecer. Estas
condiciones se conservan cuando el administrador regenera el workflow.

[← 8. Vehículos y VIN](08-vehiculos-vin.md) · [10. Ventas →](10-ventas-y-facturacion.md)
