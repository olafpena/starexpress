# 16. Configuración y administración

[← Índice](README.md)

Capítulo para el **administrador del sistema** (System Manager) y el **Jefe de Taller**.

## Puesta en marcha

```mermaid
flowchart TD
    A[1. Compañía y plan de cuentas en ERPNext] --> B[2. Configuración Taller:<br/>elegir compañía y cuentas]
    B --> C[3. Botón Configurar compañía]
    C --> D[4. Usuarios con sus roles]
    D --> E[5. Empleados ligados a su usuario]
    E --> F[6. Clientes: agencias y aseguradoras<br/>con sus datos fiscales]
    F --> G[7. Revisar precios, costos por hora<br/>y reglas]
    G --> H[8. Datos fiscales CFDI<br/>de la compañía y artículos]
    H --> I[9. Cuenta bancaria para<br/>la conciliación]
```

## Configuración Taller

**Taller → Configuración → Configuración Taller**. No requiere terminal.

1. Elige la **Compañía** que factura el taller.
2. Las **cuentas** con el nombre sugerido se proponen solas; las que falten, elígelas a mano.
   Revísalas con tu contador.

| Cuenta | Nombre sugerido | Obligatoria |
|---|---|---|
| Cuentas por cobrar | CUENTAS POR COBRAR CLIENTES | Sí |
| Cuentas por pagar | CUENTAS POR PAGAR PROVEEDORES | Sí |
| Ingreso por materiales | VENTAS NACIONALES | Sí |
| Ingreso por servicios | INGRESOS POR SERVICIOS 1 | Sí |
| Costo de ventas | COSTO DE VENTAS | Sí |
| Redondeo | OTROS EGRESOS | Sí |
| Caja | CAJA PRINCIPAL | Sí |
| Banco | BANCO X MXN | Sí |
| Tarjetas por depositar | TARJETAS POR DEPOSITAR | No (se crea si falta) |
| Comisiones bancarias | COMISIONES BANCARIAS | No (se pide al registrar un depósito con comisión) |
| IVA acreditable | IVA ACREDITABLE PAGADO | No (vacía: la comisión va completa a comisiones) |

3. Botón **Configurar compañía** (solo System Manager). Se puede correr varias veces sin
   duplicar nada. Si falta una cuenta, el mensaje lista todas las que hay que elegir.

### Qué deja configurado

| Área | Qué hace |
|---|---|
| **Compañía** | Cuentas por defecto (cobrar, pagar, ingreso, redondeo, banco); compañía predeterminada |
| **Redondeo** | Desactiva el redondeo al peso (el CFDI necesita centavos) |
| **Formas de pago** | Cash → Caja; Wire Transfer, Cheque, Bank Draft → Banco; Credit Card, Debit Card, AMEX → Tarjetas por depositar |
| **Impuestos** | Marca como predeterminada la plantilla de impuestos de venta de la compañía |
| **Clientes** | Grupos *Particular* (predeterminado), *Agencia*, *Aseguradora*; territorio *Mexico*; lista de precios *Standard Selling* |
| **Centro de costo y almacén** | Centro de costo *Taller* y *Almacén Taller* (predeterminado) |
| **Artículos** | Grupos Servicios Taller, Materiales Taller, Consumibles Taller y Estéticas, con el catálogo básico |
| **Actividades** | Un tipo de actividad `Taller - <paso>` por paso, con su costo por hora |
| **Proyectos** | Permite horas encimadas por empleado y usuario |

### Catálogo básico de artículos

Precios de referencia sin IVA; ajústalos en la lista de precios.

| Código | Artículo | Unidad | Precio |
|---|---|---|---|
| MO-HOJ | Mano de obra hojalatería | Hora | 450 |
| MO-PREP | Mano de obra preparación | Hora | 350 |
| MO-PINT | Mano de obra pintura | Hora | 450 |
| MO-ARM | Mano de obra armado | Hora | 350 |
| SRV-PUL | Pulido y abrillantado | Unidad | 800 |
| SRV-LAV | Lavado y detallado | Unidad | 250 |
| SRV-REC | Recolección / grúa | Unidad | 600 |
| DEDUCIBLE | Deducible de seguro | Unidad | — |
| ESTETICA | Estética | Unidad | — |
| MAT-PRIMER / MAT-BASE / MAT-BARNIZ / MAT-MASILLA | Primer, pintura base, barniz, masilla (inventariables) | Litro / pieza | 380 / 950 / 720 / 180 |
| VAL-REF / VAL-MATP / VAL-MATR / VAL-OTRO | Partidas de la valuación (precio de la valuación) | Pieza | — |
| CONS-LIJA / CONS-CINTA / CONS-THINNER | Consumibles (no se venden) | Pieza / litro | — |

## Preparar la conciliación bancaria

Una sola vez, para poder cargar los [estados de cuenta](12-depositos-y-conciliacion.md#conciliación-bancaria):

1. Crea la **Cuenta bancaria** (*Bank Account*) del taller: marcada como cuenta de la compañía
   (*Is Company Account*), ligada a la cuenta contable del banco (*Company Account*) y con su
   número de cuenta (*Bank Account No*). La cuenta contable debe ser la misma **Banco** de
   *Configuración Taller*; si no, los cobros y depósitos no se encuentran al cruzar.
2. Si la terminal cobra comisión, elige en *Configuración Taller* las cuentas de **Comisiones
   bancarias** e **IVA acreditable**.
3. Asigna el rol **Accounts User** a quien concilia, además de Facturista o Jefe de Taller.

Por ahora solo se leen estados de cuenta de **BBVA** en PDF.

## Usuarios, roles y empleados

1. Crea el **usuario** y asígnale sus roles (ver [roles](01-introduccion.md#roles)).
2. A quien crea cobros, registra depósitos o concilia (Cajero, Facturista, Jefe de Taller)
   asígnale también **Accounts User** de ERPNext.
3. Crea el **Empleado** y en *User ID* pon su usuario. Así las horas de los pasos se registran
   a su nombre.

### Permisos por documento

| Documento | Crear / editar | Enviar | Cancelar / modificar | Consultar |
|---|---|---|---|---|
| Orden Taller | Asesor, Jefe | Facturista, Jefe | Jefe | Todos los roles del taller |
| Inventario | Chofer, Asesor, Jefe | Chofer, Asesor, Jefe | Jefe | Todos |
| Valuación | Asesor, Jefe | Asesor, Jefe | Jefe | Todos |
| Vehículo Taller | Asesor, Jefe | — | — | Todos |
| Depósito bancario | Cajero, Facturista, Jefe | Cajero, Facturista, Jefe | Facturista, Jefe | — |
| Estado de cuenta bancario | Facturista, Jefe | — | — | — |
| Reglas, Estatus, Zonas | Jefe | — | — | Todos |
| Sección Costeo de la orden | — | — | — | Jefe, Facturista, System Manager |

La tabla muestra lo que da cada rol del taller. **Accounts User** agrega permisos propios: también
puede cancelar depósitos y crear o borrar estados de cuenta, así que asígnalo solo a quien lo
necesite.

Los operarios (hojalatero, pintor, etc.) pueden leer y escribir la orden para mover sus pasos.

## Catálogos del taller

| Catálogo | Para qué |
|---|---|
| **Estatus Orden Taller** | Estatus con color. Los de sistema (Activo, Inactivo, Cancelado, Terminado) no se borran; se pueden agregar otros |
| **Regla Transición Taller** | Condiciones del flujo. Ver [capítulo 9](09-reglas-de-transicion.md) |
| **Zona de Carrocería** | Las 19 zonas del diagrama del inventario (número, zona, lado) |
| **Forma de pago** → *Grupo en el reporte de cobranza* | Cómo suma en el reporte de cobranza. Asígnalo a cada forma de pago nueva |
| **Activity Type** `Taller - <paso>` | Costo por hora de cada paso |

## Cambiar los pasos del flujo

Los pasos, su orden y los responsables los define el sistema y se cambian con ayuda del
equipo técnico (ver el [README del repositorio](../README.md)). Las **reglas** y las
**condiciones** de las transiciones, en cambio, sí se editan desde el Desk y se conservan al
regenerar el flujo.

## Borrar los datos de prueba

**Configuración Taller → Datos de prueba → Borrar datos de prueba del taller** (también desde
el inicio del taller; solo System Manager).

```mermaid
flowchart LR
    A[Botón Borrar datos de prueba] --> B[Muestra cuántos documentos<br/>se borrarían]
    B --> C[Escribir BORRAR]
    C --> D[Corre en segundo plano]
    D --> E[Aviso al terminar;<br/>resumen en Último borrado]
```

- **Borra**: todas las órdenes y lo que cuelga de ellas (pagos, facturas, órdenes de venta y
  cotizaciones de la orden, salidas de material y horas de su proyecto, valuaciones,
  inventarios, vehículos, proyectos y sus fotos). Lo enviado se cancela y se eliminan sus
  asientos. Con la casilla, también los clientes que solo usan órdenes del taller.
- **Conserva**: artículos, cuentas, usuarios, roles, estatus, reglas y la configuración.

> ⚠ **No se puede deshacer.** Saca un respaldo antes. Úsalo solo para limpiar pruebas antes
> de arrancar en producción.

[← 15. Reportes](15-reportes.md) · [17. Mensajes frecuentes →](17-mensajes-frecuentes.md)
