# 6. Inventario de la unidad

[← Índice](README.md)

El **Inventario** es la hoja de recepción del vehículo capturada en el sistema: datos del
vehículo, kilometraje, accesorios, daños de carrocería, fotos y firmas. Es la evidencia de
cómo llegó la unidad.

> **Sin hoja firmada y sin fotos no se mueve la unidad.** La orden no puede completar ni
> anular Recolección o Recepción si el inventario no está **enviado**.

## Cuándo y quién lo levanta

Toda orden tiene **un** inventario, que se crea solo al guardar la orden.

| La orden… | Se levanta en | Lo levanta |
|---|---|---|
| Requiere recolección | **Recolección** (en la agencia o con el cliente) | Chofer |
| No requiere recolección | **Recepción** (en el taller) | Asesor de Servicio |

Si cambias *Requiere recolección* en la orden mientras el inventario sigue en borrador, el
momento del inventario cambia solo.

```mermaid
flowchart TD
    O[Orden guardada] --> I[Inventario creado<br/>borrador, accesorios precargados]
    I --> Q{¿Requiere<br/>recolección?}
    Q -->|Sí| R[Chofer lo llena en sitio<br/>momento: Recolección]
    Q -->|No| P[Asesor lo llena en el taller<br/>momento: Recepción]
    R --> E[Enviar: se exigen firmas y fotos]
    P --> E
    E --> L[Recolección / Recepción<br/>se pueden completar]
    R -.-> LL[Al llegar al taller: el asesor llena<br/>Recepción en taller, aunque ya esté enviado]
```

Ábrelo desde la orden: **Ver → Inventario** (o **Taller → Inventario**).

## Secciones

| Sección | Qué se captura |
|---|---|
| **General** | Orden, momento (Recolección/Recepción), servicio solicitado, **folio de la hoja** en papel, fecha y hora, tipo de cliente |
| **Cliente y contacto** | Vienen de la orden: cliente o agencia, teléfono, correo, aseguradora, dirección de recolección, siniestro; teléfono del contacto |
| **Quién levanta el inventario** | Empleado (chofer o asesor) y tipo de traslado: *Rodando* o *Grúa* |
| **Vehículo** | Vehículo registrado (llena los campos vacíos), marca, modelo, año, color, **placas**, **VIN**, número de motor, transmisión |
| **Kilometraje, combustible y tablero** | Kilometraje, nivel de combustible, si enciende, testigos encendidos (check engine, ABS, bolsa de aire, aceite, batería, otro) |
| **Accesorios, documentos y llaves** | Lista precargada; marca cada uno *Sí*, *No* o *N/A* con observaciones |
| **Carrocería y cristales** | Un renglón por daño (ver abajo) |
| **Evidencia fotográfica** | Fotos por ángulo, con visor |
| **Observaciones** | Ruidos, fugas, olores, fallas reportadas |
| **Firmas y conformidad** | Quien entrega (y asesor de la agencia), su firma; **orden de la agencia**; firma de quien recibe por el taller |
| **Recepción en taller** | Para unidades recolectadas: quién la recibió, fecha y hora de llegada, firma |

El **folio de la hoja** no se puede repetir entre inventarios.

### Accesorios y documentos precargados

- **Accesorios**: llanta de refacción, gato, llave de cruz, birlo de seguridad, triángulos,
  extintor, cables pasacorriente, tapetes, radio/pantalla, antena, encendedor, espejos
  laterales, espejo interior, tapones de rines, tapón de gasolina, limpiaparabrisas,
  emblemas, cubrecarga, portaplacas/placas, objetos personales.
- **Documentos y llaves**: tarjeta de circulación, póliza de seguro, orden de admisión o
  valuación de la aseguradora, manual del propietario, llave principal, llave de repuesto,
  control de alarma, tag de peaje.

### Daños de carrocería

Un renglón por cada daño (una zona sin daños no lleva renglón). **Cada daño necesita su foto.**

| Campo | Valores |
|---|---|
| Zona | Una de las 19 zonas del diagrama de la hoja |
| Código | **R** rayón · **G** golpe/abolladura · **E** estrellado · **Q** quebrado · **F** faltante · **P** pintura dañada · **X** óxido |
| Tamaño (cm) | Opcional |
| Foto | Obligatoria al enviar |
| Motivo del servicio | Marca si es el daño que se va a reparar |

Zonas: 1 Defensa delantera · 2 Cofre · 3 Parrilla/faros · 4 Salpicadera del. izq. ·
5 Puerta del. izq. · 6 Puerta tras. izq. · 7 Costado tras. izq. · 8 Salpicadera del. der. ·
9 Puerta del. der. · 10 Puerta tras. der. · 11 Costado tras. der. · 12 Toldo ·
13 Cajuela/puerta trasera · 14 Defensa trasera/calaveras · 15 Parabrisas · 16 Medallón ·
17 Cristales laterales · 18 Rines y llantas · 19 Interiores.

### Fotos obligatorias

Al enviar se exige **una foto de cada ángulo**:

1. Frente completo
2. Trasera completa
3. Costado izquierdo
4. Costado derecho
5. Esquinas en diagonal
6. Tablero encendido
7. VIN
8. Placas
9. Interior
10. Cajuela con refacción y herramienta

El formulario avisa en naranja qué fotos faltan. Las fotos grandes se optimizan solas y se
crea una miniatura. Todas las fotos y firmas quedan **privadas**.

## Enviar el inventario

Al **Enviar** se revisa que haya:

- firma de quien **entrega** la unidad;
- firma de quien la **recibe** (taller);
- foto de cada ángulo obligatorio;
- foto de cada daño.

Si falta algo, el mensaje lista todo lo que falta.

Al enviarlo:

- el número de motor y la transmisión pasan al **Vehículo** si allá están vacíos;
- si se levantó en Recepción, el **kilometraje** y la **fecha de ingreso** pasan a la orden;
- la orden muestra el vehículo y las placas del inventario.

### Lo que se puede capturar con el inventario ya enviado

- **Orden de la agencia** (se pide antes de pasar a Carrocería en órdenes de Agencia).
- **Recepción en taller**: cuando llega una unidad recolectada, el asesor captura quién la
  recibió, la fecha y hora de llegada (pasa a *Fecha de ingreso* de la orden) y su firma.

### Corregir un inventario enviado

El Jefe de Taller lo **cancela** y lo **modifica** (*Amend*). La orden apunta solo al nuevo.
Solo puede haber un inventario vigente por orden.

[← 5. Mecánica y Ambos](05-flujo-mecanica.md) · [7. Valuación →](07-valuacion.md)
