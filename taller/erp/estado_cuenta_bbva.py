"""
Lectura del estado de cuenta PDF de BBVA México (Maestra PYME y cuentas de cheques con el
mismo formato) para la conciliación bancaria (taller/erp/conciliacion.py).

`leer_estado_de_cuenta(contenido)` regresa el encabezado (cuenta, CLABE, periodo, saldos y
totales) y los movimientos de "Detalle de Movimientos Realizados":

    fecha, fecha_liquidacion, codigo, descripcion (renglón 1), detalle (renglones siguientes),
    referencia (lo que sigue a "Ref."), cargo, abono, saldo (si el renglón lo trae),
    contraparte (ordenante de un SPEI), concepto, tipo y numero_os

Cada movimiento se acomoda en Cargos o Abonos por la columna en la que está su importe
(posición x contra los encabezados de esa página), no por el código. Al final se comprueba
que la suma y la cuenta de cargos y abonos coincidan con "Total de Movimientos" y que
saldo inicial + abonos - cargos = saldo final; si no, se rechaza el archivo, para no
conciliar contra un estado de cuenta mal leído.

No depende de Frappe (solo de pdfplumber, que viene con Frappe v16) para poder probarse
suelto: python -m taller.erp.estado_cuenta_bbva estado.pdf
"""

import io
import re
from datetime import date
from decimal import Decimal

MESES = {"ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6,
         "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DIC": 12}

# Tipo de movimiento: cómo llegó el dinero (o a dónde fue). Lo usa el cruce automático.
TIPO_TARJETAS = "Tarjetas"            # liquidación de la terminal (GETNET, etc.)
TIPO_EFECTIVO = "Efectivo"            # depósito en ventanilla o practicaja
TIPO_TRANSFERENCIA = "Transferencia"  # SPEI, depósito de tercero, pago de cuenta de tercero
TIPO_CHEQUE = "Cheque"                # depósito de cheque
TIPO_COMISION = "Comisión bancaria"   # comisiones e IVA de comisiones
TIPO_CARGO = "Otro cargo"             # cheques pagados, domiciliaciones, traspasos
TIPO_OTRO_ABONO = "Otro abono"
TIPOS = [TIPO_TARJETAS, TIPO_EFECTIVO, TIPO_TRANSFERENCIA, TIPO_CHEQUE, TIPO_COMISION, TIPO_CARGO,
         TIPO_OTRO_ABONO]

# Adquirentes cuyas liquidaciones son ventas con tarjeta (se cruzan con Deposito Bancario)
ADQUIRENTES = ("GETNET", "ADQUIRENCIA", "BILLPOCKET", "CLIP ", "PAYCLIP", "NETPAY", "EVO PAYMENTS",
               "BANORTE ADQ", "PROSA", "MIT ")
CODIGOS_EFECTIVO = {"AA7", "C02", "AA1", "A06"}
CODIGOS_CHEQUE = {"M97", "AB4"}
CODIGOS_OTRO_ABONO = {"Y45"}  # compensación por retraso, intereses
CODIGOS_COMISION = {"C47", "C48", "S39", "S40", "G30", "G31"}

RE_FECHA = re.compile(r"^(\d{2})/([A-Z]{3})$")
RE_IMPORTE = re.compile(r"^-?\d{1,3}(,\d{3})*\.\d{2}$")
RE_CODIGO = re.compile(r"^[A-Z0-9]{3}$")
# O.S. 420, OS482 (pegado a otro número), 0S 936 (cero en lugar de O), O/S-466, ORDEN 1234
RE_OS = re.compile(r"(?:(?<![A-Z0-9])0S|(?<![A-Z])O\.?\s?S|(?<![A-Z])O/S|\bORDEN)\.?\s*[-#:]?\s*(\d{2,6})\b")


class ErrorEstadoDeCuenta(ValueError):
    pass


def importe(texto):
    return Decimal(texto.replace(",", ""))


def _renglones(pagina, tolerancia=2.5):
    """Palabras de la página agrupadas por renglón (misma altura), de izquierda a derecha."""
    palabras = sorted(pagina.extract_words(x_tolerance=1.5, keep_blank_chars=False),
                      key=lambda w: (w["top"], w["x0"]))
    renglones = []
    for w in palabras:
        if renglones and abs(renglones[-1]["top"] - w["top"]) <= tolerancia:
            renglones[-1]["palabras"].append(w)
        else:
            renglones.append({"top": w["top"], "palabras": [w]})
    for r in renglones:
        r["palabras"].sort(key=lambda w: w["x0"])
        r["texto"] = " ".join(w["text"] for w in r["palabras"])
    return renglones


def _columnas(renglones):
    """Borde derecho de las columnas de importes en esta página, por su encabezado."""
    columnas = {}
    for r in renglones:
        for w in r["palabras"]:
            clave = {"CARGOS": "cargo", "ABONOS": "abono", "OPERACIÓN": "saldo",
                     "LIQUIDACIÓN": "saldo_liquidacion"}.get(w["text"])
            if clave and clave not in columnas:
                columnas[clave] = w["x1"]
        if {"cargo", "abono"} <= columnas.keys():
            return columnas, r["top"]
    return None, None


def _columna_del_importe(w, columnas):
    return min(columnas, key=lambda c: abs(columnas[c] - w["x1"]))


def _anio_del_periodo(texto):
    m = re.search(r"DEL (\d{2})/(\d{2})/(\d{4}) AL (\d{2})/(\d{2})/(\d{4})", texto)
    if not m:
        raise ErrorEstadoDeCuenta("No se encontró el periodo (\"DEL dd/mm/aaaa AL dd/mm/aaaa\"). "
                                  "¿Es un estado de cuenta de BBVA?")
    d1, m1, a1, d2, m2, a2 = map(int, m.groups())
    return date(a1, m1, d1), date(a2, m2, d2)


def _fecha(texto, desde, hasta):
    m = RE_FECHA.match(texto)
    dia, mes = int(m.group(1)), MESES[m.group(2)]
    # Un periodo que cruza el año (DEL 15/12 AL 14/01): el mes decide el año
    anio = desde.year if (mes >= desde.month or desde.year == hasta.year) else hasta.year
    return date(anio, mes, dia)


def _valor(texto, etiqueta):
    m = re.search(re.escape(etiqueta) + r"\s+(?:\d+\s+)?(-?[\d,]+\.\d{2})", texto)
    return importe(m.group(1)) if m else None


def _encabezado(texto):
    desde, hasta = _anio_del_periodo(texto)
    cuenta = re.search(r"No\. de Cuenta\s+(\d+)", texto)
    clabe = re.search(r"No\. Cuenta CLABE\s+(\d{18})", texto)
    titular = re.search(r"^\s*(.+?)\s{2,}Periodo", texto, re.M)
    rfc = re.search(r"R\.F\.C\s+([A-Z&Ñ]{3,4}\d{6}[A-Z0-9]{3})", texto)
    totales = {}
    for clave, etiqueta in (("total_cargos", "TOTAL IMPORTE CARGOS"), ("total_abonos", "TOTAL IMPORTE ABONOS")):
        totales[clave] = _valor(texto, etiqueta)
    for clave, etiqueta in (("num_cargos", "TOTAL MOVIMIENTOS CARGOS"), ("num_abonos", "TOTAL MOVIMIENTOS ABONOS")):
        m = re.search(etiqueta + r"\s+(\d+)", texto)
        totales[clave] = int(m.group(1)) if m else None
    return {
        "banco": "BBVA",
        "desde": desde, "hasta": hasta,
        "numero_cuenta": cuenta.group(1) if cuenta else None,
        "clabe": clabe.group(1) if clabe else None,
        "titular": titular.group(1).strip() if titular else None,
        "rfc": rfc.group(1) if rfc else None,
        "saldo_inicial": _valor(texto, "Saldo de Liquidación Inicial") or _valor(texto, "Saldo Inicial"),
        "saldo_final": _valor(texto, "Saldo Final (+)") or _valor(texto, "Saldo Final"),
        **totales,
    }


def _es_fin(texto):
    return texto.startswith(("Total de Movimientos", "BBVA MEXICO", "Estimado Cliente"))


def _movimientos(pdf, desde, hasta):
    movimientos, actual = [], None
    terminado, x_descripcion = False, None
    for pagina in pdf.pages:
        if terminado:
            break
        renglones = _renglones(pagina)
        columnas, tope = _columnas(renglones)
        if not columnas:
            continue
        x_descripcion = x_descripcion if actual else None
        # Un movimiento puede seguir en la página siguiente (p. ej. el ordenante de un SPEI)
        ultimo_top = tope if actual else None
        for r in renglones:
            if r["top"] <= tope + 1:
                continue
            palabras, texto = r["palabras"], r["texto"]
            if texto.startswith("Total de Movimientos"):
                terminado = True
                break
            if texto.startswith("BBVA MEXICO"):  # pie de página
                break
            if _es_fin(texto):
                actual = None
                ultimo_top = None
                continue
            es_inicio = (len(palabras) >= 3 and RE_FECHA.match(palabras[0]["text"])
                         and RE_FECHA.match(palabras[1]["text"]) and RE_CODIGO.match(palabras[2]["text"]))
            if es_inicio:
                actual = {"fecha": _fecha(palabras[0]["text"], desde, hasta),
                          "fecha_liquidacion": _fecha(palabras[1]["text"], desde, hasta),
                          "codigo": palabras[2]["text"], "descripcion": [], "detalle": [],
                          "cargo": Decimal(0), "abono": Decimal(0), "saldo": None, "pagina": pagina.page_number}
                movimientos.append(actual)
                for w in palabras[3:]:
                    if RE_IMPORTE.match(w["text"]) and w["x0"] > columnas["cargo"] - 80:
                        col = _columna_del_importe(w, columnas)
                        if col in ("cargo", "abono"):
                            actual[col] = importe(w["text"])
                        elif col == "saldo":
                            actual["saldo"] = importe(w["text"])
                    else:
                        actual["descripcion"].append(w["text"])
                        x_descripcion = x_descripcion or w["x0"]
                ultimo_top = r["top"]
                continue
            # Renglón de continuación: sangrado bajo la descripción y pegado al anterior
            pegado = ultimo_top is not None and r["top"] - ultimo_top < 18
            sangria = 70 <= palabras[0]["x0"] <= 140 and palabras[0]["x0"] < (x_descripcion or 120) + 30
            if actual and pegado and sangria:
                actual["detalle"].append(texto)
                ultimo_top = r["top"]
            else:
                ultimo_top = None
                if not pegado:
                    actual = None
    return movimientos


def _completar(m):
    m["descripcion"] = " ".join(m["descripcion"]).strip()
    todo = " ".join([m["descripcion"], *m["detalle"]])
    ref = re.search(r"Ref\.\s*(\S+)", todo)
    m["referencia"] = ref.group(1) if ref else None
    m["contraparte"] = None
    m["concepto"] = None
    if m["codigo"] == "T20" and m["detalle"]:
        # SPEI: concepto y Ref. / CLABE ordenante / clave de rastreo / nombre del ordenante
        m["concepto"] = re.sub(r"\s*Ref\..*$", "", m["detalle"][0]).strip()
        if len(m["detalle"]) >= 2:
            m["cuenta_ordenante"] = m["detalle"][1].strip()
        if len(m["detalle"]) >= 3:
            m["clave_rastreo"] = m["detalle"][2].strip()
        if len(m["detalle"]) >= 4:
            m["contraparte"] = m["detalle"][-1].strip()
    elif m["detalle"]:
        m["concepto"] = re.sub(r"\s*Ref\..*$", "", m["detalle"][0]).strip()
    os_ = RE_OS.search(todo.upper())
    m["numero_os"] = os_.group(1) if os_ else None
    m["tipo"] = clasificar(m)
    m["texto"] = todo
    return m


def clasificar(m):
    todo = " ".join([m["descripcion"], *m["detalle"]]).upper()
    if m["cargo"]:
        if m["codigo"] in CODIGOS_COMISION or "COMISION" in todo or todo.startswith("IVA "):
            return TIPO_COMISION
        return TIPO_CARGO
    if m["codigo"] in CODIGOS_OTRO_ABONO:
        return TIPO_OTRO_ABONO
    if any(a in todo for a in ADQUIRENTES):
        return TIPO_TARJETAS
    if m["codigo"] in CODIGOS_EFECTIVO or "EFECTIVO" in m["descripcion"].upper():
        return TIPO_EFECTIVO
    if m["codigo"] in CODIGOS_CHEQUE or "CHEQUE" in m["descripcion"].upper():
        return TIPO_CHEQUE
    if m["codigo"] in ("T20", "W02", "N06") or "SPEI" in todo or "TERCERO" in todo or "TRASPASO" in todo:
        return TIPO_TRANSFERENCIA
    return TIPO_OTRO_ABONO


def leer_estado_de_cuenta(contenido):
    """`contenido`: bytes del PDF. Regresa {encabezado..., movimientos: [...]}; lanza
    ErrorEstadoDeCuenta si el archivo no cuadra con sus propios totales."""
    import pdfplumber

    if b"%PDF-" not in contenido[:1024]:
        raise ErrorEstadoDeCuenta("El archivo no es un PDF. Descarga el estado de cuenta en PDF desde BBVA.")
    with pdfplumber.open(io.BytesIO(contenido)) as pdf:
        texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
        if "BBVA" not in texto:
            raise ErrorEstadoDeCuenta("El archivo no parece un estado de cuenta de BBVA.")
        estado = _encabezado(texto)
        movimientos = [_completar(m) for m in _movimientos(pdf, estado["desde"], estado["hasta"])]
    # Un SPEI sin nombre del ordenante (el banco a veces lo corta) que viene de la misma
    # CLABE que una liquidación de la terminal también es de la terminal
    clabes_terminal = {m.get("cuenta_ordenante") for m in movimientos if m["tipo"] == TIPO_TARJETAS} - {None}
    for m in movimientos:
        if m["tipo"] == TIPO_TRANSFERENCIA and m.get("cuenta_ordenante") in clabes_terminal:
            m["tipo"] = TIPO_TARJETAS
    estado["movimientos"] = movimientos
    validar(estado)
    return estado


def validar(estado):
    movs = estado["movimientos"]
    cargos = [m for m in movs if m["cargo"]]
    abonos = [m for m in movs if m["abono"]]
    errores = []
    sin_importe = [m for m in movs if not m["cargo"] and not m["abono"]]
    if sin_importe:
        errores.append("{0} movimiento(s) sin importe (p. ej. {1} {2})".format(
            len(sin_importe), sin_importe[0]["fecha"], sin_importe[0]["descripcion"]))
    for clave, lista, campo in (("cargos", cargos, "cargo"), ("abonos", abonos, "abono")):
        total, num = estado.get("total_" + clave), estado.get("num_" + clave)
        suma = sum((m[campo] for m in lista), Decimal(0))
        if total is not None and suma != total:
            errores.append(f"los {clave} suman {suma:,.2f} y el banco dice {total:,.2f}")
        if num is not None and len(lista) != num:
            errores.append(f"se leyeron {len(lista)} {clave} y el banco dice {num}")
    if estado.get("saldo_inicial") is not None and estado.get("saldo_final") is not None:
        calculado = estado["saldo_inicial"] + sum((m["abono"] for m in abonos), Decimal(0)) \
            - sum((m["cargo"] for m in cargos), Decimal(0))
        if calculado != estado["saldo_final"]:
            errores.append(f"saldo inicial + abonos - cargos = {calculado:,.2f}, "
                           f"pero el saldo final es {estado['saldo_final']:,.2f}")
    # El saldo que trae cada renglón debe ser el corrido hasta ese movimiento
    saldo = estado.get("saldo_inicial")
    if saldo is not None:
        for m in movs:
            saldo += m["abono"] - m["cargo"]
            if m["saldo"] is not None and m["saldo"] != saldo:
                errores.append(f"el saldo del {m['fecha']} ({m['descripcion']}) es {m['saldo']:,.2f} "
                               f"y el calculado {saldo:,.2f}")
                break
    if errores:
        raise ErrorEstadoDeCuenta("El estado de cuenta no cuadra: " + "; ".join(errores) + ".")


if __name__ == "__main__":
    import sys

    for ruta in sys.argv[1:]:
        with open(ruta, "rb") as f:
            e = leer_estado_de_cuenta(f.read())
        print(f"{ruta}: {e['numero_cuenta']} {e['desde']}..{e['hasta']} saldo {e['saldo_inicial']:,} -> "
              f"{e['saldo_final']:,}; {e['num_abonos']} abonos {e['total_abonos']:,}, "
              f"{e['num_cargos']} cargos {e['total_cargos']:,}")
        for m in e["movimientos"]:
            print(f"  {m['fecha']} {m['codigo']} {m['tipo']:<18} {m['cargo'] or '':>12} {m['abono'] or '':>12} "
                  f"OS={m['numero_os'] or '':<5} {m['contraparte'] or ''} | {m['concepto'] or m['descripcion']}")
