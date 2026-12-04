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
                    fila_datos = {}
                    for c in range(1, ws.max_column + 1):
                        nom_col = normalizar(val(fila, c))
                        if nom_col:
                            fila_datos[nom_col] = val(r, c)
                    for clave, col in mapa.items():
                        if clave not in fila_datos:
                            fila_datos[clave] = val(r, col)
                    if any(v not in (None, "") for v in fila_datos.values()):
                        filas.append(fila_datos)
                return filas, f"hoja '{ws.title}', fila {fila}"
    faltan = ", ".join(columnas.keys())
    raise ValueError(f"No se encontró una fila de encabezados con las columnas requeridas ({faltan}).")


COLUMNAS_PROFORMA = {
    "factura": ["numero de factura", "n de factura", "nro de factura", "no de factura", "factura*"],
    "radicacion": ["numero de radicacion", "n de radicacion", "nro de radicacion", "radicacion*", "radicado*"],
    "valor": ["valor glosado", "valor glosa", "valor obj*", "valor g adres*", "valor total*"],
    "paquete": ["paquete*", "numero de paquete*", "numero paquete*", "nro paquete*"],
}

COLUMNAS_DP = {
    "nit": ["nit*", "aseguradora*", "entidad*", "compania*", "tercero*"],
    "paciente": ["nombre paciente", "paciente*"],
    "fecha_accidente": ["fecha accidente transito", "fecha accidente*", "fecha evento*"],
    "factura": ["factura*", "numero factura*", "nro factura*"],
    "motivo": ["motivo obejcion", "motivo objecion", "motivo obj*", "motivo obe*"],
    "fecha_notif": ["fecha notificacion erp", "fecha notificacion*", "fecha notif*"],
}


# ----------------------------------------------------------------------
# Edición de Word
# ----------------------------------------------------------------------
def reemplazar_en_parrafo(parrafo, patron: str, nuevo: str, flags=0) -> int:
    """Reemplaza `patron` (regex) aunque el texto esté partido en varios runs.
    Conserva el formato del run donde empieza la coincidencia y soporta backreferences expand()."""
    total = 0
    while True:
        runs = parrafo.runs
        textos = [r.text for r in runs]
        completo = "".join(textos)
        m = re.search(patron, completo, flags)
        if not m or m.start() == m.end():
            break
        ini, fin = m.span()
        try:
            texto_reemplazo = m.expand(nuevo)
        except Exception:
            texto_reemplazo = nuevo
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
                run.text = t[:a] + texto_reemplazo + t[b:]
                primero = False
            else:
                run.text = t[:a] + t[b:]
        total += 1
        if nuevo and re.search(patron, texto_reemplazo, flags):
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


def es_motivo_valido(motivo: str) -> bool:
    """Valida si el texto corresponde a un motivo real de glosa/objeción y no al nombre o iniciales de un auditor."""
    if not motivo:
        return False
    m = str(motivo).strip()
    palabras = m.split()
    if len(palabras) <= 2 and len(m) < 25:
        return False
    if len(m) >= 20:
        return True
    return False


RAMOS_DESCARTAR = {
    "SOAT", "ECAT", "POS", "NO POS", "PARTICULAR", "CONTRIBUTIVO", "SUBSIDIADO",
    "DEVOLUCION", "GLOSA", "AUDITORIA", "NU", "R2", "R3", "SOLICITUD DE MATERIAL PROBATORIO",
    "SOLICITUD DE MATERIAL  PROBATORIO", "DERECHO DE PETICION", "DP"
}

ASEGURADORAS_CONOCIDAS = [
    "PREVISORA", "MUNDIAL", "COLPATRIA", "AXA", "ESTADO", "SOLIDARIA",
    "SURAMERICANA", "SURA", "BOLIVAR", "EQUIDAD", "MAPFRE", "ALLIANZ",
    "LIBERTY", "CHUBB", "POSITIVA", "SEGUROS"
]

def extraer_aseguradora_fila(fila: dict) -> tuple:
    """Determina el nombre real de la aseguradora distinguiéndolo del número de NIT y descartando ramos."""
    candidatos = []
    # 1. Columnas de aseguradora/entidad prioritarias
    for k in ["aseguradora", "entidad", "compania", "tercero", "nit"]:
        v = str(fila.get(k) or "").strip()
        if v and v not in candidatos:
            candidatos.append(v)

    # 2. Resto de valores de la fila
    for v in fila.values():
        s = str(v or "").strip()
        if s and s not in candidatos:
            candidatos.append(s)

    # Paso A: Buscar si algún candidato coincide con una aseguradora conocida
    for c in candidatos:
        c_clean = c.replace(".", "").replace("-", "").strip()
        if c_clean.isdigit():
            continue
        c_upper = c.upper().strip()
        if c_upper in RAMOS_DESCARTAR:
            continue
        for patron in ASEGURADORAS_CONOCIDAS:
            if patron in c_upper:
                return _nombre_aseguradora(c)

    # Paso B: Si no coincide con las conocidas, tomar el primer candidato que sea texto y no descarte
    for c in candidatos:
        c_clean = c.replace(".", "").replace("-", "").strip()
        if c_clean.isdigit():
            continue
        c_upper = c.upper().strip()
        if c_upper in RAMOS_DESCARTAR:
            continue
        if len(c_upper) >= 4 and not re.match(r"^\d{2}/\d{2}/\d{4}$", c_upper):
            return _nombre_aseguradora(c)

    return _nombre_aseguradora(candidatos[0] if candidatos else "LA PREVISORA")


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
    if len(t) > 25 and re.search(r'[\u201c\u00ab"]', texto_p):
        cierre = re.search(r'[\u201d\u00bb"]+\s*$', t)
        return v["motivo"] + (cierre.group(0).strip() if cierre else "")
    return None


def editar_word_dp(ruta_base: str, ruta_salida: str, datos: dict, quitar_resaltado: bool = True, hoy: date = None):
    """Edita el documento Word de Derecho de Petición adaptándose a plantillas con texto resaltado
    o plantillas estándar pre-diligenciadas."""
    d = docx.Document(ruta_base)
    largo, corto = extraer_aseguradora_fila(datos)
    # Extraer el motivo de objeción directamente de la columna del Excel
    motivo_val = str(datos.get("motivo") or datos.get("motivo obejcion") or datos.get("motivo objecion") or "").strip()

    v = {
        "aseg_largo": largo,
        "aseg_corto": corto,
        "paciente": re.sub(r"\s+", " ", str(datos.get("paciente") or datos.get("nombre paciente") or "")).strip(),
        "factura": str(datos.get("factura") or "").strip(),
        "fecha_accidente": a_fecha_ddmmyyyy(datos.get("fecha_accidente") or datos.get("fecha accidente transito")),
        "fecha_notif": a_fecha_ddmmyyyy(datos.get("fecha_notif") or datos.get("fecha notificacion erp")),
        "motivo": _texto_motivo(motivo_val),
        "fecha_carta": fecha_carta(hoy),
    }

    sin_reconocer = []

    # 1. Procesar grupos resaltados si existen en el documento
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

    # 2. Identificar factura previa en plantilla para reemplazo exhaustivo
    vieja_factura = None
    for p in _todos_los_parrafos(d):
        m = re.search(r'(?i)Reclamaci[oó]n\s*:\s*([A-Z0-9\-_]+)', p.text)
        if m:
            vieja_factura = m.group(1).strip()
            break

    # 3. Reemplazos estructurales directos en párrafos y tablas
    for p in _todos_los_parrafos(d):
        # Fecha carta (ej: Ibagué, octubre 14 de 2026 -> Ibagué, [hoy])
        reemplazar_en_parrafo(p, r'^[A-Za-zÁÉÍÓÚáéíóúñÑ\s]+,\s+[a-zÁÉÍÓÚáéíóúñÑ]+\s+\d{1,2}\s+de\s+\d{4}', f"Ibagué, {v['fecha_carta']}", re.I)
        reemplazar_en_parrafo(p, r'\[FECHA_CARTA\]', v['fecha_carta'], re.I)

        # Destinatario
        if 'SEÑORES' in p.text.upper():
            reemplazar_en_parrafo(p, r'(?i)(Señores\s*\n\s*)(?:LA\s+)?[A-ZÁÉÍÓÚáéíóúñÑ\s]+?(\s*\n\s*Área)', f"\\g<1>{v['aseg_corto']}\\g<2>")
        reemplazar_en_parrafo(p, r'\[ASEGURADORA_CORTO\]', v['aseg_corto'], re.I)
        reemplazar_en_parrafo(p, r'\[ASEGURADORA\]', v['aseg_largo'], re.I)

        # Paciente encabezado
        reemplazar_en_parrafo(p, r'(?i)^(Paciente\s*:\s*|Paciente\s+).*$', f"\\g<1>{v['paciente']}")
        reemplazar_en_parrafo(p, r'\[PACIENTE\]|\[NOMBRE PACIENTE\]', v['paciente'], re.I)

        # Paciente en Hechos
        reemplazar_en_parrafo(p, r'(?i)(prestó servicios médicos al\s+).*?(\s+derivados)', f"\\g<1>{v['paciente']}\\g<2>")

        # Reclamación / Factura encabezado
        reemplazar_en_parrafo(p, r'(?i)^(Reclamaci[oó]n\s*:\s*).*$', f"\\g<1>{v['factura']}")
        reemplazar_en_parrafo(p, r'\[FACTURA\]|\[RECLAMACION\]', v['factura'], re.I)

        # Reclamación No. en Hechos
        reemplazar_en_parrafo(p, r'(?i)(reclamaci[oó]n No\.\s*)[A-Z0-9\-_]+', f"\\g<1>{v['factura']}")

        # Reclamación en Peticiones
        reemplazar_en_parrafo(p, r'(?i)(reclamaci[oó]n\s+)[A-Z0-9\-_]+(\s+en tanto)', f"\\g<1>{v['factura']}\\g<2>")

        # Fecha evento / accidente
        reemplazar_en_parrafo(p, r'(?i)(Fecha\s+(?:del\s+)?(?:evento|accidente)\s*:\s*)\d{1,2}/\d{1,2}/\d{4}', f"\\g<1>{v['fecha_accidente']}")
        reemplazar_en_parrafo(p, r'\[FECHA_ACCIDENTE\]|\[FECHA_EVENTO\]', v['fecha_accidente'], re.I)

        # Fecha notificación en Hechos (preservando el párrafo legal completo sin truncar)
        reemplazar_en_parrafo(p, r'(?i)(Mediante comunicado de fecha\s+)\d{1,2}/\d{1,2}/\d{4}', f"\\g<1>{v['fecha_notif']}")
        reemplazar_en_parrafo(p, r'\[FECHA_NOTIF\]|\[FECHA_NOTIFICACION\]', v['fecha_notif'], re.I)

        # Motivo en P45 (reemplaza la frase entre comillas de la objeción)
        if v.get('motivo'):
            mot = v['motivo']
            pat_frase = r'(?i)(La frase:\s*[“"«])(?::\s*)?[^”"»]+([”"»])'
            reemplazar_en_parrafo(p, pat_frase, f"\\g<1>{mot}\\g<2>")
            reemplazar_en_parrafo(p, r'\[MOTIVO\]|\[MOTIVO_OBJECION\]', v['motivo'], re.I)

        # Aseguradora en el cuerpo del texto
        reemplazar_en_parrafo(p, r'(?i)(ante\s+)(?:LA\s+)?[A-ZÁÉÍÓÚáéíóúñÑ\s]+?(\s+bajo la reclamaci[oó]n)', f"\\g<1>{v['aseg_largo']}\\g<2>")
        reemplazar_en_parrafo(p, r'(?i)(RESPUESTA EMITIDA POR\s+)(?:LA\s+)?[A-ZÁÉÍÓÚáéíóúñÑ\s]+?(\.)', f"\\g<1>{v['aseg_largo']}\\g<2>")
        reemplazar_en_parrafo(p, r'(?i)(solicito a\s+)(?:LA\s+)?[A-ZÁÉÍÓÚáéíóúñÑ\s]+?(\.?\s*:)', f"\\g<1>{v['aseg_largo']}\\g<2>")
        reemplazar_en_parrafo(p, r'(?i)(Si la entidad\s+)(?:LA\s+)?[A-ZÁÉÍÓÚáéíóúñÑ\s]+?(\s+sostiene)', f"\\g<1>{v['aseg_largo']}\\g<2>")

        # Si quedó la vieja factura suelta en algún párrafo del texto:
        if vieja_factura and vieja_factura != v['factura']:
            reemplazar_en_parrafo(p, re.escape(vieja_factura), v['factura'])

        # Quitar resaltados restantes si se solicitó
        if quitar_resaltado:
            for r in p.runs:
                if r.font.highlight_color is not None:
                    r.font.highlight_color = None

    d.save(ruta_salida)
    return sin_reconocer

def editar_word_proforma(ruta_base: str, ruta_salida: str, paquete: str, radicado: str,
                         factura: str, valor: int, quitar_resaltado: bool = False):
    """Edita la proforma ADRES: tabla de datos, placeholders y valor en 'RECONOCER Y ORDENAR'."""
    d = docx.Document(ruta_base)
    valor_txt = f"${formato_miles(valor)} {numero_a_letras(valor)} PESOS"
    etiquetas = [
        (r"paquete", paquete),
        (r"radicado", radicado),
        (r"reclamaci[oó]n|factura", factura),
        (r"valor", valor_txt),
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
                    for i, p in enumerate(celdas[1].paragraphs):
                        if i == 0:
                            p.text = nuevo
                        else:
                            p.text = ""
                    hechos.add(patron)

    # Reemplazo en párrafos para placeholders o formatos sin tabla
    for p in _todos_los_parrafos(d):
        reemplazar_en_parrafo(p, r'\[Insertar N[uú]mero de Paquete.*?\]', paquete)
        reemplazar_en_parrafo(p, r'\[Insertar N[uú]mero de Radicado.*?\]', radicado)
        reemplazar_en_parrafo(p, r'\[Insertar N[uú]meros de Facturas.*?\]', factura)
        reemplazar_en_parrafo(p, r'\[Insertar Valor Total Objetado.*?\]', valor_txt)

        if "RECONOCER Y ORDENAR" in p.text.upper():
            reemplazar_en_parrafo(p, r"\$\s*(\[[^\]]*\]|[\d\.,]+)", f"${formato_miles(valor)}")

        if quitar_resaltado:
            for r in p.runs:
                if r.font.highlight_color is not None:
                    r.font.highlight_color = None

    d.save(ruta_salida)


# ----------------------------------------------------------------------
# Conversión DOCX -> PDF con Microsoft Word (y fallback LibreOffice)
# ----------------------------------------------------------------------
def _buscar_libreoffice():
    candidatos = [
        shutil.which("soffice"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "LibreOffice", "program", "soffice.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "LibreOffice", "program", "soffice.exe"),
    ]
    for c in candidatos:
        if c and os.path.isfile(c):
            return c
    return None


def convertir_docx_a_pdf(pares: list):
    """pares: [(ruta_docx, ruta_pdf), ...].
    Usa Word (COM) mediante PowerShell con ExportAsFixedFormat / SaveAs2.
    Si Word falla, intenta fallback con LibreOffice si está instalado.
    Devuelve lista de errores formato 'ERROR|ruta_docx|detalle'."""
    if not pares:
        return []

    # Normalizar rutas absolutas con separadores nativos de Windows
    pares_norm = [(os.path.normpath(os.path.abspath(a)), os.path.normpath(os.path.abspath(b))) for a, b in pares]

    carpeta = tempfile.mkdtemp(prefix="proformas_dp_")
    lista = os.path.join(carpeta, "pares.txt")
    with open(lista, "w", encoding="utf-8-sig") as f:
        for a, b in pares_norm:
            f.write(f"{a}|{b}\n")
    ps1 = os.path.join(carpeta, "convertir.ps1")
    with open(ps1, "w", encoding="utf-8-sig") as f:
        f.write(r'''
$ErrorActionPreference = "Continue"

# Limpiar instancias huerfanas de WINWORD en segundo plano sin ventana
Get-Process WINWORD -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -eq 0 } | Stop-Process -Force -ErrorAction SilentlyContinue

try {
    $w = New-Object -ComObject Word.Application
    $w.Visible = $false
    $w.DisplayAlerts = 0
    $w.ScreenUpdating = $false
} catch {
    Write-Output ("ERROR|Word|No se pudo iniciar Microsoft Word COM: " + $_.Exception.Message)
    exit 1
}

foreach ($linea in Get-Content -LiteralPath "%s" -Encoding UTF8) {
    if (-not $linea) { continue }
    $p = $linea -split "\|"
    if ($p.Length -lt 2) { continue }
    $docx = [System.IO.Path]::GetFullPath($p[0])
    $pdf = [System.IO.Path]::GetFullPath($p[1])

    $dir = [System.IO.Path]::GetDirectoryName($pdf)
    if (-not [System.IO.Directory]::Exists($dir)) {
        [System.IO.Directory]::CreateDirectory($dir) | Out-Null
    }
    if (Test-Path -LiteralPath $pdf) {
        Remove-Item -LiteralPath $pdf -Force -ErrorAction SilentlyContinue
    }

    $d = $null
    try {
        # Abrir con ReadOnly=$false para permitir exportacion/guardado sin bloqueo de seguridad
        $d = $w.Documents.Open($docx, $false, $false)
        if ($w.ProtectedViewWindows.Count -gt 0) {
            foreach ($pv in $w.ProtectedViewWindows) {
                try { $d = $pv.Edit() } catch {}
            }
        }
        
        $exito = $false
        # 1. Metodo oficial nativo de Office 2010+
        try {
            $d.ExportAsFixedFormat($pdf, 17)
            $exito = $true
        } catch {
            # 2. Fallback con SaveAs2
            try {
                $d.SaveAs2($pdf, 17)
                $exito = $true
            } catch {
                # 3. Fallback SaveAs clasico
                $d.SaveAs([ref]$pdf, [ref]17)
                $exito = $true
            }
        }
    } catch {
        Write-Output ("ERROR|" + $docx + "|" + $_.Exception.Message)
    } finally {
        if ($null -ne $d) {
            try {
                $d.Close([ref]0)
                [System.Runtime.InteropServices.Marshal]::ReleaseComObject($d) | Out-Null
            } catch {}
            $d = $null
        }
    }
}

try {
    $w.Quit([ref]0)
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($w) | Out-Null
} catch {}
[System.GC]::Collect()
[System.GC]::WaitForPendingFinalizers()
''' % lista.replace("\\", "\\\\"))

    errores = []
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1],
            capture_output=True, text=True, timeout=60 + 25 * len(pares_norm),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        errores = [l for l in r.stdout.splitlines() if l.startswith("ERROR|")]
        if r.returncode != 0 and not errores:
            errores = [f"ERROR|Word|{(r.stderr or r.stdout).strip()[:300] or 'Fallo en la ejecucion del proceso Word'}"]
    except Exception as e:
        errores = [f"ERROR|Word|Excepción ejecutando PowerShell: {e}"]
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)

    # Si hubo errores, intentar convertir con LibreOffice como salvavidas
    if errores:
        soffice = _buscar_libreoffice()
        if soffice:
            pendientes = []
            for docx, pdf in pares_norm:
                if not os.path.exists(pdf):
                    pendientes.append((docx, pdf))
            if pendientes:
                for docx, pdf in pendientes:
                    try:
                        outdir = os.path.dirname(pdf)
                        res = subprocess.run(
                            [soffice, "--headless", "--convert-to", "pdf", "--outdir", outdir, docx],
                            capture_output=True, text=True, timeout=60,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        if os.path.exists(pdf):
                            # Resuelto por LibreOffice, quitamos de la lista de errores
                            errores = [err for err in errores if docx not in err]
                    except Exception:
                        pass

    return errores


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

        salida = os.path.normpath(os.path.abspath(self.p["carpeta_salida"]))
        os.makedirs(salida, exist_ok=True)

        # Usar subcarpeta dentro de salida en lugar de %TEMP% para evitar bloqueos de Vista Protegida de Word
        tmp = os.path.join(salida, "_temp_docx")
        os.makedirs(tmp, exist_ok=True)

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
                docx_tmp = os.path.normpath(os.path.join(tmp, base + ".docx"))
                pdf_out = os.path.normpath(os.path.join(salida, base + ".pdf"))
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

            # Asegurar que ningun archivo Word se pierda:
            # Si el PDF se genero con exito, se elimina el temporal .docx
            # Si el PDF fallo por cualquier razon, se conserva el .docx directamente en la carpeta destino
            for docx_tmp, pdf_out in pares:
                if os.path.isfile(pdf_out):
                    try:
                        os.remove(docx_tmp)
                    except Exception:
                        pass
                elif os.path.isfile(docx_tmp):
                    nombre_doc = os.path.basename(docx_tmp)
                    destino_doc = os.path.join(salida, nombre_doc)
                    try:
                        if os.path.abspath(docx_tmp) != os.path.abspath(destino_doc):
                            shutil.copy2(docx_tmp, destino_doc)
                        self._log(f"ℹ Se conservó el archivo Word editable: '{nombre_doc}' en la carpeta de destino.", COLOR_WARNING)
                    except Exception as err_copy:
                        self._log(f"No se pudo respaldar {nombre_doc}: {err_copy}", COLOR_ERROR)

        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        generados = sum(1 for _, pdf in pares if os.path.exists(pdf))
        self.progreso_valor.emit(100)
        self.proceso_finalizado.emit({
            'accion': 'generar',
            'generados': generados,
            'no_encontradas': no_encontradas,
            'errores': errores,
            'carpeta': salida,
        })


class MoverProformasDPWorker(QObject):
    """Mueve los PDFs generados (PROFORMA <factura>.pdf o DP <factura>.pdf) a sus subcarpetas correspondientes."""
    progreso_actualizado = Signal(str)
    progreso_valor = Signal(int)
    proceso_finalizado = Signal(dict)

    def __init__(self, carpeta_origen: str, carpeta_destino_raiz: str, modo: str):
        super().__init__()
        self.carpeta_origen = carpeta_origen
        self.carpeta_destino_raiz = carpeta_destino_raiz
        self.modo = modo
        self.esta_cancelado = False

    def cancelar(self):
        self.esta_cancelado = True

    def _log(self, msg: str, color: str = COLOR_INFO):
        self.progreso_actualizado.emit(f"<p style='color:{color};'>{msg}</p>")

    def _extraer_info_archivo(self, nombre_archivo: str) -> dict | None:
        prefijo = "DP" if self.modo == MODO_DP else "PROFORMA"
        patron = re.compile(
            rf"^{prefijo}[\s_-]+([A-Z]{{2,6}})?[\s_-]*(\d+)\.pdf$",
            re.IGNORECASE,
        )
        m = patron.match(nombre_archivo.strip())
        if not m:
            return None
        serie = (m.group(1) or "").upper()
        numero = m.group(2)
        return {"nombre": nombre_archivo, "serie": serie, "numero": numero}

    def _extraer_serie_carpeta(self, ruta_carpeta: str) -> str | None:
        try:
            for filename in os.listdir(ruta_carpeta):
                if filename.lower().endswith(".pdf"):
                    m = re.search(r"(FECR|FCR|COEX|FERR|FERD)[_-]?(\d+)", filename, re.IGNORECASE)
                    if m:
                        return m.group(1).upper()
        except Exception:
            pass
        return None

    def _buscar_carpetas_destino(self, subcarpetas: list[str], serie: str, numero: str) -> list[str]:
        exactas = []
        prefijo = []
        contiene = []
        serie_num = f"{serie}{numero}" if serie else ""
        pat_num_borde = re.compile(rf"(?<!\d){re.escape(numero)}(?!\d)")

        for sc in subcarpetas:
            sc_up = sc.strip().upper()
            if sc_up == numero or (serie_num and sc_up in {serie_num, f"{serie}-{numero}", f"{serie}_{numero}", f"{serie} {numero}"}):
                exactas.append(sc)
            elif sc_up.startswith(numero) and (len(sc_up) == len(numero) or not sc_up[len(numero)].isdigit()):
                prefijo.append(sc)
            elif pat_num_borde.search(sc_up):
                contiene.append(sc)

        if exactas:
            return exactas
        if prefijo:
            return prefijo
        return contiene

    def ejecutar(self):
        try:
            self._procesar()
        except Exception as e:
            self.proceso_finalizado.emit({'accion': 'mover', 'error': str(e)})

    def _procesar(self):
        etiqueta = "DP" if self.modo == MODO_DP else "PROFORMA"
        if not os.path.isdir(self.carpeta_origen):
            self.proceso_finalizado.emit({'accion': 'mover', 'error': f"La carpeta origen no existe: {self.carpeta_origen}"})
            return
        if not os.path.isdir(self.carpeta_destino_raiz):
            self.proceso_finalizado.emit({'accion': 'mover', 'error': f"La carpeta destino no existe: {self.carpeta_destino_raiz}"})
            return

        archivos = []
        for fn in sorted(os.listdir(self.carpeta_origen)):
            fp = os.path.join(self.carpeta_origen, fn)
            if os.path.isfile(fp) and fn.lower().endswith(".pdf"):
                info = self._extraer_info_archivo(fn)
                if info:
                    archivos.append(info)

        if not archivos:
            self._log(f"No se encontraron archivos PDF con formato «{etiqueta} <factura>.pdf» en: {self.carpeta_origen}", COLOR_WARNING)
            self.progreso_valor.emit(100)
            self.proceso_finalizado.emit({
                'accion': 'mover',
                'movidos': 0,
                'no_encontradas': [],
                'errores': [],
                'carpeta': self.carpeta_destino_raiz,
            })
            return

        subcarpetas = [
            d for d in os.listdir(self.carpeta_destino_raiz)
            if os.path.isdir(os.path.join(self.carpeta_destino_raiz, d))
        ]
        self._log(f"Encontrados {len(archivos)} archivo(s) {etiqueta} y {len(subcarpetas)} subcarpeta(s) en destino.")

        movidos = 0
        no_encontradas = []
        errores = []
        total = len(archivos)

        for i, info in enumerate(archivos, 1):
            if self.esta_cancelado:
                return self.proceso_finalizado.emit({'accion': 'mover', 'estado': 'cancelado'})

            nombre = info["nombre"]
            serie = info["serie"]
            numero = info["numero"]

            posibles = self._buscar_carpetas_destino(subcarpetas, serie, numero)
            if len(posibles) == 1:
                carpeta_dest = posibles[0]
                ruta_carpeta_dest = os.path.join(self.carpeta_destino_raiz, carpeta_dest)

                if serie:
                    serie_dest = self._extraer_serie_carpeta(ruta_carpeta_dest)
                    compatibles = (
                        not serie_dest
                        or serie == serie_dest
                        or (serie in ("FECR", "FCR") and serie_dest in ("FECR", "FCR"))
                    )
                    if not compatibles:
                        msg = f"{nombre}: serie ({serie}) no coincide con carpeta '{carpeta_dest}' ({serie_dest})."
                        errores.append(nombre)
                        self._log(msg, COLOR_ERROR)
                        self.progreso_valor.emit(int(i / total * 100))
                        continue

                origen_path = os.path.join(self.carpeta_origen, nombre)
                destino_path = os.path.join(ruta_carpeta_dest, nombre)
                try:
                    shutil.move(origen_path, destino_path)
                    movidos += 1
                    self._log(f"Movido: {nombre} ➔ {carpeta_dest}/", COLOR_SUCCESS)
                except Exception as e:
                    errores.append(nombre)
                    self._log(f"Error moviendo {nombre}: {e}", COLOR_ERROR)
            elif len(posibles) > 1:
                errores.append(nombre)
                self._log(f"{nombre}: ambigüedad, múltiples carpetas coinciden ({', '.join(posibles)}).", COLOR_WARNING)
            else:
                no_encontradas.append(nombre)
                self._log(f"{nombre}: no se encontró subcarpeta para factura {serie}{numero}.", COLOR_WARNING)

            self.progreso_valor.emit(int(i / total * 100))

        self.progreso_valor.emit(100)
        self.proceso_finalizado.emit({
            'accion': 'mover',
            'movidos': movidos,
            'no_encontradas': no_encontradas,
            'errores': errores,
            'carpeta': self.carpeta_destino_raiz,
        })
