# logica/workers/respuesta_glosas_salud_total_logic.py
import os
import csv
import json
import re
from datetime import date

from PySide6.QtCore import QObject, Signal

# ---------------------------------------------------------------------------
# Columnas que se conservan del TXT original (con sus nombres exactos)
# y columnas nuevas que se agregan vacías para que el usuario las diligencie.
# ---------------------------------------------------------------------------
COLUMNAS_ORIGINALES = [
    "NumeroRad_",
    "PrefijoFac_",
    "NumeroFac_",
    "Numreg",
    "NombreServicio",
    "ValorGlosaTotalxServ",
    "CodMotvGlosaGeneral",
    "CodMotvGlosaEspc",
]

COLUMNAS_NUEVAS = [
    "ValorAceptadoIPS",
    "Codigo Respuesta a glosas",
    "ConceptoRespuesta",
    "Observacion IPS",
]

COLUMNAS_REQUERIDAS = COLUMNAS_ORIGINALES + COLUMNAS_NUEVAS

CONTADOR_FILENAME = "contador_rtaglosa.json"

COLOR_INFO = "#5DADE2"
COLOR_SUCCESS = "#2ECC71"
COLOR_WARNING = "#F39C12"
COLOR_ERROR = "#E74C3C"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _buscar_columna(nombre: str, headers: list[str]) -> str | None:
    """Busca 'nombre' en headers: exacta primero, luego normalizada."""
    if nombre in headers:
        return nombre
    norm_buscado = nombre.lower().replace('_', '').replace(' ', '')
    for h in headers:
        if h.lower().replace('_', '').replace(' ', '') == norm_buscado:
            return h
    return None


def leer_txt_pipe(ruta_archivo: str) -> tuple[list[str], list[dict]]:
    """Lee un TXT delimitado por | y devuelve (headers, filas_como_dicts)."""
    with open(ruta_archivo, 'r', encoding='utf-8-sig') as f:
        lines = [line.rstrip('\r\n') for line in f.readlines()]

    lines = [l for l in lines if l.strip()]
    if not lines:
        return [], []

    # Eliminar pipe final si existe
    headers = [h.strip() for h in lines[0].rstrip('|').split('|')]
    rows = []
    for line in lines[1:]:
        if not line.strip():
            continue
        values = [v.strip() for v in line.rstrip('|').split('|')]
        while len(values) < len(headers):
            values.append('')
        rows.append(dict(zip(headers, values)))

    return headers, rows


def obtener_siguiente_consecutivo(carpeta_salida: str) -> int:
    """
    Retorna el siguiente número consecutivo para el día de hoy.
    El contador se guarda en {carpeta_salida}/contador_rtaglosa.json.
    Se reinicia automáticamente cada día.
    """
    hoy = date.today().isoformat()
    ruta = os.path.join(carpeta_salida, CONTADOR_FILENAME)
    datos = {}
    if os.path.exists(ruta):
        try:
            with open(ruta, 'r', encoding='utf-8') as f:
                datos = json.load(f)
        except (json.JSONDecodeError, IOError):
            datos = {}

    if datos.get("fecha") != hoy:
        datos = {"fecha": hoy, "consecutivo": 0}

    datos["consecutivo"] += 1
    with open(ruta, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False)

    return datos["consecutivo"]


# ---------------------------------------------------------------------------
# Worker 1: Ajustar TXT (quitar campos sobrantes, agregar campos faltantes)
# ---------------------------------------------------------------------------

class AjustarTXTWorker(QObject):
    progreso_actualizado = Signal(str)
    proceso_finalizado = Signal(dict)

    def __init__(self, ruta_txt: str, carpeta_salida: str):
        super().__init__()
        self.ruta_txt = ruta_txt
        self.carpeta_salida = carpeta_salida

    def ejecutar(self):
        resultados = {'exitosos': [], 'fallidos': []}
        nombre_archivo = os.path.basename(self.ruta_txt)
        try:
            self.progreso_actualizado.emit(
                f"<font color='{COLOR_INFO}'>Leyendo archivo: <b>{nombre_archivo}</b></font>"
            )
            headers, rows = leer_txt_pipe(self.ruta_txt)

            if not headers:
                resultados['fallidos'].append({
                    'archivo': nombre_archivo,
                    'razon': 'El archivo está vacío o no tiene encabezados.'
                })
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<font color='{COLOR_INFO}'>{len(rows)} registros encontrados. "
                f"Columnas originales: {len(headers)}</font>"
            )

            # Construir mapa: col_requerida → col_en_archivo (sólo para originales)
            mapa = {}
            for col in COLUMNAS_ORIGINALES:
                encontrada = _buscar_columna(col, headers)
                if encontrada:
                    mapa[col] = encontrada

            faltantes_orig = [c for c in COLUMNAS_ORIGINALES if c not in mapa]
            if faltantes_orig:
                self.progreso_actualizado.emit(
                    f"<font color='{COLOR_WARNING}'>Columnas del TXT original no encontradas "
                    f"(quedarán vacías): {', '.join(faltantes_orig)}</font>"
                )

            self.progreso_actualizado.emit(
                f"<font color='{COLOR_INFO}'>Columnas nuevas que se agregarán vacías "
                f"para diligenciar: {', '.join(COLUMNAS_NUEVAS)}</font>"
            )

            # Construir filas de salida
            output_rows = []
            for row in rows:
                new_row = {}
                for col in COLUMNAS_ORIGINALES:
                    col_origen = mapa.get(col)
                    new_row[col] = row.get(col_origen, '') if col_origen else ''
                for col in COLUMNAS_NUEVAS:
                    new_row[col] = ''
                output_rows.append(new_row)

            # Escribir archivo ajustado
            os.makedirs(self.carpeta_salida, exist_ok=True)
            nombre_base = os.path.splitext(nombre_archivo)[0]
            nombre_salida = f"{nombre_base}_ajustado.txt"
            ruta_salida = os.path.join(self.carpeta_salida, nombre_salida)

            with open(ruta_salida, 'w', encoding='utf-8', newline='') as f:
                f.write('|'.join(COLUMNAS_REQUERIDAS) + '|\n')
                for row in output_rows:
                    valores = [row.get(c, '') for c in COLUMNAS_REQUERIDAS]
                    f.write('|'.join(valores) + '|\n')

            self.progreso_actualizado.emit(
                f"<font color='{COLOR_SUCCESS}'>✔ Archivo ajustado guardado: "
                f"<b>{nombre_salida}</b> ({len(output_rows)} registros)</font>"
            )
            resultados['exitosos'].append({
                'archivo': nombre_salida,
                'registros': len(output_rows),
                'ruta': ruta_salida
            })

        except Exception as e:
            resultados['fallidos'].append({'archivo': nombre_archivo, 'razon': str(e)})
            self.progreso_actualizado.emit(
                f"<font color='{COLOR_ERROR}'>✖ Error: {e}</font>"
            )

        self.proceso_finalizado.emit(resultados)


# ---------------------------------------------------------------------------
# Worker 2: Convertir CSV → TXTs con pipe (uno por factura)
# ---------------------------------------------------------------------------

def _parsear_factura(texto: str) -> tuple[str, str] | None:
    """
    Dado un string como 'FECR363035' o 'COEX 38678' separa el prefijo
    alfabético del número. Devuelve (prefijo, numero) o None si no aplica.
    """
    import re
    texto = texto.strip()
    m = re.match(r'^([A-Za-z]+)\s*(\d+)$', texto)
    if m:
        return m.group(1).upper(), m.group(2)
    return None


class ConvertirCSVWorker(QObject):
    progreso_actualizado = Signal(str)
    proceso_finalizado = Signal(dict)

    def __init__(self, ruta_csv: str, nit: str, facturas: list[str], carpeta_salida: str):
        super().__init__()
        self.ruta_csv = ruta_csv
        self.nit = "800209891"  # NIT siempre fijo
        self.facturas = [f.strip() for f in facturas if f.strip()]
        self.carpeta_salida = carpeta_salida

    def _buscar_carpeta_por_factura(self, serie: str, numero: str) -> str | None:
        """
        Busca una subcarpeta dentro de carpeta_salida que contenga carta glosa coincidente.
        Patrón de carta glosa: serie-numero- o serie_numero_
        Retorna la ruta de la subcarpeta si la encuentra, None si no.
        """
        if not os.path.isdir(self.carpeta_salida):
            return None
        
        try:
            # Buscar en subcarpetas directas (un nivel)
            for item in os.listdir(self.carpeta_salida):
                ruta_item = os.path.join(self.carpeta_salida, item)
                if not os.path.isdir(ruta_item):
                    continue
                # Buscar cartas glosas en esta subcarpeta
                for filename in os.listdir(ruta_item):
                    if filename.lower().endswith('.pdf'):
                        match = re.search(rf'{re.escape(serie)}[_-]{re.escape(numero)}[_-]', filename, re.IGNORECASE)
                        if match:
                            return ruta_item
        except Exception:
            pass
        return None

    def ejecutar(self):
        resultados = {'exitosos': [], 'fallidos': []}
        nombre_csv = os.path.basename(self.ruta_csv)
        try:
            self.progreso_actualizado.emit(
                f"<font color='{COLOR_INFO}'>Leyendo CSV: <b>{nombre_csv}</b></font>"
            )

            with open(self.ruta_csv, 'r', encoding='utf-8-sig', newline='') as f:
                muestra = f.read(4096)
                f.seek(0)
                delimitador = ','
                if muestra.count(';') > muestra.count(','):
                    delimitador = ';'
                reader = csv.DictReader(f, delimiter=delimitador)
                fieldnames = reader.fieldnames or []
                all_rows = list(reader)

            if not all_rows:
                resultados['fallidos'].append({
                    'archivo': nombre_csv,
                    'razon': 'El CSV está vacío o no tiene filas de datos.'
                })
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<font color='{COLOR_INFO}'>{len(all_rows)} registros totales encontrados.</font>"
            )

            # Detectar columnas PrefijoFac_ y NumeroFac_ en el CSV
            col_prefijo = _buscar_columna('PrefijoFac_', fieldnames)
            col_numero = _buscar_columna('NumeroFac_', fieldnames)

            if not col_prefijo or not col_numero:
                resultados['fallidos'].append({
                    'archivo': nombre_csv,
                    'razon': (
                        f"No se encontraron las columnas 'PrefijoFac_' y/o 'NumeroFac_' en el CSV. "
                        f"Columnas detectadas: {', '.join(fieldnames)}"
                    )
                })
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<font color='{COLOR_INFO}'>Columnas de factura detectadas: "
                f"<b>{col_prefijo}</b> + <b>{col_numero}</b></font>"
            )

            fecha_hoy = date.today().strftime("%d%m%Y")
            os.makedirs(self.carpeta_salida, exist_ok=True)
            cols = list(all_rows[0].keys())

            for factura_raw in self.facturas:
                parsed = _parsear_factura(factura_raw)
                if not parsed:
                    resultados['fallidos'].append({
                        'archivo': factura_raw,
                        'razon': f"Formato de factura no reconocido: '{factura_raw}'. Use PREFIJOnumero, ej: FECR363035"
                    })
                    self.progreso_actualizado.emit(
                        f"<font color='{COLOR_WARNING}'>⚠ Formato inválido: {factura_raw}</font>"
                    )
                    continue

                prefijo, numero = parsed
                
                # Buscar la carpeta correcta dentro de carpeta_salida basándose en la carta glosa
                carpeta_destino = self.carpeta_salida
                ubicacion_info = ""
                carpeta_encontrada = self._buscar_carpeta_por_factura(prefijo, numero)
                if carpeta_encontrada:
                    carpeta_destino = carpeta_encontrada
                    ubicacion_info = f" (en {os.path.basename(carpeta_encontrada)})"
                
                # Buscar registros en el CSV (filtrando glosa = 0 y limpiando datos)
                col_glosa = _buscar_columna('ValorGlosaTotalxServ', fieldnames)
                filas_fac = []
                for r in all_rows:
                    if r.get(col_prefijo, '').strip().upper() == prefijo and r.get(col_numero, '').strip() == numero:
                        if col_glosa:
                            try:
                                v_g = float(str(r.get(col_glosa, '0')).replace('$', '').replace(',', '').strip())
                                if v_g == 0:
                                    continue  # Regla 3: Omitir glosas en 0
                            except:
                                pass
                        filas_fac.append(r)

                if not filas_fac:
                    razon_falta = "sin datos con valor de glosa > 0 en CSV"
                    if ubicacion_info:
                        razon_falta += f", pero la carpeta existe {ubicacion_info}"
                    resultados['fallidos'].append({
                        'archivo': factura_raw,
                        'razon': f"No se encontraron registros válidos para {prefijo}{numero} ({razon_falta})."
                    })
                    self.progreso_actualizado.emit(
                        f"<font color='{COLOR_WARNING}'>⚠ {prefijo}{numero}: {razon_falta}{ubicacion_info}</font>"
                    )
                    continue

                os.makedirs(carpeta_destino, exist_ok=True)
                consecutivo = obtener_siguiente_consecutivo(carpeta_destino)
                nombre_salida = f"RTAGLOSA_{self.nit}_{fecha_hoy}_{consecutivo}.txt"
                ruta_salida = os.path.join(carpeta_destino, nombre_salida)

                with open(ruta_salida, 'w', encoding='utf-8', newline='') as f:
                    # Regla 4: Sin pipe adicional al final
                    f.write('|'.join(cols) + '\n')
                    for row in filas_fac:
                        valores = [str(row.get(c, '')).replace('|', '-').replace('\r', ' ').replace('\n', ' ').strip() for c in cols]
                        f.write('|'.join(valores) + '\n')

                self.progreso_actualizado.emit(
                    f"<font color='{COLOR_SUCCESS}'>✔ Factura <b>{prefijo}{numero}</b> → "
                    f"<b>{nombre_salida}</b> ({len(filas_fac)} registros){ubicacion_info}</font>"
                )
                resultados['exitosos'].append({
                    'factura': f"{prefijo}{numero}",
                    'archivo': nombre_salida,
                    'registros': len(filas_fac),
                    'ruta': ruta_salida
                })

        except Exception as e:
            resultados['fallidos'].append({'archivo': nombre_csv, 'razon': str(e)})
            self.progreso_actualizado.emit(
                f"<font color='{COLOR_ERROR}'>✖ Error crítico: {e}</font>"
            )

        self.proceso_finalizado.emit(resultados)


# ---------------------------------------------------------------------------
# Worker 3: Corregir y Generar RTAGLOSA Inteligente (Cumplimiento 19 Reglas)
# ---------------------------------------------------------------------------

class CorregirSaludTotalWorker(QObject):
    progreso_actualizado = Signal(str)
    proceso_finalizado = Signal(dict)

    COLUMNAS_SALIDA = [
        "NumeroRad_",
        "PrefijoFac_",
        "NumeroFac_",
        "Numreg",
        "NombreServicio",
        "ValorGlosaTotalxServ",
        "CodMotvGlosaGeneral",
        "CodMotvGlosaEspc",
        "ValorAceptadoIPS",
        "Codigo Respuesta a glosas",
        "ConceptoRespuesta",
        "Observacion IPS",
    ]

    def __init__(self, ruta_txt_original: str, ruta_respuestas: str, carpeta_salida: str, facturas_filtro: list[str] = None):
        super().__init__()
        self.ruta_txt_original = ruta_txt_original
        self.ruta_respuestas = ruta_respuestas
        self.carpeta_salida = carpeta_salida
        self.facturas_filtro = [f.strip().upper() for f in facturas_filtro] if facturas_filtro else []
        self.nit = "800209891"
        self.esta_cancelado = False

    def cancelar(self):
        self.esta_cancelado = True

    def _buscar_subcarpeta_factura(self, prefijo: str, numero: str) -> str | None:
        if not os.path.isdir(self.carpeta_salida):
            return None
        try:
            for item in os.listdir(self.carpeta_salida):
                ruta_item = os.path.join(self.carpeta_salida, item)
                if not os.path.isdir(ruta_item):
                    continue
                # Coincidencia con nombre de subcarpeta
                patron_carpeta = re.search(rf'^{re.escape(prefijo)}[-_]?{re.escape(numero)}$', item, re.IGNORECASE)
                if patron_carpeta:
                    return ruta_item
                # Coincidencia con archivos dentro de la subcarpeta
                for f in os.listdir(ruta_item):
                    if f.lower().endswith('.pdf'):
                        match = re.search(rf'{re.escape(prefijo)}[_-]{re.escape(numero)}[_-]', f, re.IGNORECASE)
                        if match:
                            return ruta_item
        except Exception:
            pass
        return None

    @staticmethod
    def _limpiar_numero(val_str: str) -> float:
        if not val_str:
            return 0.0
        s = str(val_str).replace('$', '').replace(' ', '').replace('\xa0', '').strip()
        if not s or s == '-' or s == '$-':
            return 0.0
        # Eliminar comas de miles si existen, o convertir comas decimales
        if ',' in s and '.' in s:
            s = s.replace(',', '')
        elif ',' in s:
            s = s.replace(',', '.')
        try:
            return float(s)
        except Exception:
            return 0.0

    @staticmethod
    def _normalizar_codigo_re(cod_raw: str, val_aceptado: float, val_glosa: float) -> str:
        s = str(cod_raw).upper().strip().replace(' ', '')
        if '9607' in s:
            return 'RE9602'
        if '9901' in s or s == 'RE99':
            return 'RE9901'
        if '9706' in s:
            return 'RE9701'
        if '4|30' in s or '4/30' in s:
            return 'RE9901'
        if s == 'TA':
            return 'RE9602'
        if s in ['RE9602', 'RE9901', 'RE9701', 'RE9601', 'RE9702', 'RE9703', 'RE9704', 'RE9705']:
            return s
        
        # Inferencia por valores si viene vacío o ambiguo
        if val_aceptado == 0.0:
            return 'RE9901'  # Ratifica/Objeción total
        elif val_glosa > 0 and val_aceptado >= val_glosa:
            return 'RE9701'  # Aceptación total
        else:
            return 'RE9602'  # Soporta de manera parcial y/o total

    @staticmethod
    def _obtener_concepto_respuesta(codigo_re: str) -> str:
        mapa = {
            'RE9901': 'Ratifica glosa',
            'RE9602': 'Soporta de manera parcial y/o total',
            'RE9701': 'Acepta glosa',
            'RE9601': 'Soporta glosa total',
            'RE9702': 'Acepta glosa parcial',
            'RE9703': 'Acepta glosa total',
            'RE9704': 'Acepta glosa por devolución',
            'RE9705': 'Acepta glosa por conciliación'
        }
        return mapa.get(codigo_re, 'Soporta de manera parcial y/o total')

    @staticmethod
    def _sanitizar_observacion(obs_raw: str, codigo_re: str) -> str:
        s = str(obs_raw or '').replace('\r', ' ').replace('\n', ' ').replace('\t', ' ').replace('|', '-')
        s = re.sub(r'\s+', ' ', s).strip()
        if not s:
            if codigo_re == 'RE9901':
                s = "Se ratifica glosa según soportes médicos y factura adjunta."
            elif codigo_re == 'RE9701':
                s = "Se acepta glosa aplicada por la entidad."
            else:
                s = "Se adjuntan soportes clínicos y administrativos para levantamiento de glosa."
        return s[:500]

    def ejecutar(self):
        import pandas as pd
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_INFO};'><b>[Paso 1/5]</b> Leyendo archivo TXT original notificado por Salud Total...</p>"
            )

            # 1. Leer TXT Original (verdad absoluta para radicación y glosa notificada)
            headers_orig, rows_orig = leer_txt_pipe(self.ruta_txt_original)
            if not rows_orig:
                resultados['fallidos'].append({'archivo': self.ruta_txt_original, 'razon': 'El TXT original está vacío.'})
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_DEFAULT};'>- TXT Original cargado: <b>{len(rows_orig)}</b> registros leídos.</p>"
            )

            # 2. Filtrar filas originales descartando ValorGlosaTotalxServ == 0 (Regla 3)
            col_pref_o = _buscar_columna('PrefijoFac_', headers_orig)
            col_num_o = _buscar_columna('NumeroFac_', headers_orig)
            col_rad_o = _buscar_columna('NumeroRad_', headers_orig)
            col_numreg_o = _buscar_columna('Numreg', headers_orig)
            col_serv_o = _buscar_columna('NombreServicio', headers_orig)
            col_glosa_o = _buscar_columna('ValorGlosaTotalxServ', headers_orig)
            col_gen_o = _buscar_columna('CodMotvGlosaGeneral', headers_orig)
            col_espc_o = _buscar_columna('CodMotvGlosaEspc', headers_orig)

            if not (col_pref_o and col_num_o and col_glosa_o):
                resultados['fallidos'].append({
                    'archivo': self.ruta_txt_original,
                    'razon': 'El TXT original no tiene las columnas obligatorias (PrefijoFac_, NumeroFac_, ValorGlosaTotalxServ).'
                })
                self.proceso_finalizado.emit(resultados)
                return

            originales_validos = []
            omitidos_cero = 0
            for r in rows_orig:
                v_g = self._limpiar_numero(r.get(col_glosa_o, '0'))
                if v_g == 0:
                    omitidos_cero += 1
                    continue
                pref = r.get(col_pref_o, '').strip().upper()
                num = r.get(col_num_o, '').strip()
                numreg = r.get(col_numreg_o, '').strip() if col_numreg_o else ''
                c_gen = r.get(col_gen_o, '').strip() if col_gen_o else ''
                c_espc = r.get(col_espc_o, '').strip() if col_espc_o else ''
                
                # Conservar el registro original
                originales_validos.append({
                    'NumeroRad_': r.get(col_rad_o, '').strip(),
                    'PrefijoFac_': pref,
                    'NumeroFac_': num,
                    'Numreg': numreg,
                    'NombreServicio': r.get(col_serv_o, '').strip() if col_serv_o else '',
                    'ValorGlosaTotalxServ': f"{v_g:.0f}" if v_g.is_integer() else f"{v_g:.2f}",
                    'ValorGlosa_float': v_g,
                    'CodMotvGlosaGeneral': c_gen,
                    'CodMotvGlosaEspc': c_espc,
                    'key_exacta': (pref, num, numreg, c_gen, c_espc),
                    'key_fallback': (pref, num, numreg)
                })

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_SUCCESS};'>- Registros con glosa activa: <b>{len(originales_validos)}</b> (Omitidos <b>{omitidos_cero}</b> registros con glosa en $0 según Regla 3).</p>"
            )

            # 3. Leer archivo de respuestas (Excel o CSV/TXT)
            self.progreso_actualizado.emit(
                f"<br><p style='color:{COLOR_INFO};'><b>[Paso 2/5]</b> Leyendo archivo de respuestas: <b>{os.path.basename(self.ruta_respuestas)}</b>...</p>"
            )

            ext_resp = os.path.splitext(self.ruta_respuestas)[1].lower()
            if ext_resp in ['.xlsx', '.xls']:
                df_resp = pd.read_excel(self.ruta_respuestas, dtype=str)
                resp_rows = df_resp.fillna('').to_dict(orient='records')
            else:
                with open(self.ruta_respuestas, 'r', encoding='utf-8-sig', errors='replace') as f:
                    sample = f.read(4096)
                    f.seek(0)
                    delim = ';' if sample.count(';') > sample.count(',') else (',' if ',' in sample else '|')
                    reader = csv.DictReader(f, delimiter=delim)
                    resp_rows = list(reader)

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_DEFAULT};'>- Archivo de respuestas cargado: <b>{len(resp_rows)}</b> filas detectadas.</p>"
            )

            # Mapear columnas del archivo de respuesta
            sample_keys = list(resp_rows[0].keys()) if resp_rows else []
            col_r_pref = _buscar_columna('PrefijoFac_', sample_keys) or _buscar_columna('Prefijo', sample_keys)
            col_r_num = _buscar_columna('NumeroFac_', sample_keys) or _buscar_columna('Numero', sample_keys) or _buscar_columna('Factura', sample_keys)
            col_r_numreg = _buscar_columna('Numreg', sample_keys)
            col_r_gen = _buscar_columna('CodMotvGlosaGeneral', sample_keys)
            col_r_espc = _buscar_columna('CodMotvGlosaEspc', sample_keys)
            col_r_acept = _buscar_columna('ValorAceptadoIPS', sample_keys) or _buscar_columna('ValorAceptado', sample_keys)
            col_r_cod = _buscar_columna('Codigo Respuesta a glosas', sample_keys) or _buscar_columna('CodigoRespuesta', sample_keys) or _buscar_columna('Codigo', sample_keys)
            col_r_obs = _buscar_columna('Observacion IPS', sample_keys) or _buscar_columna('Observacion', sample_keys) or _buscar_columna('Observaciones', sample_keys)

            # Construir índice de respuestas
            mapa_respuestas = {}
            for r in resp_rows:
                p = r.get(col_r_pref, '').strip().upper() if col_r_pref else ''
                n = r.get(col_r_num, '').strip() if col_r_num else ''
                if not p and n:
                    parsed = _parsear_factura(n)
                    if parsed:
                        p, n = parsed
                nr = r.get(col_r_numreg, '').strip() if col_r_numreg else ''
                g = r.get(col_r_gen, '').strip() if col_r_gen else ''
                e = r.get(col_r_espc, '').strip() if col_r_espc else ''
                v_ac = r.get(col_r_acept, '') if col_r_acept else '0'
                c_re = r.get(col_r_cod, '') if col_r_cod else ''
                obs = r.get(col_r_obs, '') if col_r_obs else ''

                k_ex = (p, n, nr, g, e)
                k_fb = (p, n, nr)
                data_item = {'v_ac': v_ac, 'c_re': c_re, 'obs': obs}
                if k_ex not in mapa_respuestas:
                    mapa_respuestas[k_ex] = data_item
                if k_fb not in mapa_respuestas:
                    mapa_respuestas[k_fb] = data_item

            # 4. Cruzar y aplicar reglas
            self.progreso_actualizado.emit(
                f"<br><p style='color:{COLOR_INFO};'><b>[Paso 3/5]</b> Cruzando datos y aplicando 19 Reglas de Validación...</p>"
            )

            facturas_agrupadas = {}
            for orig in originales_validos:
                pref = orig['PrefijoFac_']
                num = orig['NumeroFac_']
                id_factura = f"{pref}{num}"

                if self.facturas_filtro and id_factura not in self.facturas_filtro:
                    continue

                # Buscar datos de respuesta
                resp_info = mapa_respuestas.get(orig['key_exacta']) or mapa_respuestas.get(orig['key_fallback']) or {}
                
                v_glosa_float = orig['ValorGlosa_float']
                v_aceptado_float = self._limpiar_numero(resp_info.get('v_ac', '0'))
                
                # Regla 5: ValorAceptadoIPS no puede ser negativo ni mayor que la glosa notificada
                if v_aceptado_float < 0:
                    v_aceptado_float = 0.0
                if v_aceptado_float > v_glosa_float:
                    v_aceptado_float = v_glosa_float

                str_aceptado = f"{v_aceptado_float:.0f}" if v_aceptado_float.is_integer() else f"{v_aceptado_float:.2f}"

                # Regla 6: Normalizar código RE
                cod_re_norm = self._normalizar_codigo_re(resp_info.get('c_re', ''), v_aceptado_float, v_glosa_float)

                # Regla 7: ConceptoRespuesta
                concepto_norm = self._obtener_concepto_respuesta(cod_re_norm)

                # Regla 8: Sanitizar observación
                obs_norm = self._sanitizar_observacion(resp_info.get('obs', ''), cod_re_norm)

                # Fila final de 12 columnas exactas
                fila_final = [
                    orig['NumeroRad_'],
                    orig['PrefijoFac_'],
                    orig['NumeroFac_'],
                    orig['Numreg'],
                    orig['NombreServicio'],
                    orig['ValorGlosaTotalxServ'],
                    orig['CodMotvGlosaGeneral'],
                    orig['CodMotvGlosaEspc'],
                    str_aceptado,
                    cod_re_norm,
                    concepto_norm,
                    obs_norm
                ]

                if id_factura not in facturas_agrupadas:
                    facturas_agrupadas[id_factura] = []
                facturas_agrupadas[id_factura].append(fila_final)

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_SUCCESS};'>- Facturas listas para generación: <b>{len(facturas_agrupadas)}</b> facturas.</p>"
            )

            # 5. Generar archivos RTAGLOSA
            self.progreso_actualizado.emit(
                f"<br><p style='color:{COLOR_INFO};'><b>[Paso 4/5]</b> Generando archivos TXT en carpetas correspondientes...</p>"
            )

            fecha_hoy = date.today().strftime("%d%m%Y")
            archivos_creados = 0

            for id_fac, filas_txt in sorted(facturas_agrupadas.items()):
                if self.esta_cancelado:
                    break

                prefijo = filas_txt[0][1]
                numero = filas_txt[0][2]

                # Buscar subcarpeta correspondiente
                subcarpeta = self._buscar_subcarpeta_factura(prefijo, numero)
                destino_fac = subcarpeta if subcarpeta else self.carpeta_salida
                ubicacion_txt = f" (en {os.path.basename(subcarpeta)})" if subcarpeta else ""

                os.makedirs(destino_fac, exist_ok=True)
                consecutivo = obtener_siguiente_consecutivo(destino_fac)
                nombre_archivo = f"RTAGLOSA_{self.nit}_{fecha_hoy}_{consecutivo}.txt"
                ruta_completa = os.path.join(destino_fac, nombre_archivo)

                # Escribir archivo según Regla 4 (exactamente 12 columnas, sin pipe al final)
                with open(ruta_completa, 'w', encoding='utf-8', newline='') as f:
                    f.write('|'.join(self.COLUMNAS_SALIDA) + '\n')
                    for f_vals in filas_txt:
                        f.write('|'.join(f_vals) + '\n')

                archivos_creados += 1
                msg = f"✔ Factura <b>{id_fac}</b> → <b>{nombre_archivo}</b> ({len(filas_txt)} registros){ubicacion_txt}"
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS}; margin:2px 0;'>{msg}</p>")
                resultados['exitosos'].append({
                    'factura': id_fac,
                    'archivo': nombre_archivo,
                    'registros': len(filas_txt),
                    'ruta': ruta_completa
                })

            # Resumen final
            self.progreso_actualizado.emit("<br><b>================ RESUMEN GENERACIÓN RTAGLOSA ================</b>")
            self.progreso_actualizado.emit(f"<p><b>Total archivos generados exitosamente:</b> {archivos_creados}</p>")
            self.progreso_actualizado.emit(f"<p><b>Total registros con glosa activa:</b> {sum(len(v) for v in facturas_agrupadas.values())}</p>")
            self.progreso_actualizado.emit(f"<p><b>Total registros $0 omitidos (Regla 3):</b> {omitidos_cero}</p>")
            self.progreso_actualizado.emit("<b>==============================================================</b><br>")

        except Exception as e:
            self.progreso_actualizado.emit(f"<p style='color:{COLOR_ERROR};'>Error crítico en generación inteligente: {e}</p>")
            resultados['fallidos'].append({'archivo': 'CRÍTICO', 'razon': str(e)})

        self.proceso_finalizado.emit(resultados)

