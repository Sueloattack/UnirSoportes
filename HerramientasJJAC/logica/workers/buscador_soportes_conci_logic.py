# logica/workers/buscador_soportes_conci_logic.py
import os
import shutil
import re
import threading
from datetime import datetime, date
from queue import Queue, Empty
from concurrent.futures import ThreadPoolExecutor, as_completed
from PySide6.QtCore import QObject, Signal

# --- COLORES OPTIMIZADOS PARA DARK MODE ---
COLOR_INFO = "#5DADE2"      # Azul claro
COLOR_SUCCESS = "#2ECC71"   # Verde brillante
COLOR_WARNING = "#F39C12"   # Naranja
COLOR_ERROR = "#E74C3C"     # Rojo claro
COLOR_DEFAULT = "#ECF0F1"   # Blanco roto

ETAPAS_ORDEN = ("NU", "R2", "R3", "CO")
PRIORIDAD_ETAPA = {"NU": 1, "R2": 2, "R3": 3, "CO": 4}

MESES_ES = {
    "ENERO": 1,
    "FEBRERO": 2,
    "MARZO": 3,
    "ABRIL": 4,
    "MAYO": 5,
    "JUNIO": 6,
    "JULIO": 7,
    "AGOSTO": 8,
    "SEPTIEMBRE": 9,
    "SETIEMBRE": 9,
    "OCTUBRE": 10,
    "NOVIEMBRE": 11,
    "DICIEMBRE": 12,
}

SERIES_CONOCIDAS = {"FECR", "FCR", "COEX", "FERR", "FERD"}

CARPETAS_IGNORAR = {
    ".git",
    "$recycle.bin",
    "@recycle",
    "system volume information",
    "__pycache__",
    "temp",
    "tmp",
}


class BuscadorSoportesConciWorker(QObject):
    log_generado = Signal(str)
    progreso_actualizado = Signal(str, float)
    proceso_finalizado = Signal()

    def __init__(self, facturas_con_serie: list[str], dir_busqueda: str, dir_destino: str):
        super().__init__()
        self.facturas_con_serie = facturas_con_serie
        self.dir_busqueda = dir_busqueda
        self.dir_destino = dir_destino
        self.esta_cancelado = False
        self.exitos_lista = []
        self.fallos_lista = []
        self._estado_lock = threading.Lock()
        self._facturas_completadas = 0
        self._total_facturas = 0

    def _log(self, mensaje: str, color: str = COLOR_DEFAULT):
        self.log_generado.emit(f"<p style='color:{color}; margin-top:0; margin-bottom:0;'>{mensaje}</p>")

    def _normalizar_factura(self, factura_input: str) -> tuple[str, str] | None:
        match = re.match(r"([a-zA-Z]+)[\s\-_]*(\d+)", factura_input.strip())
        if not match:
            return None
        serie, numero_factura = match.groups()
        return serie.upper(), numero_factura

    def _calcular_max_workers(self, total_facturas: int) -> int:
        if total_facturas <= 1:
            return 1
        return min(12, max(2, min(total_facturas, os.cpu_count() or 4)))

    def _registrar_exito(self, mensaje: str):
        with self._estado_lock:
            self.exitos_lista.append(mensaje)

    def _registrar_fallo(self, mensaje: str):
        with self._estado_lock:
            self.fallos_lista.append(mensaje)

    def _marcar_factura_completada(self, factura_limpia: str):
        with self._estado_lock:
            self._facturas_completadas += 1
            completadas = self._facturas_completadas
            total = self._total_facturas or 1
        porcentaje = 40.0 + ((completadas / total) * 60.0)
        self.progreso_actualizado.emit(f"Procesadas {completadas}/{total}: {factura_limpia}", porcentaje)

    def _es_carpeta_fecha_o_anio(self, nombre: str) -> bool:
        limpio = nombre.strip()
        if re.fullmatch(r"\d{4}", limpio) and 1990 <= int(limpio) <= 2100:
            return True
        if re.fullmatch(r"\d{1,2}[.\-_/]\d{1,2}[.\-_/]\d{2,4}", limpio):
            return True
        if re.fullmatch(r"\d{4}[.\-_/]\d{1,2}[.\-_/]\d{1,2}", limpio):
            return True
        return False

    def _escanear_directorios_concurrente(self, ruta_raiz: str, max_hilos: int = 16) -> tuple[dict, dict]:
        """
        Indexa carpetas de forma concurrente por cualquier identificador numérico
        contenido en el nombre (ej: '355461', '355461 NO RADICAR', '350450NO RADICAR',
        'FECR355461', '355461 R2'), excluyendo la carpeta destino y carpetas de fecha/año.
        """
        cola = Queue()
        cola.put(ruta_raiz)

        indice_por_numero: dict[str, list[tuple[str, str]]] = {}
        indice_por_nombre: dict[str, list[str]] = {}
        lock_indice = threading.Lock()

        carpetas_encontradas = [0]
        lock_contador = threading.Lock()

        hilos_activos = [0]
        lock_activos = threading.Lock()
        evento_terminar = threading.Event()

        dir_destino_norm = os.path.normpath(self.dir_destino).lower() if self.dir_destino else ""

        def worker():
            while not self.esta_cancelado and not evento_terminar.is_set():
                try:
                    dir_actual = cola.get(timeout=0.2)
                except Empty:
                    with lock_activos:
                        if hilos_activos[0] == 0 and cola.empty():
                            evento_terminar.set()
                            return
                    continue

                with lock_activos:
                    hilos_activos[0] += 1

                try:
                    subdirectorios = []
                    with os.scandir(dir_actual) as it:
                        for entry in it:
                            if self.esta_cancelado:
                                break
                            try:
                                if not entry.is_dir(follow_symlinks=False):
                                    continue
                                nombre = entry.name
                                nombre_lower = nombre.lower()
                                if nombre_lower in CARPETAS_IGNORAR or nombre_lower.startswith("."):
                                    continue

                                ruta_completa = entry.path
                                ruta_norm = os.path.normpath(ruta_completa).lower()
                                if dir_destino_norm and (
                                    ruta_norm == dir_destino_norm
                                    or ruta_norm.startswith(dir_destino_norm + os.sep)
                                ):
                                    continue

                                subdirectorios.append(ruta_completa)

                                if self._es_carpeta_fecha_o_anio(nombre):
                                    continue

                                nums = set(re.findall(r"\d{3,}", nombre))
                                with lock_indice:
                                    for num in nums:
                                        indice_por_numero.setdefault(num, []).append((nombre, ruta_completa))
                                    indice_por_nombre.setdefault(nombre.upper(), []).append(ruta_completa)
                            except (PermissionError, FileNotFoundError, OSError):
                                continue

                    for sub in subdirectorios:
                        cola.put(sub)

                    with lock_contador:
                        carpetas_encontradas[0] += len(subdirectorios)
                        total = carpetas_encontradas[0]

                    if total > 0 and total % 400 == 0:
                        progreso_est = min(40.0, total / 200.0)
                        self.progreso_actualizado.emit(f"Indexando carpetas... ({total} revisadas)", progreso_est)
                except (PermissionError, FileNotFoundError, OSError):
                    pass
                finally:
                    with lock_activos:
                        hilos_activos[0] -= 1
                    cola.task_done()

        num_hilos = min(max_hilos, 16)
        threads = []
        for i in range(num_hilos):
            t = threading.Thread(target=worker, daemon=True, name=f"conci-scanner-{i}")
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        return indice_por_numero, indice_por_nombre

    def _detectar_etapa_explicita(self, ruta_carpeta: str) -> str | None:
        """Detecta si el nombre de la carpeta o sus carpetas padre indican explícitamente NU, R2, R3 o CO."""
        try:
            rel = os.path.relpath(ruta_carpeta, self.dir_busqueda)
        except ValueError:
            rel = ruta_carpeta

        partes = [p.upper() for p in re.split(r"[\\/]+", rel) if p]
        # Revisar desde la carpeta más específica hacia arriba
        for parte in reversed(partes):
            if re.search(r"(?<![A-Z0-9])(CONCILIACI[OÓ]N|CONCI|CO)(?![A-Z0-9])", parte):
                return "CO"
            if re.search(r"(?<![A-Z0-9])(R3|RAT3|RATIFICADA\s*3)(?![A-Z0-9])", parte):
                return "R3"
            if re.search(r"(?<![A-Z0-9])(R2|RAT2|RATIFICADA\s*2)(?![A-Z0-9])", parte):
                return "R2"
            if re.search(r"(?<![A-Z0-9])(NU|NUEVA)(?![A-Z0-9])", parte):
                return "NU"
        return None

    def _extraer_fecha_de_ruta(self, ruta_carpeta: str) -> tuple[date | None, bool]:
        """
        Extrae la fecha de los segmentos de la ruta relativa (ej. 2026/1.ENERO/28.01.2026/355461).
        Retorna (fecha, es_fecha_exacta).
        """
        try:
            rel = os.path.relpath(ruta_carpeta, self.dir_busqueda)
        except ValueError:
            rel = ruta_carpeta

        partes = [p.strip() for p in re.split(r"[\\/]+", rel) if p.strip()]

        # 1. Buscar fecha completa (DD.MM.YYYY o YYYY-MM-DD) de lo más específico a lo más general
        for parte in reversed(partes):
            m_dmy = re.search(r"(?<!\d)(\d{1,2})[.\-_/](\d{1,2})[.\-_/](\d{4})(?!\d)", parte)
            if m_dmy:
                d, m, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
                if 2000 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
                    try:
                        return date(y, m, d), True
                    except ValueError:
                        pass

            m_ymd = re.search(r"(?<!\d)(\d{4})[.\-_/](\d{1,2})[.\-_/](\d{1,2})(?!\d)", parte)
            if m_ymd:
                y, m, d = int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3))
                if 2000 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
                    try:
                        return date(y, m, d), True
                    except ValueError:
                        pass

        # 2. Fallback: buscar año y mes en los segmentos de la ruta
        anio = None
        mes = None
        for parte in partes:
            parte_up = parte.upper()
            if anio is None and re.fullmatch(r"20\d{2}", parte_up):
                anio = int(parte_up)
            if mes is None:
                for nombre_mes, num_mes in MESES_ES.items():
                    if nombre_mes in parte_up:
                        mes = num_mes
                        break

        if anio and mes:
            return date(anio, mes, 1), False
        if anio:
            return date(anio, 1, 1), False

        return None, False

    def _obtener_mtime_referencia(self, ruta_carpeta: str) -> datetime:
        """Obtiene la fecha de modificación más representativa (de los PDFs internos o la carpeta)."""
        mtimes = []
        try:
            with os.scandir(ruta_carpeta) as it:
                for entry in it:
                    if entry.is_file() and entry.name.lower().endswith(".pdf"):
                        try:
                            mtimes.append(entry.stat().st_mtime)
                        except OSError:
                            continue
        except OSError:
            pass

        if mtimes:
            return datetime.fromtimestamp(min(mtimes))

        try:
            return datetime.fromtimestamp(os.path.getmtime(ruta_carpeta))
        except OSError:
            return datetime.max

    def _carpeta_corresponde_a_serie(self, nombre_carpeta: str, ruta_carpeta: str, serie: str, numero: str) -> bool:
        """Evita mezclar carpetas que pertenecen claramente a otra serie con el mismo número."""
        if not serie:
            return True

        serie_up = serie.upper()

        # Verificar prefijo de serie en el nombre de la carpeta (ej: COEX355461 vs FECR355461)
        m_prefijo = re.search(rf"([A-Z]{{2,6}})[\s\-_]*{re.escape(numero)}(?!\d)", nombre_carpeta.upper())
        if m_prefijo:
            prefijo_encontrado = m_prefijo.group(1)
            if prefijo_encontrado in SERIES_CONOCIDAS and prefijo_encontrado != serie_up:
                return False

        # Verificar PDFs internos: si hay archivos con otra serie conocida y ninguno con la serie buscada, descartar
        try:
            pdfs = [
                f.upper()
                for f in os.listdir(ruta_carpeta)
                if f.lower().endswith(".pdf") and os.path.isfile(os.path.join(ruta_carpeta, f))
            ]
        except OSError:
            return False

        if not pdfs:
            return False

        tiene_serie_buscada = any(
            re.search(rf"(?<![A-Z]){re.escape(serie_up)}[\s\-_]*{re.escape(numero)}(?!\d)", pdf)
            for pdf in pdfs
        )
        if tiene_serie_buscada:
            return True

        otras_series = SERIES_CONOCIDAS - {serie_up}
        tiene_otra_serie = any(
            any(re.search(rf"(?<![A-Z]){re.escape(otra)}[\s\-_]*{re.escape(numero)}(?!\d)", pdf) for otra in otras_series)
            for pdf in pdfs
        )
        if tiene_otra_serie:
            return False

        return True

    def _ordenar_y_etiquetar_carpetas(self, candidatos: list[tuple[str, str]]) -> list[dict]:
        """
        Ordena todas las carpetas encontradas cronológicamente (NU -> R2 -> R3 -> CO)
        y asigna a cada una su etiqueta de estado y fecha de referencia.
        """
        registros = []
        for nombre, ruta in candidatos:
            etapa_explicita = self._detectar_etapa_explicita(ruta)
            fecha_ruta, es_exacta = self._extraer_fecha_de_ruta(ruta)
            mtime_ref = self._obtener_mtime_referencia(ruta)

            if fecha_ruta and es_exacta:
                fecha_orden = datetime(fecha_ruta.year, fecha_ruta.month, fecha_ruta.day)
                fecha_etiqueta = fecha_ruta.strftime("%d-%m-%Y")
            elif fecha_ruta:
                if mtime_ref != datetime.max and mtime_ref.year == fecha_ruta.year and mtime_ref.month == fecha_ruta.month:
                    fecha_orden = mtime_ref
                    fecha_etiqueta = mtime_ref.strftime("%d-%m-%Y")
                else:
                    fecha_orden = datetime(fecha_ruta.year, fecha_ruta.month, fecha_ruta.day)
                    fecha_etiqueta = fecha_ruta.strftime("%m-%Y")
            elif mtime_ref != datetime.max:
                fecha_orden = mtime_ref
                fecha_etiqueta = mtime_ref.strftime("%d-%m-%Y")
            else:
                fecha_orden = datetime.max
                fecha_etiqueta = ""

            registros.append({
                "nombre": nombre,
                "ruta": ruta,
                "etapa_explicita": etapa_explicita,
                "prioridad_etapa": PRIORIDAD_ETAPA.get(etapa_explicita, 99),
                "fecha_orden": fecha_orden,
                "mtime_ref": mtime_ref,
                "fecha_etiqueta": fecha_etiqueta,
            })

        registros.sort(
            key=lambda r: (r["fecha_orden"], r["prioridad_etapa"], r["mtime_ref"], r["ruta"].lower())
        )

        # Asignar etiqueta de etapa final en orden cronológico (NU, R2, R3, CO, ...)
        for idx, reg in enumerate(registros):
            if reg["etapa_explicita"]:
                etapa = reg["etapa_explicita"]
            elif idx < len(ETAPAS_ORDEN):
                etapa = ETAPAS_ORDEN[idx]
            else:
                etapa = f"ETAPA_{idx + 1:02d}"

            reg["orden_idx"] = idx + 1
            reg["etapa"] = etapa
            if reg["fecha_etiqueta"]:
                reg["nombre_subcarpeta"] = f"{idx + 1:02d}_{etapa}_{reg['fecha_etiqueta']}"
            else:
                reg["nombre_subcarpeta"] = f"{idx + 1:02d}_{etapa}"

        return registros

    def ejecutar(self):
        self._log("<b>Iniciando búsqueda de soportes CONCI...</b>", COLOR_INFO)
        self._log(f"Directorio de Búsqueda: {self.dir_busqueda}")
        self._log(f"Directorio de Destino: {self.dir_destino}")

        try:
            # 1. INDEXACIÓN CONCURRENTE DE CARPETAS
            self._log("Creando índice concurrente de carpetas...", COLOR_INFO)
            self.progreso_actualizado.emit("Indexando carpetas...", 0)

            indice_por_numero, indice_por_nombre = self._escanear_directorios_concurrente(self.dir_busqueda)

            if self.esta_cancelado:
                self._log("-> Cancelación solicitada durante la indexación.", COLOR_WARNING)
                self.proceso_finalizado.emit()
                return

            self._log(
                f"Se indexaron {len(indice_por_nombre)} nombres de carpetas ({len(indice_por_numero)} identificadores numéricos).",
                COLOR_SUCCESS,
            )

            facturas_validas = [factura.strip() for factura in self.facturas_con_serie if factura.strip()]
            self._total_facturas = len(facturas_validas)
            self._facturas_completadas = 0
            max_workers = self._calcular_max_workers(self._total_facturas)
            self._log(f"Se usarán hasta <b>{max_workers}</b> hilos de trabajo en CONCI.", COLOR_INFO)

            with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="conci-worker") as executor:
                futuros = {
                    executor.submit(self._procesar_factura_conci, factura, indice_por_numero, indice_por_nombre): factura
                    for factura in facturas_validas
                }
                for futuro in as_completed(futuros):
                    factura_limpia = futuros[futuro]
                    try:
                        futuro.result()
                    except Exception as e:
                        self._registrar_fallo(f"{factura_limpia} (error en hilo)")
                        self._log(f"<b>ERROR EN HILO {factura_limpia}:</b> {e}", COLOR_ERROR)

        except Exception as e:
            self._log(f"<b>ERROR CRÍTICO:</b> {e}", COLOR_ERROR)

        # RESUMEN
        self.progreso_actualizado.emit("Finalizado", 100)
        self._log("<br><b>--- RESUMEN ---</b>", COLOR_INFO)
        self._log(f"<b>Procesados con hallazgos ({len(self.exitos_lista)}):</b>", COLOR_SUCCESS)
        for item in self.exitos_lista:
            self._log(f"- {item}", COLOR_SUCCESS)

        self._log(f"<br><b>Sin hallazgos o errores ({len(self.fallos_lista)}):</b>", COLOR_WARNING)
        for item in self.fallos_lista:
            self._log(f"- {item}", COLOR_WARNING)

        self.proceso_finalizado.emit()

    def _procesar_factura_conci(self, factura_limpia: str, indice_por_numero: dict, indice_por_nombre: dict):
        try:
            if self.esta_cancelado:
                self._registrar_fallo(f"{factura_limpia} (cancelado)")
                return

            self._log(f"<br><b>Procesando: {factura_limpia}</b>", COLOR_INFO)
            normalizada = self._normalizar_factura(factura_limpia)
            if not normalizada:
                if factura_limpia.isdigit():
                    serie, numero_factura = "", factura_limpia
                else:
                    self._log(f"-> Formato inválido '{factura_limpia}'. Se espera SERIENUMERO.", COLOR_WARNING)
                    self._registrar_fallo(f"{factura_limpia} (formato inválido)")
                    return
            else:
                serie, numero_factura = normalizada

            # Reunir todas las carpetas candidatas y desduplicar por ruta normalizada
            candidatos_raw = list(indice_por_numero.get(numero_factura, []))
            if serie:
                for ruta in indice_por_nombre.get(f"{serie}{numero_factura}".upper(), []):
                    candidatos_raw.append((os.path.basename(ruta), ruta))

            rutas_vistas = set()
            candidatos_validos = []
            for nombre, ruta in candidatos_raw:
                ruta_norm = os.path.normpath(ruta).lower()
                if ruta_norm in rutas_vistas:
                    continue
                rutas_vistas.add(ruta_norm)
                if self._carpeta_corresponde_a_serie(nombre, ruta, serie, numero_factura):
                    candidatos_validos.append((nombre, ruta))

            if not candidatos_validos:
                self._log(f"-> No se encontraron carpetas con PDFs para '{factura_limpia}'.", COLOR_WARNING)
                self._registrar_fallo(f"{factura_limpia} (carpeta no encontrada)")
                return

            carpetas_ordenadas = self._ordenar_y_etiquetar_carpetas(candidatos_validos)
            self._log(
                f"-> Se encontraron <b>{len(carpetas_ordenadas)}</b> carpeta(s) ordenadas cronológicamente:",
                COLOR_INFO,
            )

            ruta_destino_factura = os.path.join(self.dir_destino, numero_factura)
            os.makedirs(ruta_destino_factura, exist_ok=True)

            total_cartas = 0
            total_respuestas = 0
            total_soportes = 0
            etapas_procesadas = []

            for info_carpeta in carpetas_ordenadas:
                if self.esta_cancelado:
                    self._registrar_fallo(f"{factura_limpia} (cancelado)")
                    return

                subcarpeta_destino = os.path.join(ruta_destino_factura, info_carpeta["nombre_subcarpeta"])
                self._log(
                    f"-> [{info_carpeta['nombre_subcarpeta']}] Analizando: <b>{info_carpeta['ruta']}</b>",
                    COLOR_INFO,
                )
                encontrados = self._procesar_contenido_carpeta(
                    info_carpeta["ruta"],
                    subcarpeta_destino,
                    serie,
                    numero_factura,
                )

                c_cnt = len(encontrados["cartas"])
                r_cnt = len(encontrados["respuestas"])
                s_cnt = len(encontrados["soportes"])
                if c_cnt + r_cnt + s_cnt > 0:
                    total_cartas += c_cnt
                    total_respuestas += r_cnt
                    total_soportes += s_cnt
                    etapas_procesadas.append(info_carpeta["etapa"])

            total_encontrados = total_cartas + total_respuestas + total_soportes
            if total_encontrados > 0:
                etapas_txt = ", ".join(etapas_procesadas)
                self._registrar_exito(
                    f"{factura_limpia} ({len(etapas_procesadas)} estado(s): {etapas_txt}): "
                    f"C={total_cartas}, R={total_respuestas}, S={total_soportes}"
                )
            else:
                self._registrar_fallo(f"{factura_limpia} (carpetas vacías o sin coincidencias)")
        finally:
            self._marcar_factura_completada(factura_limpia)

    def _construir_nombre_destino(self, prefijo: str, indice: int | None, nombre_original: str) -> str:
        if indice is None:
            return f"{prefijo}__{nombre_original}"
        return f"{prefijo}_{indice:02d}__{nombre_original}"

    def _copiar_archivo_categorizado(self, ruta_origen: str, ruta_destino_carpeta: str, prefijo: str, indice: int | None = None):
        if self.esta_cancelado:
            return None

        nombre_original = os.path.basename(ruta_origen)
        nombre_base, extension = os.path.splitext(self._construir_nombre_destino(prefijo, indice, nombre_original))
        ruta_destino = os.path.join(ruta_destino_carpeta, f"{nombre_base}{extension}")
        consecutivo = 1
        while os.path.exists(ruta_destino):
            ruta_destino = os.path.join(ruta_destino_carpeta, f"{nombre_base}_{consecutivo}{extension}")
            consecutivo += 1

        shutil.copy2(ruta_origen, ruta_destino)
        return os.path.basename(ruta_destino)

    def _procesar_contenido_carpeta(self, ruta_carpeta: str, ruta_destino_etapa: str, serie: str, numero: str):
        """Clasifica y copia archivos PDF de una carpeta de estado según patrones CONCI."""
        resultados = {"cartas": [], "respuestas": [], "soportes": []}
        if self.esta_cancelado:
            return resultados

        try:
            archivos = sorted(
                [f for f in os.listdir(ruta_carpeta) if os.path.isfile(os.path.join(ruta_carpeta, f))]
            )
        except OSError as e:
            self._log(f"  -> ❌ No se pudo leer la carpeta: {e}", COLOR_ERROR)
            return resultados

        # Patrones
        if serie:
            patron_carta = re.compile(rf".*[-_]{re.escape(serie)}[-_]{re.escape(numero)}[-_].*\.pdf$", re.IGNORECASE)
            patron_respuesta_exacta = re.compile(rf"^{re.escape(serie)}[_\s\-]*{re.escape(numero)}\.pdf$", re.IGNORECASE)
        else:
            patron_carta = re.compile(rf".*[-_]{re.escape(numero)}[-_].*\.pdf$", re.IGNORECASE)
            patron_respuesta_exacta = re.compile(rf"^[A-Z]+[_\s\-]*{re.escape(numero)}\.pdf$", re.IGNORECASE)

        for archivo in archivos:
            if self.esta_cancelado:
                return resultados
            if not archivo.lower().endswith(".pdf"):
                continue

            nombre_lower = archivo.lower()
            ruta_archivo = os.path.join(ruta_carpeta, archivo)

            if patron_carta.match(archivo):
                resultados["cartas"].append(ruta_archivo)
            elif (
                patron_respuesta_exacta.match(archivo)
                or "resp_glosa" in nombre_lower
                or "glosa_rep" in nombre_lower
            ):
                resultados["respuestas"].append(ruta_archivo)
            else:
                resultados["soportes"].append(ruta_archivo)

        if not (resultados["cartas"] or resultados["respuestas"] or resultados["soportes"]):
            self._log("  -> ⚠️ Sin archivos PDF en esta carpeta.", COLOR_WARNING)
            return resultados

        if self.esta_cancelado:
            return resultados

        os.makedirs(ruta_destino_etapa, exist_ok=True)

        if resultados["cartas"]:
            for indice, carta in enumerate(resultados["cartas"], 1):
                if self.esta_cancelado:
                    return resultados
                nombre_destino = self._copiar_archivo_categorizado(carta, ruta_destino_etapa, "CARTA", indice)
                self._log(f"  -> Carta encontrada: {nombre_destino}", COLOR_SUCCESS)
        else:
            self._log("  -> ❌ Falta Carta Glosa", COLOR_WARNING)

        if resultados["respuestas"]:
            for indice, respuesta in enumerate(resultados["respuestas"], 1):
                if self.esta_cancelado:
                    return resultados
                nombre_destino = self._copiar_archivo_categorizado(respuesta, ruta_destino_etapa, "RESPUESTA", indice)
                self._log(f"  -> Respuesta encontrada: {nombre_destino}", COLOR_SUCCESS)
        else:
            self._log("  -> ❌ Falta Respuesta Glosa", COLOR_WARNING)

        if resultados["soportes"]:
            for indice, soporte in enumerate(resultados["soportes"], 1):
                if self.esta_cancelado:
                    return resultados
                self._copiar_archivo_categorizado(soporte, ruta_destino_etapa, "SOPORTE", indice)
            self._log(f"  -> {len(resultados['soportes'])} soporte(s) copiado(s).", COLOR_SUCCESS)
        else:
            self._log("  -> ⚠️ No se encontraron soportes adicionales.", "gray")

        return resultados

    def cancelar(self):
        self._log("<b>Cancelación solicitada. Finalizando proceso CONCI...</b>", COLOR_WARNING)
        self.esta_cancelado = True
