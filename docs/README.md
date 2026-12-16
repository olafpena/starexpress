# Manual de usuario — Taller StarExpress

Manual para el personal del taller que usa la app **Taller** (órdenes, flujo de trabajo,
inventario, valuación, cobranza y costeo) y la facturación electrónica **CFDI** dentro de
ERPNext.

> Este manual describe **cómo se usa** el sistema. La parte técnica (instalación,
> desarrollo, pruebas) está en el [README del repositorio](../README.md) y en
> [docker/README.md](../docker/README.md).

## Vista general

```mermaid
flowchart LR
    A([Cliente / Agencia / Aseguradora]) --> B[Orden Taller]
    B --> C[Inventario de la unidad<br/>fotos y firmas]
    B --> D[Valuación<br/>Audatex o manual]
    D --> E[Conceptos de la orden]
    C & E --> F[Flujo de pasos<br/>Recepción → … → Entrega]
    F --> G[Cotización → Orden de venta]
    G --> H[Factura de venta]
    H --> I[CFDI timbrado]
    G & H --> J[Cobros]
    J --> K[Depósito bancario<br/>y conciliación con<br/>el estado de cuenta]
    F --> L[Costeo: horas y materiales]
    J & H & L --> M[Reportes:<br/>Cobranza, Conciliación<br/>y Rentabilidad]
```

## Índice

| # | Tema | Para quién |
|---|---|---|
| 1 | [Introducción: conceptos, roles y navegación](01-introduccion.md) | Todos |
| 2 | [La Orden Taller](02-orden-taller.md) | Asesor de servicio, Jefe de taller |
| 3 | [Flujo de trabajo: pasos y estados](03-flujo-de-trabajo.md) | Todos |
| 4 | [Flujo de Hojalatería y Pintura](04-flujo-hojalateria-pintura.md) | Taller de carrocería |
| 5 | [Flujo de Mecánica y Ambos](05-flujo-mecanica.md) | Mecánicos, Asesor de servicio |
| 6 | [Inventario de la unidad](06-inventario.md) | Chofer, Asesor de servicio |
| 7 | [Valuación (Audatex o captura manual)](07-valuacion.md) | Asesor de servicio |
| 8 | [Vehículos y VIN](08-vehiculos-vin.md) | Asesor de servicio |
| 9 | [Reglas de transición](09-reglas-de-transicion.md) | Jefe de taller |
| 10 | [Ventas: cotización, orden de venta y factura](10-ventas-y-facturacion.md) | Asesor, Facturista |
| 11 | [Cobros y estado de cobro](11-cobros.md) | Cajero, Facturista |
| 12 | [Depósitos bancarios y conciliación](12-depositos-y-conciliacion.md) | Cajero (depósitos), Facturista, Jefe de taller |
| 13 | [Facturación electrónica CFDI 4.0](13-cfdi.md) | Facturista |
| 14 | [Costeo y rentabilidad por orden](14-costeo.md) | Jefe de taller, Facturista |
| 15 | [Reportes](15-reportes.md) | Jefe de taller, Facturista |
| 16 | [Configuración y administración](16-configuracion.md) | Administrador del sistema |
| 17 | [Mensajes frecuentes y cómo resolverlos](17-mensajes-frecuentes.md) | Todos |

## Recorridos rápidos por puesto

| Si eres… | Lee primero |
|---|---|
| **Asesor de servicio** | 2 → 3 → 6 → 7 → 10 |
| **Chofer** | 6 (Recolección) → 3 |
| **Hojalatero, preparador, pintor, armador, pulidor, lavador** | 3 → 4 |
| **Mecánico / almacenista** | 3 → 5 |
| **Inspector de calidad** | 3 → 4 (Control de calidad) → 5 (Control de calidad y ruta) |
| **Cajero** | 11 → 12 (Registrar un depósito) |
| **Facturista** | 10 → 11 → 13 → 12 → 15 |
| **Jefe de taller** | Todo, en especial 3, 9, 12, 14 y 15 |
| **Administrador** | 16 |
