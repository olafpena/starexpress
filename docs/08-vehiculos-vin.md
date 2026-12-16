# 8. Vehículos y VIN

[← Índice](README.md)

## Vehículo Taller

Catálogo de vehículos: placas, VIN, propietario, marca, modelo, año, color, versión,
carrocería, país de fabricación, número de motor y transmisión.

- Se elige o se crea desde el [inventario](06-inventario.md); la orden toma de ahí el
  vehículo y las placas.
- Al aprobar una valuación sin vehículo registrado, el sistema busca uno con el mismo VIN o
  placas, y si no existe lo crea (en Particular con el cliente como propietario).
- En **Agencia** el cliente de la orden es la agencia; el **dueño** del vehículo queda en el
  campo *Propietario* del vehículo.

## Validación del VIN

En **Vehículo Taller**, **Inventario** y **Valuación** el VIN se revisa al capturarlo.

```mermaid
flowchart TD
    A[Se captura el VIN] --> B[Se normaliza:<br/>mayúsculas, sin espacios ni guiones]
    B --> C{¿17 caracteres<br/>sin I, O ni Q?}
    C -->|No| X[❌ Bloquea]
    C -->|Sí| D{¿Dígito verificador<br/>posición 9 correcto?}
    D -->|Sí| P[Prellenado de datos]
    D -->|No| E{¿Empieza con 1-5?<br/>Norteamérica, México = 3}
    E -->|Sí| X
    E -->|No| W[⚠ Solo advierte]
    W --> P
    P --> M{¿La marca capturada<br/>coincide con la del VIN?}
    M -->|No| W2[⚠ Advierte]
```

- En VINs de **Norteamérica** (empiezan con 1 a 5; México es 3) el dígito verificador es
  obligatorio: si no cuadra es un error de captura y **se bloquea**.
- En otros orígenes (Europa, Asia, Sudamérica) muchos fabricantes no lo usan: **solo se advierte**.
- El VIN que viene de **Audatex** nunca bloquea, solo advierte.
- Solo se valida cuando el VIN es nuevo o cambia: los registros existentes no se bloquean.

## Prellenado

Con un VIN válido el sistema decodifica (sin internet, con la base vPIC de la NHTSA):

- **marca** (en mayúsculas), **modelo** y **año**;
- en el Vehículo además **versión**, **carrocería** y **país de fabricación**.

Solo llena campos **vacíos**: nunca sobreescribe lo capturado. Al llenarse aparece un aviso
verde con los datos tomados del VIN.

[← 7. Valuación](07-valuacion.md) · [9. Reglas de transición →](09-reglas-de-transicion.md)
