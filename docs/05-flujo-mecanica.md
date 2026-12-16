# 5. Flujo de Mecánica y Ambos

[← Índice](README.md)

## Mecánica

Las órdenes de **Mecánica** no llevan valuación de Audatex: el trabajo se diagnostica, se
cotiza y el cliente lo autoriza. No tienen paso de Recolección.

```mermaid
flowchart LR
    N([Nueva]) --> RCP[Recepción<br/><i>Asesor</i>]
    RCP --> DIA[Diagnóstico<br/><i>Mecánico</i>]
    DIA --> COT[Cotización<br/><i>Asesor</i>]
    COT --> AUT[Autorización del cliente<br/><i>Asesor</i>]
    AUT --> REF[Refacciones<br/><i>Almacenista</i>]
    REF --> REP[Reparación<br/><i>Mecánico</i>]
    REP --> HAL[Hallazgo adicional<br/><i>Mecánico</i>]
    HAL --> CCR{Control de calidad<br/>y ruta<br/><i>Inspector</i>}
    CCR -.->|Retrabajo| REP
    CCR -->|Aprobado| LAV[Lavado]
    LAV --> ENT[Entrega] --> COB[Cobro] --> FAC[Facturación]
    FAC --> FIN([Orden cerrada])
```

| Paso | Para completarlo |
|---|---|
| **Recepción** | Inventario enviado, con placas o VIN |
| **Diagnóstico** | Capturar el **Diagnóstico** en la sección *Mecánica* |
| **Cotización** | Crear la cotización (**Crear → Cotización**) |
| **Autorización del cliente** | *Presupuesto aprobado*: se marca solo al **enviar la orden de venta** (o a mano) |
| **Refacciones** | — (surtir las piezas; ver *Consumo de materiales* en [Costeo](14-costeo.md)) |
| **Reparación** | — |
| **Hallazgo adicional** | Describir el hallazgo en la orden y agregar el trabajo a la orden de venta con **Actualizar artículos**. Si no hubo hallazgo, **Anular** el paso |
| **Control de calidad y ruta** | *Checklist de calidad aprobado* (incluye prueba de ruta), o **Retrabajo a Reparación** |
| **Entrega, Cobro, Facturación** | Igual que en Hojalatería y Pintura |

### Recorrido de autorización

```mermaid
sequenceDiagram
    actor ME as Mecánico
    actor AS as Asesor
    actor CL as Cliente
    ME->>AS: Diagnóstico capturado
    AS->>AS: Agrega conceptos a la orden
    AS->>CL: Crear → Cotización (Quotation), se envía al cliente
    CL-->>AS: Acepta
    AS->>AS: Crear → Orden de venta y Enviar
    Note over AS: Presupuesto aprobado ✔
    ME->>ME: Reparación
    opt Hallazgo adicional
        ME->>AS: Describe el hallazgo
        AS->>CL: Pide autorización
        AS->>AS: Orden de venta → Actualizar artículos
    end
```

## Ambos

**Ambos** junta en una sola orden la mecánica y después la carrocería, con un solo control
de calidad al final.

```mermaid
flowchart LR
    N([Nueva]) -->|Requiere recolección| REC[Recolección]
    N -->|Sin recolección| RCP
    REC --> RCP[Recepción]
    RCP --> DIA[Diagnóstico] --> COT[Cotización] --> AUT[Autorización<br/>del cliente]
    AUT --> REF[Refacciones] --> REP[Reparación] --> HAL[Hallazgo<br/>adicional]
    HAL --> CAR[Carrocería] --> PRE[Preparación] --> PIN[Pintura] --> ARM[Armado] --> PUL[Pulido]
    PUL --> CCR{Control de calidad<br/>y ruta}
    CCR -.->|Retrabajo| REP & CAR & PRE & PIN & ARM & PUL
    CCR --> LAV[Lavado] --> ENT[Entrega] --> COB[Cobro] --> FAC[Facturación]
```

En Ambos aplican **las reglas de los dos tipos**: las de Mecánica (diagnóstico, cotización,
autorización, hallazgo, checklist) y las de Hojalatería y Pintura (valuación aprobada en
Recepción, requisitos antes de Carrocería por tipo de cliente). Ambos sí lleva
[valuación](07-valuacion.md).

## Comparativo de los tres tipos de orden

| | Hojalatería y Pintura | Mecánica | Ambos |
|---|---|---|---|
| Pasos | 12 | 12 | 18 |
| Recolección | Opcional | No | Opcional |
| Valuación | Sí | No | Sí |
| Sección *Mecánica* | No | Sí | Sí |
| Paso de calidad | Control de calidad | Control de calidad y ruta | Control de calidad y ruta |
| Cotización y venta | Igual en los tres | | |

[← 4. Hojalatería y Pintura](04-flujo-hojalateria-pintura.md) · [6. Inventario →](06-inventario.md)
