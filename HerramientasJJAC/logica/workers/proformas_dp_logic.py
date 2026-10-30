import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from datetime import date, datetime

from PySide6.QtCore import QObject, Signal

try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

try:
    import docx
    from docx.enum.text import WD_COLOR_INDEX
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

# --- COLORES ---
COLOR_INFO = "#5DADE2"
COLOR_SUCCESS = "#2ECC71"
COLOR_WARNING = "#F39C12"
COLOR_ERROR = "#E74C3C"

MODO_PROFORMA = "proforma"
MODO_DP = "dp"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


# ----------------------------------------------------------------------
# Utilidades de texto / números
# ----------------------------------------------------------------------
def normalizar(texto) -> str:
    """Minúsculas, sin tildes, sin espacios dobles. Sirve para comparar encabezados."""
    if texto is None:
        return ""
    t = unicodedata.normalize("NFD", str(texto))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().lower()


_UN = ("CERO UNO DOS TRES CUATRO CINCO SEIS SIETE OCHO NUEVE DIEZ ONCE DOCE TRECE CATORCE "
       "QUINCE DIECISEIS DIECISIETE DIECIOCHO DIECINUEVE VEINTE VEINTIUN VEINTIDOS VEINTITRES "
       "VEINTICUATRO VEINTICINCO VEINTISEIS VEINTISIETE VEINTIOCHO VEINTINUEVE").split()
_DE = "_ _ _ TREINTA CUARENTA CINCUENTA SESENTA SETENTA OCHENTA NOVENTA".split()
_CE = "_ CIENTO DOSCIENTOS TRESCIENTOS CUATROCIENTOS QUINIENTOS SEISCIENTOS SETECIENTOS OCHOCIENTOS NOVECIENTOS".split()


def _menor_mil(n: int) -> str:
    if n == 100:
        return "CIEN"
    partes = []
    if n >= 100:
        partes.append(_CE[n // 100])
        n %= 100
    if n:
        if n < 30:
            partes.append(_UN[n])
        else:
            partes.append(_DE[n // 10] + (" Y " + _UN[n % 10] if n % 10 else ""))
    return " ".join(partes)


def numero_a_letras(n: int) -> str:
    if n == 0:
        return "CERO"
    millones, resto = divmod(n, 1_000_000)
    miles, unidades = divmod(resto, 1000)
    partes = []
    if millones:
        partes.append("UN MILLON" if millones == 1 else _menor_mil(millones).replace("UNO", "UN") + " MILLONES")
    if miles:
        partes.append("MIL" if miles == 1 else _menor_mil(miles).replace("UNO", "UN") + " MIL")
    if unidades:
        partes.append(_menor_mil(unidades))
    return " ".join(partes)


def formato_miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def a_entero(valor) -> int:
    """Convierte 1.039.600 / 1039600.0 / '$ 20.300' a entero."""
    if valor is None or valor == "":
        return 0
    if isinstance(valor, (int, float)):
        return int(round(valor))
    limpio = re.sub(r"[^\d,.\-]", "", str(valor))
    if "," in limpio and "." in limpio:
        limpio = limpio.replace(".", "").replace(",", ".")
    elif "," in limpio:
        limpio = limpio.replace(",", ".") if re.search(r",\d{1,2}$", limpio) else limpio.replace(",", "")
    elif limpio.count(".") >= 1 and not re.search(r"\.\d{1,2}$", limpio):
        limpio = limpio.replace(".", "")
    try:
        return int(round(float(limpio)))
    except ValueError:
        return 0


def a_texto_id(valor) -> str:
    """Radicado / paquete como texto sin '.0'."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def a_fecha_ddmmyyyy(valor) -> str:
    if valor is None or valor == "":
        return ""
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%d/%m/%Y")
    s = str(valor).strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})", s)
    if m:
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"
    return s


def fecha_carta(hoy: date = None) -> str:
    hoy = hoy or date.today()
    return f"{hoy.day:02d} de {MESES[hoy.month - 1]} de {hoy.year}"


# ----------------------------------------------------------------------
# Lectura de Excel (tolerante a celdas combinadas / centradas)
# ----------------------------------------------------------------------
def cargar_excel_tabla(ruta_excel: str, columnas: dict, hoja: str = None):
    """
    Busca la fila de encabezados y devuelve (filas, ubicacion).

    columnas: {clave: [alternativas normalizadas del encabezado]}. Una alternativa que
              termina en '*' se compara por prefijo (útil para 'Motivo Obejción/Objeción').
    Cada fila es un dict {clave: valor}.

    Las celdas combinadas se "expanden": el valor de la celda superior-izquierda se
    replica en todo el rango combinado, así que no importa si la celda está centrada
    o combinada.
    """
    wb = openpyxl.load_workbook(ruta_excel, data_only=True)
    hojas = [wb[hoja]] if hoja else list(wb.worksheets)

    for ws in hojas:
        valores = {}
        for rango in ws.merged_cells.ranges:
            v = ws.cell(rango.min_row, rango.min_col).value
            for r in range(rango.min_row, rango.max_row + 1):
                for c in range(rango.min_col, rango.max_col + 1):
                    valores[(r, c)] = v

        def val(r, c):
            return valores[(r, c)] if (r, c) in valores else ws.cell(r, c).value

        def coincide(texto, alternativas):
            t = normalizar(texto)
            if not t:
                return False
            for a in alternativas:
                if a.endswith("*"):
                    if t.startswith(a[:-1]):
                        return True
                elif t == a:
                    return True
            return False

        for fila in range(1, min(ws.max_row, 60) + 1):
            mapa = {}
            for col in range(1, ws.max_column + 1):
                for clave, alts in columnas.items():
                    if clave not in mapa and coincide(val(fila, col), alts):
                        mapa[clave] = col
            if len(mapa) == len(columnas):
                filas = []
                for r in range(fila + 1, ws.max_row + 1):
                    fila_datos = {clave: val(r, col) for clave, col in mapa.items()}
                    if any(v not in (None, "") for v in fila_datos.values()):
                        filas.append(fila_datos)
                return filas, f"hoja '{ws.title}', fila {fila}"
    faltan = ", ".join(columnas.keys())
    raise ValueError(f"No se encontró una fila de encabezados con las columnas requeridas ({faltan}).")


COLUMNAS_PROFORMA = {
    "factura": ["numero de factura", "n de factura", "nro de factura", "no de factura"],
    "radicacion": ["numero de radicacion", "n de radicacion", "nro de radicacion"],
    "valor": ["valor glosado"],
    "paquete": ["paquete"],
}

COLUMNAS_DP = {
    "nit": ["nit"],
    "paciente": ["nombre paciente"],
    "fecha_accidente": ["fecha accidente transito", "fecha accidente"],
    "factura": ["factura"],
    "motivo": ["motivo obejcion", "motivo objecion", "motivo obj*", "motivo obe*"],
    "fecha_notif": ["fecha notificacion erp"],
}


# ----------------------------------------------------------------------
# Edición de Word
# ----------------------------------------------------------------------
def reemplazar_en_parrafo(parrafo, patron: str, nuevo: str, flags=0) -> int:
    """Reemplaza `patron` (regex) aunque el texto esté partido en varios runs.
    Conserva el formato del run donde empieza la coincidencia."""
    total = 0
    while True:
        runs = parrafo.runs
        textos = [r.text for r in runs]
        completo = "".join(textos)
        m = re.search(patron, completo, flags)
        if not m or m.start() == m.end():
            break
        ini, fin = m.span()
        pos = 0
        primero = True
        for run, t in zip(runs, textos):
            r_ini, r_fin = pos, pos + len(t)
            pos = r_fin
            if r_fin <= ini or r_ini >= fin:
                continue
            a = max(ini, r_ini) - r_ini
            b = min(fin, r_fin) - r_ini
            if primero:
                run.text = t[:a] + nuevo + t[b:]
                primero = False
            else:
                run.text = t[:a] + t[b:]
        total += 1
        if nuevo and re.search(patron, nuevo, flags):
            break  # evita bucles infinitos si el nuevo texto vuelve a coincidir
    return total


def _todos_los_parrafos(documento):
    for p in documento.paragraphs:
        yield p
    for tabla in documento.tables:
        for fila in tabla.rows:
            for celda in fila.cells:
                for p in celda.paragraphs:
                    yield p
    for seccion in documento.sections:
        for parte in (seccion.header, seccion.footer):
            for p in parte.paragraphs:
                yield p


def _es_resaltado(run) -> bool:
    return run.font.highlight_color is not None


def _grupos_resaltados(parrafo):
    """Lista de listas de runs consecutivos con resaltado."""
    grupos, actual = [], []
    for run in parrafo.runs:
        if _es_resaltado(run):
            actual.append(run)
        else:
            if actual:
                grupos.append(actual)
                actual = []
    if actual:
        grupos.append(actual)
    return grupos


def _poner_texto_grupo(grupo, texto: str, quitar_resaltado: bool):
    grupo[0].text = texto
    for r in grupo[1:]:
        r.text = ""
    if quitar_resaltado:
        for r in grupo:
            r.font.highlight_color = None


def _nombre_aseguradora(nit_valor) -> tuple:
    """Devuelve (nombre completo con 'LA', nombre corto sin 'LA'). 'LA PREVISORA S.A.' -> ('LA PREVISORA', 'PREVISORA')."""
    n = re.sub(r"\s+", " ", str(nit_valor or "")).strip().upper()
    n = re.sub(r"[\s,]*(S\.?\s?A\.?\s?S\.?|S\.?\s?A\.?)$", "", n).strip()
    corto = re.sub(r"^(LA|EL|LOS|LAS)\s+", "", n).strip()
    return n, corto


def _texto_motivo(motivo) -> str:
    t = re.sub(r"\s+", " ", str(motivo or "")).strip().strip('"“”«»').strip()
    if not t:
        return ""
    t = re.sub(r"\.(?=[a-z\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1])", ". ", t)
    t = re.sub(r"(\.\s+)([a-z\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1])", lambda m: m.group(1) + m.group(2).upper(), t)
    t = t[0].upper() + t[1:]
    if not t.endswith("."):
        t += "."
    return t


def _clasificar_y_reemplazar(t: str, texto_p: str, v: dict):
    """Devuelve el texto nuevo para un grupo resaltado `t`, o None si no se reconoce."""
    if re.match(r"^\s*[^\d,]+,\s*[a-z\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1]+\s+\d{1,2}\s+de\s+\d{4}\s*$", t, re.I):
        ciudad = t.split(",")[0].strip()
        return f"{ciudad}, {v['fecha_carta']}"
    if re.match(r"^\s*Paciente\b", t, re.I):
        return f"Paciente {v['paciente']}"
    if re.match(r"^\s*Reclamaci[o\u00f3]n\s*:", t, re.I):
        return re.sub(r"[A-Z]{2,4}\s*\d{3,}", v["factura"], t)
    if re.match(r"^\s*Fecha\s+(del\s+)?(evento|accidente)", t, re.I):
        return re.sub(r"\d{1,2}/\d{1,2}/\d{4}", v["fecha_accidente"], t)
    if re.search(r"PREVISORA|ASEGURADORA", t, re.I) and not re.search(r"\d", t):
        return re.sub(r"(?i)\b(LA\s+)?PREVISORA\b", lambda m: v["aseg_largo"] if m.group(1) else v["aseg_corto"], t)
    if re.search(r"fecha", t, re.I) and re.search(r"\d{1,2}/\d{1,2}", t):
        return re.sub(r"\d{1,2}/\d{1,2}(/\d{4})?", v["fecha_notif"], t)
    if re.fullmatch(r"\s*[A-Z]{2,4}\s*\d{3,}\s*", t):
        return v["factura"]
    if re.search(r"[A-Z]{2,4}\s*\d{3,}", t):
        return re.sub(r"[A-Z]{2,4}\s*\d{3,}", v["factura"], t)
    if re.fullmatch(r"\s*[A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1][A-Z\u00c1\u00c9\u00cd\u00d3\u00da\u00d1 ]{7,}\s*", t):
        return v["paciente"]
    if len(t) > 25 and re.search(r"[\u201c\u00ab\"]", texto_p):
        cierre = re.search(r"[\u201d\u00bb\"]+\s*$", t)
        return v["motivo"] + (cierre.group(0).strip() if cierre else "")
    return None


def editar_word_dp(ruta_base: str, ruta_salida: str, datos: dict, quitar_resaltado: bool = True, hoy: date = None):
    """Edita las partes resaltadas en amarillo del Word base de Derecho de Petici\u00f3n.

    datos: nit (nombre de aseguradora), paciente, fecha_accidente, factura, motivo, fecha_notif.
    Devuelve la lista de textos no reconocidos (grupos resaltados que no se modificaron).
    """
    d = docx.Document(ruta_base)
    largo, corto = _nombre_aseguradora(datos["nit"])
    v = {
        "aseg_largo": largo,
        "aseg_corto": corto,
        "paciente": re.sub(r"\s+", " ", str(datos["paciente"] or "")).strip(),
        "factura": str(datos["factura"]).strip(),
        "fecha_accidente": a_fecha_ddmmyyyy(datos["fecha_accidente"]),
        "fecha_notif": a_fecha_ddmmyyyy(datos["fecha_notif"]),
        "motivo": _texto_motivo(datos["motivo"]),
        "fecha_carta": fecha_carta(hoy),
    }
    sin_reconocer = []
    for p in _todos_los_parrafos(d):
        texto_p = p.text
        for g in _grupos_resaltados(p):
            t = "".join(r.text for r in g)
            if not t.strip():
                continue
            nuevo = _clasificar_y_reemplazar(t, texto_p, v)
            if nuevo is None:
                sin_reconocer.append(t.strip())
            else:
                _poner_texto_grupo(g, nuevo, quitar_resaltado)
    d.save(ruta_salida)
    return sin_reconocer


def editar_word_proforma(ruta_base: str, ruta_salida: str, paquete: str, radicado: str,
                         factura: str, valor: int, quitar_resaltado: bool = False):
    """Edita la proforma ADRES: tabla de datos y valor en 'RECONOCER Y ORDENAR'."""
    d = docx.Document(ruta_base)
    valor_txt = f"${formato_miles(valor)} {numero_a_letras(valor)} PESOS"
    etiquetas = [
        (r"paquete", paquete),
        (r"radicado\s+adres", radicado),
        (r"reclamaci[oó]n", factura),
        (r"valor\s+total\s+objetado", valor_txt),
    ]
    hechos = set()
    for tabla in d.tables:
        for fila in tabla.rows:
            celdas = fila.cells
            if len(celdas) < 2:
                continue
            etiqueta = normalizar(celdas[0].text)
            for patron, nuevo in etiquetas:
                if re.search(patron, etiqueta) and patron not in hechos:
                    parrafos = celdas[1].paragraphs
                    runs = [r for p in parrafos for r in p.runs]
                    if runs:
                        runs[0].text = nuevo
                        for r in runs[1:]:
                            r.text = ""
                    else:
                        parrafos[0].add_run(nuevo)
                    hechos.add(patron)
    if len(hechos) < len(etiquetas):
        faltan = [p for p, _ in etiquetas if p not in hechos]
        raise ValueError(f"El Word base no tiene la tabla esperada (faltan: {', '.join(faltan)}).")

    ok = False
    for p in _todos_los_parrafos(d):
        if "RECONOCER Y ORDENAR" in p.text.upper():
            if reemplazar_en_parrafo(p, r"\$\s*(\[[^\]]*\]|[\d\.,]+)", f"${formato_miles(valor)}"):
                ok = True
                if quitar_resaltado:
                    for r in p.runs:
                        r.font.highlight_color = None
    if not ok:
        raise ValueError("No se encontró el valor en el párrafo 'RECONOCER Y ORDENAR'.")
    if quitar_resaltado:
        for p in _todos_los_parrafos(d):
            for r in p.runs:
                if r.font.highlight_color is not None:
                    r.font.highlight_color = None
    d.save(ruta_salida)


# ----------------------------------------------------------------------
# Conversión DOCX -> PDF con Microsoft Word
# ----------------------------------------------------------------------
def convertir_docx_a_pdf(pares: list):
    """pares: [(ruta_docx, ruta_pdf), ...]. Usa Word (COM) mediante PowerShell. Devuelve lista de errores."""
    if not pares:
        return []
    carpeta = tempfile.mkdtemp(prefix="proformas_dp_")
    lista = os.path.join(carpeta, "pares.txt")
    with open(lista, "w", encoding="utf-8-sig") as f:
        for a, b in pares:
            f.write(f"{a}|{b}\n")
    ps1 = os.path.join(carpeta, "convertir.ps1")
    with open(ps1, "w", encoding="utf-8-sig") as f:
        f.write(r'''
$ErrorActionPreference = "Stop"
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
foreach ($linea in Get-Content -LiteralPath "%s" -Encoding UTF8) {
    if (-not $linea) { continue }
    $p = $linea -split "\|"
    try {
        $d = $w.Documents.Open($p[0], $false, $true)
        $d.SaveAs([ref]$p[1], [ref]17)
        $d.Close([ref]0)
    } catch { Write-Output ("ERROR|" + $p[0] + "|" + $_.Exception.Message) }
}
$w.Quit()
''' % lista)
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1],
            capture_output=True, text=True, timeout=60 + 20 * len(pares),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        errores = [l for l in r.stdout.splitlines() if l.startswith("ERROR|")]
        if r.returncode != 0 and not errores:
            errores = [f"ERROR|Word|{(r.stderr or r.stdout).strip()[:300] or 'No se pudo iniciar Microsoft Word'}"]
        return errores
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


# ----------------------------------------------------------------------
# Worker
# ----------------------------------------------------------------------
class ProformasDPWorker(QObject):
    progreso_actualizado = Signal(str)
    progreso_valor = Signal(int)
    proceso_finalizado = Signal(dict)

    def __init__(self, parametros: dict, modo: str):
        super().__init__()
        self.p = parametros
        self.modo = modo
        self.esta_cancelado = False

    def cancelar(self):
        self.esta_cancelado = True

    def _log(self, msg, color=COLOR_INFO):
        self.progreso_actualizado.emit(f"<p style='color:{color};'>{msg}</p>")

    def ejecutar(self):
        if not (OPENPYXL_AVAILABLE and DOCX_AVAILABLE):
            self.proceso_finalizado.emit({'error': "Faltan dependencias: instala 'openpyxl' y 'python-docx'."})
            return
        try:
            self._procesar()
        except Exception as e:
            self.proceso_finalizado.emit({'error': str(e)})

    def _procesar(self):
        es_dp = self.modo == MODO_DP
        columnas = COLUMNAS_DP if es_dp else COLUMNAS_PROFORMA
        etiqueta = "DP" if es_dp else "PROFORMA"
        facturas = list(dict.fromkeys(f.upper() for f in self.p["lista_ids"]))
        duplicadas = len(self.p["lista_ids"]) - len(facturas)

        filas, donde = cargar_excel_tabla(self.p["excel"], columnas)
        self._log(f"Excel leído ({donde}): {len(filas)} filas con datos.")
        if duplicadas:
            self._log(f"La lista tenía {duplicadas} factura(s) repetida(s); se genera una sola vez.", COLOR_WARNING)

        por_factura = {}
        for fila in filas:
            clave = str(fila["factura"]).strip().upper()
            por_factura.setdefault(clave, []).append(fila)

        salida = self.p["carpeta_salida"]
        os.makedirs(salida, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="docx_tmp_")
        quitar = es_dp  # DP: carta final sin resaltado; Proformas: se conserva el formato del Word base
        pares, no_encontradas, errores = [], [], []
        total = len(facturas)

        try:
            for i, f in enumerate(facturas, 1):
                if self.esta_cancelado:
                    return self.proceso_finalizado.emit({'estado': 'cancelado'})
                if f not in por_factura:
                    no_encontradas.append(f)
                    self._log(f"{f}: no está en el Excel.", COLOR_ERROR)
                    continue
                filas_f = por_factura[f]
                base = f"{etiqueta} {f}" if not es_dp else f"{etiqueta} {f}"
                docx_tmp = os.path.join(tmp, base + ".docx")
                pdf_out = os.path.join(salida, base + ".pdf")
                try:
                    if es_dp:
                        editar_word_dp(self.p["word"], docx_tmp, filas_f[0], quitar)
                        resumen = f"{filas_f[0]['paciente']}"
                    else:
                        valor = sum(a_entero(x["valor"]) for x in filas_f)
                        editar_word_proforma(self.p["word"], docx_tmp,
                                             a_texto_id(filas_f[0]["paquete"]),
                                             a_texto_id(filas_f[0]["radicacion"]),
                                             f, valor, quitar)
                        resumen = f"${formato_miles(valor)}"
                    pares.append((docx_tmp, pdf_out))
                    self._log(f"{f}: Word editado ({resumen}).", COLOR_SUCCESS)
                except Exception as e:
                    errores.append(f)
                    self._log(f"{f}: error editando Word: {e}", COLOR_ERROR)
                self.progreso_valor.emit(int(i / total * 50))

            if pares:
                self._log(f"Convirtiendo {len(pares)} documento(s) a PDF con Microsoft Word...")
                # En bloques para poder cancelar y mostrar avance.
                bloque = 10
                for k in range(0, len(pares), bloque):
                    if self.esta_cancelado:
                        return self.proceso_finalizado.emit({'estado': 'cancelado'})
                    errs = convertir_docx_a_pdf(pares[k:k + bloque])
                    for e in errs:
                        partes = e.split("|", 2)
                        errores.append(partes[1] if len(partes) > 1 else "?")
                        self._log(f"Error al convertir {os.path.basename(partes[1]) if len(partes) > 1 else ''}: {partes[-1]}", COLOR_ERROR)
                    self.progreso_valor.emit(50 + int(min(k + bloque, len(pares)) / len(pares) * 50))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        generados = sum(1 for _, pdf in pares if os.path.exists(pdf))
        self.progreso_valor.emit(100)
        self.proceso_finalizado.emit({
            'generados': generados,
            'no_encontradas': no_encontradas,
            'errores': errores,
            'carpeta': salida,
        })
