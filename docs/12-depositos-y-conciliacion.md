# 12. Depósitos bancarios y conciliación

[← Índice](README.md)

No todo el dinero llega directo al banco. Este capítulo explica cómo pasar los cobros con
tarjeta y en efectivo al banco y cómo conciliarlos.

## Cómo llega cada cobro al banco

```mermaid
flowchart LR
    subgraph Cobros
        T[Transferencia / cheque]
        TJ[Tarjeta]
        EF[Efectivo]
    end
    T -->|directo| BAN[(Banco)]
    TJ --> PUE[(Tarjetas por depositar)]
    EF --> CAJ[(Caja)]
    PUE -->|Depósito bancario<br/>tipo Tarjetas<br/>neto de comisión| BAN
    CAJ -->|Depósito bancario<br/>tipo Efectivo| BAN
    BAN --> CON[Conciliación bancaria<br/>contra el estado de cuenta]
```

| Cobro | Entra a | Llega al banco con |
|---|---|---|
| Transferencia, cheque | Banco | El mismo pago; se concilia directo |
| Tarjeta | Tarjetas por depositar | Un **Depósito bancario** tipo *Tarjetas*: la terminal deposita varios cobros juntos y sin la comisión |
| Efectivo | Caja | Un **Depósito bancario** tipo *Efectivo* al llevarlo al banco |

## Registrar un depósito bancario

Lo hacen el **Cajero**, el **Facturista** o el **Jefe de Taller**: **Taller → Depósito bancario →
+ Nuevo**. El usuario necesita además el rol **Accounts User** de ERPNext, el mismo que se usa
para crear cobros.

1. **Tipo**: *Tarjetas* (liquidación de la terminal) o *Efectivo*.
2. **Fecha del depósito**: la del movimiento en el estado de cuenta.
3. **Referencia del banco**: folio o lote de la terminal, como aparece en el estado de cuenta.
4. Las cuentas se proponen solas (origen, banco, comisiones, IVA acreditable) según
   *Configuración Taller*.
5. Botón **Traer cobros pendientes**: muestra los cobros que entraron a la cuenta de origen
   hasta la fecha y aún no están en un depósito. Selecciona los que incluye el depósito
   (sin selección se agregan todos) y **Agregar seleccionados**.
6. **Monto depositado**: lo que llegó al banco según el estado de cuenta.
7. El sistema calcula la **comisión** (total de cobros − depositado). Si la comisión incluye
   IVA, marca **La comisión incluye IVA** para separar el IVA acreditable.
8. **Enviar**.

Validaciones:

- cada cobro debe estar enviado, haber entrado a la cuenta de origen, ser de fecha anterior o
  igual al depósito y no estar en otro depósito;
- el monto depositado no puede ser mayor que el total de los cobros;
- en **Efectivo** el depositado debe ser **igual** al total (sin comisión).

### Asiento que genera

Al enviarlo se crea un asiento contable (*Journal Entry*, tipo Bank Entry):

| Cuenta | Cargo | Abono |
|---|---|---|
| Banco | Monto depositado | |
| Comisiones bancarias | Comisión sin IVA | |
| IVA acreditable | IVA de la comisión | |
| Tarjetas por depositar / Caja | | Total de los cobros |

*Ejemplo*: cobros con tarjeta por $10,000, depositados $9,652. Comisión $348, que incluye IVA
16 %: comisión neta $300 e IVA $48.

A cada cobro incluido le pone la **fecha de depósito** y el **depósito** que lo incluye.

**Cancelar** el depósito deshace todo (cancela el asiento y limpia los cobros), salvo que el
asiento ya esté conciliado: primero hay que deshacer la conciliación. Corresponde al Facturista
o al Jefe de Taller: el rol Cajero no da permiso de cancelar depósitos (aunque Accounts User sí
lo da).

## Conciliación bancaria

Conciliar es comprobar que cada movimiento del banco corresponde a un cobro, depósito o pago
registrado. Se hace cada mes: subes el **PDF del estado de cuenta de BBVA**, el sistema cruza
lo que puede y tú resuelves lo pendiente.

```mermaid
flowchart LR
    A[1. Registrar cobros<br/>y depósitos del mes] --> B[2. Subir el PDF<br/>de BBVA]
    B --> C[3. Crear movimientos<br/>y conciliar]
    C --> D[4. Resolver<br/>pendientes]
    D --> E[5. Reporte de<br/>conciliación]
    D -->|Registré algo después| F[Volver a cruzar]
    F --> D
```

**Quién puede**: Facturista o Jefe de Taller, con el rol **Accounts User** además del suyo. El
Cajero registra depósitos, pero no carga estados de cuenta. La cuenta bancaria se da de alta una
sola vez (ver [Configuración](16-configuracion.md#preparar-la-conciliación-bancaria)).

### Cargar el estado de cuenta

1. Registra primero los **depósitos bancarios** de tarjetas y efectivo. Si faltan, no hay con qué
   cruzar esos abonos.
2. **Taller → Estado de cuenta bancario → + Nuevo**.
3. Elige la **Cuenta bancaria** y adjunta el **PDF original** descargado de BBVA (no una foto ni
   un escaneo).
4. **Guarda**. El sistema lee los movimientos y los comprueba contra los totales y saldos del
   propio estado de cuenta; si no cuadran, rechaza el archivo.
5. Revisa la columna **Tipo** de cada movimiento (Tarjetas, Efectivo, Transferencia, Cheque,
   Comisión bancaria, Otro cargo, Otro abono). Decide contra qué se cruza: corrígela **antes** del
   paso siguiente.
6. Botón **Crear movimientos y conciliar**: crea un movimiento bancario (*Bank Transaction*) por
   renglón y corre el cruce automático. Al terminar muestra cuántos quedaron conciliados, con
   sugerencia y sin conciliar.

Solo se carga un estado de cuenta por cuenta y periodo. Una vez creados los movimientos ya no se
puede cambiar el archivo.

### Con qué se cruza cada movimiento

| Movimiento del banco | Se cruza con |
|---|---|
| Liquidación de la terminal (GETNET…) | Depósito bancario de **Tarjetas** con ese monto neto, con 7 días de diferencia o menos |
| Depósito en efectivo | Depósito bancario de **Efectivo** (mismo margen de 7 días), o un cobro que entró directo a Banco |
| SPEI, depósito de tercero, cheque | Cobro que entró a Banco; o varios cobros del mismo cliente que suman el abono |
| Cargo | Pago o asiento que salió de Banco |

El sistema compara el importe, las fechas, el tipo, la O.S. o la referencia que trae el banco y
el nombre del ordenante. Solo concilia por su cuenta cuando hay **un candidato claro**. Cuando
son **varios cobros en un solo abono**, siempre queda como sugerencia para que la revises.

> 💡 Pide a los clientes que escriban el número de orden en su transferencia: con `OS 420` el
> sistema reconoce la orden `OT-2026-00420`.

### Estados de un movimiento

| Estado | Color | Qué significa | Qué hacer |
|---|---|---|---|
| **Conciliado** | Verde | Ligado por completo con su documento | Nada |
| **Parcial** | Azul | Solo una parte del monto está ligada | Conciliar el resto |
| **Con sugerencia** | Naranja | Hay posibles coincidencias, o una orden con saldo a la que podría corresponder | Revisar y elegir |
| **Sin conciliar** | Rojo | No se encontró nada parecido | Registrar lo que falta |

En el resumen del estado de cuenta, los *Parcial* se cuentan dentro de **Con sugerencia**.

### Resolver un pendiente

Abre el renglón y presiona **Conciliar este movimiento** (o **Conciliar** en el
[reporte](15-reportes.md#conciliación-bancaria)).

```mermaid
flowchart TD
    P{¿Qué es el<br/>movimiento?}
    P -->|Un cobro ya registrado| A[Elegirlo en <b>Conciliar con</b>]
    P -->|Pago de una orden<br/>que nadie capturó| B[<b>Crear cobro de</b> la orden]
    P -->|Liquidación de<br/>la terminal| C[Registrar el Depósito bancario<br/>de Tarjetas] --> V[<b>Volver a cruzar</b>]
    P -->|Comisión u otro cargo<br/>sin documento| D[Registrarlo en<br/>Conciliación bancaria]
```

- **Crear cobro de…** crea y envía el pago de la orden con la fecha, la referencia y el monto del
  banco, ya conciliado. Si el abono es mayor que el saldo, cobra solo el saldo y el resto queda
  por conciliar. Si la orden no aparece en la lista, usa **Crear cobro de otra orden…**.
- En Aseguradora, marca **Es el deducible (aseguradora)** si quien pagó fue el asegurado.
- Si registras un cobro o depósito después, regresa al estado de cuenta y presiona **Volver a
  cruzar**. No duplica movimientos.

> ⚠ Antes de crear un cobro, confirma que no esté ya registrado con otro monto o fecha: lo
> duplicarías.

### Herramienta estándar de ERPNext

**Conciliación bancaria** (*Bank Reconciliation Tool*), en el menú del taller, sirve para las
comisiones y otros cargos sin documento y para **deshacer** una conciliación. Lo que se concilia
o deshace ahí también se refleja en el estado de cuenta.

### Qué cambia al conciliar

- Un pago directo al banco toma la fecha de conciliación como su **fecha de depósito**, salvo que
  se haya capturado a mano. Si se deshace la conciliación, se quita.
- Un depósito bancario muestra **Conciliado el** (indicador verde); si no, **Sin conciliar**
  (naranja).

### Borrar un estado de cuenta

Solo se puede si ninguno de sus movimientos está conciliado: deshaz primero esas conciliaciones.
Al borrarlo se cancelan los movimientos bancarios que creó.

[← 11. Cobros](11-cobros.md) · [13. CFDI →](13-cfdi.md)
