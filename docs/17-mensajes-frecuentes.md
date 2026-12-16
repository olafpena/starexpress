# 17. Mensajes frecuentes y cómo resolverlos

[← Índice](README.md)

## Orden y flujo

| Mensaje | Qué hacer |
|---|---|
| *Elige el tipo de flujo y guarda la orden para que aparezca el flujo…* | Elige el **Tipo de cliente** y guarda |
| *El tipo de orden solo se puede cambiar mientras la orden está en Nueva.* | Ya arrancó el flujo. El Jefe de Taller puede cancelar y reactivar la orden (vuelve a Nueva), o crear una orden nueva |
| *Envía el inventario de la unidad (firmas y fotos) antes de salir de Recolección / Recepción.* | Abre **Ver → Inventario**, completa firmas y fotos y **envíalo** |
| *No se puede pasar de X a Y* + lista de mensajes | Una o varias [reglas](09-reglas-de-transicion.md) no se cumplen; resuelve cada punto de la lista |
| *Carga y envía (aprueba) la valuación de la orden antes de completar la recepción.* | **Crear → Valuación**, llénala y envíala |
| *Registra en el inventario las placas o el VIN…* | Captura placas o VIN en el inventario |
| *No se puede pasar a Carrocería sin número de siniestro y autorización de la aseguradora.* | Llena *Número de siniestro* y marca *Autorizado por la aseguradora* (se llenan solos si la valuación de Audatex está *Autorizado*) |
| *Captura en el inventario el número de orden de la agencia…* | Inventario → *Orden de la agencia* (se puede con el inventario enviado) |
| *El cliente debe aprobar el presupuesto antes de pasar a Carrocería.* | Crea y **envía** la orden de venta |
| *Marca el checklist de calidad como aprobado, o envía la unidad a retrabajo.* | Marca *Checklist de calidad aprobado* o usa **Retrabajo a …** |
| *Indica quién recibió la unidad y la fecha de entrega.* | Llena *Recibido por* y *Fecha de entrega* en *Calidad y entrega* |
| *El cliente aún tiene saldo pendiente.* / *El deducible no se ha cobrado por completo.* | Registra el cobro (ver [Cobros](11-cobros.md)) |
| *Envía la(s) factura(s) de venta de la orden antes de cerrarla.* | Envía todas las facturas de la orden |
| *La orden tiene una factura sin CFDI vigente…* (aviso) | No bloquea: la orden se cierra. Abre la factura y tímbrala con **CFDI → Timbrar** (ver [CFDI](13-cfdi.md)) |
| *Las horas del paso X no pueden ser negativas.* | Corrige *Hrs est.* o *Hrs reales* en la tabla de pasos |
| *No se pudo registrar la mano de obra de X; revisa el Error Log.* | El paso avanzó. Pide al administrador revisar el Error Log (p. ej. empleado sin usuario o tipo de actividad faltante) |

## Inventario

| Mensaje | Qué hacer |
|---|---|
| *Sin hoja firmada y sin fotos no se mueve la unidad. Falta …* | Completa lo que lista: firma de quien entrega, de quien recibe, fotos por ángulo, foto de cada daño |
| *La orden X ya tiene el inventario Y.* | Solo hay un inventario por orden; usa el existente |
| *El folio de hoja X ya está en el inventario Y.* | Revisa el folio de la hoja en papel |

## Valuación

| Mensaje | Qué hacer |
|---|---|
| *La valuación es parte del flujo de Hojalatería y Pintura; la orden es de Mecánica.* | Las órdenes de Mecánica no llevan valuación |
| *La orden X ya tiene la valuación Y. Cancélala para cargar otra.* | El Jefe de Taller cancela la anterior y la modifica |
| *Las partidas suman X y el PDF de Audatex Y (diferencia Z)…* | Corrige las partidas hasta que la diferencia sea de $1 o menos |
| *No se pudo leer el PDF. ¿Es el Reporte Completo de Audatex?* | Descarga de Audatex el **Reporte Completo** y adjúntalo de nuevo |
| *Los conceptos que vienen de la valuación no se pueden cambiar ni quitar…* | Agrega los extras en renglones nuevos; para cambiar lo autorizado, corrige la valuación |
| *La orden ya tiene orden de venta; sus conceptos no se cambiaron.* | Agrega las diferencias en la orden de venta con **Actualizar artículos** |

## VIN

| Mensaje | Qué hacer |
|---|---|
| *El VIN debe tener 17 caracteres* / *solo admite letras y números, sin I, O ni Q.* | Revisa la captura (la O suele ser 0 y la I suele ser 1) |
| *Dígito verificador X, debería ser Y.* | En VIN de Norteamérica es un error de captura: revisa carácter por carácter |
| *La marca capturada es X, pero el VIN corresponde a Y.* | Aviso: confirma la marca |

## Ventas y cobros

| Mensaje | Qué hacer |
|---|---|
| *Agrega al menos un concepto a la orden.* | Captura conceptos o aprueba la valuación |
| *Captura Cliente / Aseguradora en la orden.* | Llena quien paga |
| *Envía la orden de venta X antes de facturar.* | Envía la orden de venta |
| *Envía primero la orden de venta para registrar el pago.* | Los anticipos van contra una orden de venta enviada |
| *Los montos suman X y el saldo de Y es Z.* | En cobro dividido, la suma no puede pasar del saldo |
| *La forma de pago X no tiene cuenta para la compañía Y.* | El administrador asigna la cuenta en la forma de pago (o corre *Configurar compañía*) |
| *La fecha de depósito no puede ser anterior a la del pago.* | Corrige la fecha |
| *Elige al menos dos órdenes para facturarlas juntas.* / *Las órdenes deben ser del mismo cliente.* | Revisa la selección en la lista |
| *La orden de venta de X tiene descuento (deducible): factúrala sola.* | Usa **Crear → Factura** en esa orden |

## Depósitos

| Mensaje | Qué hacer |
|---|---|
| *Agrega los cobros que incluye el depósito…* | Botón **Traer cobros pendientes** |
| *El monto depositado es mayor que el total de los cobros…* | Faltan cobros en el depósito |
| *En efectivo el monto depositado debe ser igual al total de los cobros.* | Ajusta los cobros incluidos o el monto |
| *Elige la cuenta de Comisiones bancarias…* | Elige la cuenta o configúrala en Configuración Taller |
| *El asiento X ya está conciliado con el banco: deshaz primero la conciliación.* | Deshaz la conciliación en *Conciliación bancaria* y luego cancela el depósito |

## Estado de cuenta y conciliación

| Mensaje o situación | Qué hacer |
|---|---|
| *El archivo no es un PDF…* / *El archivo no parece un estado de cuenta de BBVA.* | Descarga el PDF original desde BBVA y adjúntalo de nuevo |
| *No se encontró el periodo…* | El archivo no es el estado de cuenta, o es un escaneo. Usa el PDF original |
| *El estado de cuenta no cuadra…* | El PDF puede estar incompleto: descárgalo otra vez. Si el original sigue sin cuadrar, avisa al administrador |
| *La cuenta bancaria X no tiene cuenta contable…* | El administrador llena *Company Account* en la cuenta bancaria |
| *El estado de cuenta es de la cuenta X y la cuenta bancaria Y tiene el número Z.* | Elegiste otra cuenta bancaria, o su número está mal capturado |
| *El estado de cuenta de ese periodo ya está cargado: X.* | Abre el que ya existe |
| *Ya se crearon los movimientos bancarios de este estado de cuenta…* | El archivo ya no se puede cambiar; para otro periodo crea otro estado de cuenta |
| *Hay movimientos ya conciliados (X). Deshaz su conciliación antes de borrar.* | Deshazla en *Conciliación bancaria* y luego borra |
| *Es una liquidación de la terminal: regístrala con un Depósito Bancario de tarjetas.* | Registra el depósito y presiona **Volver a cruzar** |
| *El saldo de X es Y; no se puede cobrar Z.* | La orden no tiene saldo suficiente: revisa si el cobro ya está registrado o si es de otra orden |
| *No hay cobros, depósitos ni órdenes que coincidan…* | Registra el cobro o depósito que falta y vuelve a cruzar; si es una comisión o cargo, usa *Conciliación bancaria* |
| Los pagos de la terminal quedan sin conciliar | Falta el depósito de Tarjetas, su monto no es el que llegó al banco, o hay más de 7 días de diferencia |
| Sin permiso para crear movimientos, cobros o depósitos | Al usuario le falta el rol **Accounts User**; lo asigna el administrador |

## Configuración

| Mensaje | Qué hacer |
|---|---|
| *Faltan cuentas: Elige las cuentas de la compañía…* | Elige en Configuración Taller cada cuenta listada |
| *Estas cuentas no son de la compañía…* | Elige cuentas de la compañía correcta |

[← 16. Configuración](16-configuracion.md) · [Índice](README.md)
