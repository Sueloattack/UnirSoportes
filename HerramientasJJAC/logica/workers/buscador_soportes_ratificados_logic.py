import os
import shutil
import re
import threading
from queue import Queue, Empty
from concurrent.futures import ThreadPoolExecutor, as_completed
from PySide6.QtCore import QObject, Signal

from logica.core.identificador_archivos import identificar_documentos_aseguradoras

# --- COLORES OPTIMIZADOS PARA DARK MODE ---
COLOR_INFO = "#5DADE2"      # Azul claro
COLOR_SUCCESS = "#2ECC71"   # Verde brillante
COLOR_WARNING = "#F39C12"   # Naranja
COLOR_ERROR = "#E74C3C"      # Rojo claro
COLOR_DEFAULT = "#ECF0F1"   # Blanco roto

class BuscadorSoportesRatificadosWorker(QObject):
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
        match = re.match(r'([a-zA-Z]+)(\d+)', factura_input.strip())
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
        porcentaje = 45.0 + ((completadas / total) * 55.0)
        self.progreso_actualizado.emit(f"Procesadas {completadas}/{total}: {factura_limpia}", porcentaje)

    def _escanear_directorios_concurrente(self, ruta_raiz: str, max_hilos: int = 16) -> tuple[dict, dict]:
        """
        Escanea concurrentemente los directorios en paralelo usando múltiples hilos.
        Solo inspecciona subdirectorios (sin leer archivos), lo que acelera enormemente
        la velocidad de escaneo sobre unidades de red (X:).
        """
        cola = Queue()
        cola.put(ruta_raiz)
        
        indice_por_numero = {}
        indice_por_nombre = {}
        lock_indice = threading.Lock()
        
        carpetas_encontradas = [0]
        lock_contador = threading.Lock()
        
        carpetas_ignorar = {'.git', '$recycle.bin', 'system volume information', '__pycache__', 'temp', 'tmp'}
        
        hilos_activos = [0]
        lock_activos = threading.Lock()
        evento_terminar = threading.Event()
        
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
                                if entry.is_dir(follow_symlinks=False):
                                    nombre = entry.name
                                    nombre_lower = nombre.lower()
                                    if nombre_lower in carpetas_ignorar or nombre_lower.startswith('.'):
                                        continue
                                    
                                    ruta_completa = entry.path
                                    subdirectorios.append(ruta_completa)
                                    
                                    # Extraer todas las secuencias numéricas >= 4 dígitos
                                    nums = set(re.findall(r'\d{4,}', nombre))
                                    
                                    with lock_indice:
                                        for n in nums:
                                            indice_por_numero.setdefault(n, []).append((nombre, ruta_completa))
                                        indice_por_nombre.setdefault(nombre.upper(), []).append(ruta_completa)
                            except (PermissionError, FileNotFoundError, OSError):
                                continue
                    
                    for sub in subdirectorios:
                        cola.put(sub)
                    
                    with lock_contador:
                        carpetas_encontradas[0] += len(subdirectorios)
                        total = carpetas_encontradas[0]
                    
                    if total % 400 == 0:
                        progreso_est = min(45.0, total / 200)
                        self.progreso_actualizado.emit(f"Escaneando carpetas... ({total} indexadas)", progreso_est)
                        
                except (PermissionError, FileNotFoundError, OSError):
                    pass
                finally:
                    with lock_activos:
                        hilos_activos[0] -= 1
                    cola.task_done()

        num_hilos = min(max_hilos, 16)
        threads = []
        for i in range(num_hilos):
            t = threading.Thread(target=worker, daemon=True, name=f"scanner-{i}")
            threads.append(t)
            t.start()
        
        for t in threads:
            t.join()

        return indice_por_numero, indice_por_nombre

    def ejecutar(self):
        self._log("<b>Iniciando búsqueda y copia de soportes RATIFICADOS (R2)...</b>", COLOR_INFO)
        self._log(f"Directorio de Búsqueda: {self.dir_busqueda}")
        self._log(f"Directorio de Destino: {self.dir_destino}")

        try:
            # 1. FASE DE ESCANEO MULTIHILO CONCURRENTE
            self._log("Iniciando escaneo multihilo concurrente de carpetas...", COLOR_INFO)
            self.progreso_actualizado.emit("Escaneando directorios en paralelo...", 5)
            
            indice_por_numero, indice_por_nombre = self._escanear_directorios_concurrente(self.dir_busqueda)
            
            if self.esta_cancelado:
                self._log("-> Cancelación solicitada durante el escaneo.", COLOR_WARNING)
                self.proceso_finalizado.emit()
                return

            total_nums = len(indice_por_numero)
            total_nombres = len(indice_por_nombre)
            self._log(f"✅ Escaneo completado: {total_nombres} carpetas encontradas ({total_nums} identificadores numéricos).", COLOR_SUCCESS)

            facturas_validas = [f.strip() for f in self.facturas_con_serie if f.strip()]
            self._total_facturas = len(facturas_validas)
            self._facturas_completadas = 0

            max_workers = self._calcular_max_workers(self._total_facturas)
            self._log(f"Procesando {self._total_facturas} factura(s) con {max_workers} hilos de análisis...", COLOR_INFO)

            with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="r2-processor") as executor:
                futuros = {
                    executor.submit(self._procesar_factura_r2, factura, indice_por_numero, indice_por_nombre): factura
                    for factura in facturas_validas
                }
                for futuro in as_completed(futuros):
                    factura_item = futuros[futuro]
                    try:
                        futuro.result()
                    except Exception as e:
                        self._registrar_fallo(f"{factura_item} (error en procesamiento)")
                        self._log(f"<b>ERROR EN HILO {factura_item}:</b> {e}", COLOR_ERROR)

        except Exception as e:
            self._log(f"<b>ERROR CRÍTICO:</b> {e}", COLOR_ERROR)

        self.progreso_actualizado.emit("Operación completada.", 100)
        self._log(f"<br><b>--- RESUMEN R2 ---</b>", COLOR_INFO)
        self._log(f"<b>Facturas con soportes encontrados ({len(self.exitos_lista)}):</b>", COLOR_SUCCESS)
        for exito in self.exitos_lista:
            self._log(f"- {exito}", COLOR_SUCCESS)
        
        self._log(f"<br><b>Facturas sin soportes o con error ({len(self.fallos_lista)}):</b>", COLOR_WARNING)
        for fallo in self.fallos_lista:
            self._log(f"- {fallo}", COLOR_WARNING)

        self._log("<br><b>✅ Operación completada.</b>", COLOR_SUCCESS)
        self.proceso_finalizado.emit()

    def _procesar_factura_r2(self, factura_limpia: str, indice_por_numero: dict, indice_por_nombre: dict):
        try:
            if self.esta_cancelado:
                self._registrar_fallo(f"{factura_limpia} (cancelado)")
                return

            self._log(f"<br><b>Procesando: {factura_limpia}</b>", COLOR_INFO)
            normalizada = self._normalizar_factura(factura_limpia)
            if not normalizada:
                if factura_limpia.isdigit():
                    serie = ""
                    numero_factura = factura_limpia
                else:
                    self._log(f"-> Formato no válido. Se esperaba 'SERIENUMERO' o número de factura.", COLOR_WARNING)
                    self._registrar_fallo(f"{factura_limpia} (formato no válido)")
                    return
            else:
                serie, numero_factura = normalizada

            self._log(f"-> Serie: '{serie}', Número: '{numero_factura}'")
            
            # Buscar candidatos
            candidatos_raw = indice_por_numero.get(numero_factura, [])
            
            # Normalizar y desduplicar rutas excluyendo el directorio destino
            rutas_vistas = set()
            candidatos = []
            dir_destino_norm = os.path.normpath(self.dir_destino).lower()
            
            for nombre, ruta in candidatos_raw:
                ruta_norm = os.path.normpath(ruta).lower()
                if ruta_norm.startswith(dir_destino_norm):
                    continue  # Evitar copiar desde la misma carpeta destino
                if ruta_norm not in rutas_vistas:
                    rutas_vistas.add(ruta_norm)
                    candidatos.append((nombre, ruta))
            
            # Si no hubo candidatos numéricos directos, probar por nombre exacto
            if not candidatos and serie:
                for ruta in indice_por_nombre.get(f"{serie}{numero_factura}".upper(), []):
                    candidatos.append((os.path.basename(ruta), ruta))

            if not candidatos:
                self._log(f"-> No se encontró ninguna carpeta con el número '{numero_factura}'.", COLOR_WARNING)
                self._registrar_fallo(f"{factura_limpia} (carpeta no encontrada)")
                return

            self._log(f"-> Se encontraron {len(candidatos)} carpeta(s) candidata(s).", COLOR_INFO)

            # Clasificar candidatos para R2:
            # 1. Carpetas que contengan 'NA' en su nombre (ej: '234567 NA', '234567_NA')
            # 2. Si hay múltiples por fecha, la penúltima (anterior a la actual)
            # 3. La única existente si solo hay una
            candidatos_con_mtime = []
            for nombre, ruta in candidatos:
                try:
                    mtime = os.path.getmtime(ruta)
                except OSError:
                    mtime = 0
                
                nombre_up = nombre.upper()
                tiene_na = bool(re.search(r'\bNA\b', nombre_up) or nombre_up.endswith(" NA") or "_NA" in nombre_up or "-NA" in nombre_up)
                candidatos_con_mtime.append({
                    'nombre': nombre,
                    'ruta': ruta,
                    'mtime': mtime,
                    'tiene_na': tiene_na
                })

            candidatos_con_mtime.sort(key=lambda x: x['mtime'], reverse=True)

            # Orden de evaluación R2
            orden_evaluacion = []
            
            # Prioridad 1: Carpetas con 'NA' (ej: '234567 NA')
            candidatos_na = [c for c in candidatos_con_mtime if c['tiene_na']]
            orden_evaluacion.extend(candidatos_na)

            # Prioridad 2: Si hay 2 o más carpetas y la penúltima no tiene 'NA', evaluarla
            if len(candidatos_con_mtime) >= 2:
                penultima = candidatos_con_mtime[1]
                if penultima not in orden_evaluacion:
                    orden_evaluacion.append(penultima)

            # Prioridad 3: Resto de carpetas por fecha descendente
            for c in candidatos_con_mtime:
                if c not in orden_evaluacion:
                    orden_evaluacion.append(c)

            # Probar cada carpeta candidata hasta encontrar una con soportes válidos
            carpeta_elegida = None
            soportes_a_copiar = []

            for cand in orden_evaluacion:
                ruta_cand = cand['ruta']
                nombre_cand = cand['nombre']
                try:
                    archivos = os.listdir(ruta_cand)
                except OSError:
                    continue

                pdfs = [f for f in archivos if f.lower().endswith('.pdf')]
                if not pdfs:
                    continue

                coincide_factura = (
                    not serie or 
                    any(serie.lower() in f.lower() for f in pdfs) or 
                    any(numero_factura in f for f in pdfs) or 
                    numero_factura in nombre_cand
                )
                if not coincide_factura:
                    continue

                documentos = identificar_documentos_aseguradoras(pdfs, ruta_cand)
                sops = documentos.get('soportes', [])
                
                # Si no identificó soportes específicos con la regla de carta/respuesta,
                # pero hay PDFs que no son la carta de glosa, usarlos como soportes
                if not sops:
                    carta_path = documentos.get('carta_glosa', {}).get('path') if documentos.get('carta_glosa') else None
                    resp_path = documentos.get('respuesta_glosa', {}).get('path') if documentos.get('respuesta_glosa') else None
                    sops = [os.path.join(ruta_cand, f) for f in pdfs if os.path.join(ruta_cand, f) not in (carta_path, resp_path)]

                if sops:
                    carpeta_elegida = cand
                    soportes_a_copiar = sops
                    razon = " (carpeta identificada con 'NA')" if cand['tiene_na'] else ""
                    self._log(f"-> Carpeta seleccionada para R2: <b>{nombre_cand}</b>{razon}", COLOR_SUCCESS)
                    break

            if not carpeta_elegida or not soportes_a_copiar:
                self._log(f"-> Se revisaron {len(orden_evaluacion)} carpetas pero ninguna contenía soportes PDF válidos.", COLOR_WARNING)
                self._registrar_fallo(f"{factura_limpia} (sin soportes válidos)")
                return

            self._copiar_soportes_lista(soportes_a_copiar, self.dir_destino, numero_factura)
            self._registrar_exito(f"{factura_limpia} (desde '{carpeta_elegida['nombre']}')")

        finally:
            self._marcar_factura_completada(factura_limpia)
        
    def _copiar_soportes_lista(self, soportes_a_copiar: list[str], dir_destino_general: str, numero_factura: str):
        archivos_copiados = 0
        try:
            if self.esta_cancelado:
                return

            ruta_destino_especifica = os.path.join(dir_destino_general, numero_factura)
            os.makedirs(ruta_destino_especifica, exist_ok=True)
            self._log(f"-> Destino: {numero_factura} ({len(soportes_a_copiar)} soportes a copiar)", COLOR_INFO)

            for ruta_orig in soportes_a_copiar:
                if self.esta_cancelado:
                    return
                if not ruta_orig.lower().endswith('.pdf'):
                    continue

                nombre_item = os.path.basename(ruta_orig)
                ruta_dest = os.path.join(ruta_destino_especifica, nombre_item)

                if not os.path.exists(ruta_dest):
                    shutil.copy2(ruta_orig, ruta_dest)
                    archivos_copiados += 1
                else:
                    self._log(f"-> Ya existe: {nombre_item}", "#7f8c8d")

            if archivos_copiados > 0:
                self._log(f"-> Se copiaron {archivos_copiados} archivo(s) de soporte.", COLOR_SUCCESS)
            else:
                self._log("-> No se copiaron nuevos soportes (todos existían).")
        except Exception as e:
            self._log(f"-> ❌ Error al copiar soportes para '{numero_factura}': {e}", COLOR_ERROR)

    def cancelar(self):
        self._log("<b>Cancelación solicitada. Finalizando proceso R2...</b>", COLOR_WARNING)
        self.esta_cancelado = True
