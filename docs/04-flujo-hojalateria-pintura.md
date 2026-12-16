# 4. Flujo de Hojalatería y Pintura

[← Índice](README.md)

Es el tipo de orden predeterminado. Los tres tipos de cliente (Particular, Agencia,
Aseguradora) usan los mismos 12 pasos; lo que cambia son las **reglas** que se piden en
cada uno.

## Diagrama

```mermaid
flowchart LR
    N([Nueva]) -->|Requiere recolección| REC[Recolección<br/><i>Chofer</i>]
    N -->|Sin recolección| RCP
    REC --> RCP[Recepción<br/><i>Asesor</i>]
    RCP --> CAR[Carrocería<br/><i>Hojalatero</i>]
    CAR --> PRE[Preparación<br/><i>Preparador</i>]
    PRE --> PIN[Pintura<br/><i>Pintor</i>]
    PIN --> ARM[Armado<br/><i>Armador</i>]
    ARM --> PUL[Pulido<br/><i>Pulidor</i>]
    PUL --> CC{Control de calidad<br/><i>Inspector</i>}
    CC -->|Aprobado| LAV[Lavado<br/><i>Lavador</i>]
    CC -.->|Retrabajo| CAR & PRE & PIN & ARM & PUL
    LAV --> ENT[Entrega<br/><i>Asesor</i>]
    ENT --> COB[Cobro<br/><i>Cajero</i>]
    COB --> FAC[Facturación<br/><i>Facturista</i>]
    FAC --> FIN([Orden cerrada<br/>Estatus Terminado])
```

## Qué se necesita en cada paso

Estas son las reglas que vienen instaladas. El Jefe de Taller puede cambiarlas o
desactivarlas (ver [Reglas de transición](09-reglas-de-transicion.md)).

| Paso | Para completarlo / entrar se requiere | Aplica a |
|---|---|---|
| **Recolección** | Inventario enviado (firmas y fotos) | Todos, si requiere recolección |
| **Recepción** | Inventario enviado | Todos |
| | **Placas o VIN** en el inventario | Todos |
| | **Valuación aprobada** (enviada) | Todos |
| **Entrar a Carrocería** | Número de siniestro y *Autorizado por la aseguradora* | Aseguradora |
| | **Orden de la agencia** capturada en el inventario | Agencia |
| | **Presupuesto aprobado** (se marca al enviar la orden de venta) | Particular |
| **Control de calidad** | *Checklist de calidad aprobado* marcado (si no, enviar a retrabajo) | Todos |
| **Entrega** | *Recibido por* y *Fecha de entrega* | Todos |
| **Cobro** | Saldo del cliente en cero | Particular |
| | Deducible cobrado completo | Aseguradora |
| | Solo **advierte** si hay saldo y la forma de pago no es *Crédito* | Agencia |
| **Facturación** | Facturas de venta **enviadas** (*Facturado*) | Todos |

## Recorrido típico

```mermaid
sequenceDiagram
    autonumber
    actor CH as Chofer
    actor AS as Asesor
    actor OP as Operarios
    actor IC as Inspector
    actor CA as Cajero
    actor FA as Facturista
    AS->>AS: Crea la orden (tipo de cliente, cliente)
    opt Requiere recolección
        CH->>CH: Levanta y envía el inventario en sitio
    end
    AS->>AS: Recepción: inventario (o llegada de la unidad)
    AS->>AS: Crear → Valuación (Audatex o manual) y aprobarla
    Note over AS: Las partidas pasan a los conceptos
    AS->>AS: Crear → Cotización / Orden de venta
    OP->>OP: Carrocería → Preparación → Pintura → Armado → Pulido
    IC->>IC: Control de calidad: checklist o retrabajo
    OP->>OP: Lavado
    AS->>AS: Entrega: recibido por, fecha, fotos y firma
    CA->>CA: Cobro (anticipos, saldo, deducible)
    FA->>FA: Factura enviada y timbrada (CFDI)
    FA->>FA: Facturación → Completar: orden cerrada
```

## Diferencias por tipo de cliente

| | Particular | Agencia | Aseguradora |
|---|---|---|---|
| **Cliente de la orden** | Dueño del vehículo | La agencia | El asegurado |
| **Valuación** | Captura manual | PDF de Audatex | PDF de Audatex |
| **Antes de Carrocería** | Presupuesto aprobado | Orden de la agencia | Siniestro autorizado |
| **Recolección** | En el domicilio capturado | En la dirección de la agencia | En el domicilio capturado |
| **Quién paga** | El cliente | La agencia | Aseguradora (conceptos − deducible) y asegurado (deducible) |
| **Cobro** | Saldo en cero | Puede quedar a crédito | Deducible cobrado |

## Fotos de calidad y entrega

En la orden, la sección **Fotos de calidad y entrega** guarda el estado en que sale la unidad
después del control de calidad, y la **firma de quien recibe la unidad**. Las fotos de la
recepción van en el [inventario](06-inventario.md). Todas las fotos y firmas son
**privadas**: solo las ven usuarios con acceso a la orden.

[← 3. Flujo de trabajo](03-flujo-de-trabajo.md) · [5. Mecánica y Ambos →](05-flujo-mecanica.md)
