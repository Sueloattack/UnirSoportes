# logica/workers/renombrador_logic.py
import os
import re
from PySide6.QtCore import QObject, Signal

from logica.core import gestor_archivos, identificador_archivos

# --- COLORES ---
COLOR_INFO = "#5DADE2"
COLOR_SUCCESS = "#2ECC71"
COLOR_WARNING = "#F39C12"
COLOR_ERROR = "#E74C3C"
COLOR_DEFAULT = "#ECF0F1"

# Patrones para identificar archivos de respuesta de glosa
PATRONES_RESPUESTA = [
    re.compile(r"([A-Z]+)_?(\d+)\.pdf", re.IGNORECASE),
    re.compile(r"GLOSA_REP\d*\.pdf", re.IGNORECASE),
    re.compile(r"resp_glosa\.pdf", re.IGNORECASE)
]

class RenombradorWorker(QObject):
    progreso_actualizado = Signal(str)
    proceso_finalizado = Signal(dict)

    def __init__(self, ruta_carpeta_raiz, modo):
        super().__init__()
        self.ruta_carpeta_raiz = ruta_carpeta_raiz
        self.modo = modo
        self.esta_cancelado = False

    def ejecutar(self):
        self.progreso_actualizado.emit(f"<p style='color:{COLOR_INFO};'>Iniciando modo <b>'{self.modo.upper()}'</b>...</p><p style='color:{COLOR_DEFAULT};'>Directorio: {self.ruta_carpeta_raiz}</p>")
        
        if self.modo == 'escolar' or self.modo == 'activa':
            self.renombrar_escolares_en_subcarpetas()
        elif self.modo == 'sura-arl':
            self.renombrar_carpetas_sura_arl()
        elif self.modo == 'glosa' or self.modo == 'devolucion':
            self.renombrar_respuestas_en_raiz()
        elif self.modo == 'json':
            self.renombrar_json_en_raiz()
        elif self.modo == 'json_cascada':
            self.procesar_json_cascada_y_carpetas()
        elif self.modo == 'solo_cascada':
            self.procesar_solo_cascada_json()
        elif self.modo == 'json_rips_cuv_zip':
            self.procesar_rips_cuv_zip()
        elif self.modo == 'validar_mundial':
            self.validar_modo_mundial()
        elif self.modo == 'cuv_nota_ajuste':
            self.ajustar_cuv_nota_ajuste()
        else:
            resultados = {'exitosos': [], 'fallidos': [{'archivo': 'N/A', 'razon': f"Modo '{self.modo}' desconocido."}]}
            self.proceso_finalizado.emit(resultados)

    def _construir_ruta_carpeta_unica(self, ruta_padre: str, nombre_objetivo: str, ruta_actual: str) -> str:
        ruta_base = os.path.join(ruta_padre, nombre_objetivo)
        if os.path.normcase(ruta_base) == os.path.normcase(ruta_actual):
            return ruta_actual

        if not os.path.exists(ruta_base):
            return ruta_base

        consecutivo = 1
        while True:
            ruta_candidata = os.path.join(ruta_padre, f"{nombre_objetivo}_{consecutivo}")
            if os.path.normcase(ruta_candidata) == os.path.normcase(ruta_actual) or not os.path.exists(ruta_candidata):
                return ruta_candidata
            consecutivo += 1

    def renombrar_respuestas_en_raiz(self):
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            archivos_pdf_raiz = [f for f in os.listdir(self.ruta_carpeta_raiz) if f.lower().endswith('.pdf') and os.path.isfile(os.path.join(self.ruta_carpeta_raiz, f))]
            if not archivos_pdf_raiz:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos .pdf en la carpeta raíz.")
                self.proceso_finalizado.emit(resultados)
                return

            archivos_procesados = 0
            for nombre_archivo in archivos_pdf_raiz:
                if self.esta_cancelado: break
                if any(patron.match(nombre_archivo) for patron in PATRONES_RESPUESTA):
                    archivos_procesados += 1
                    self.procesar_renombrado_raiz(nombre_archivo, resultados)
            
            if archivos_procesados == 0:
                 self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>No se encontró ningún archivo que coincida con un patrón de respuesta de glosa.</p>")

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado: {e}")
        self.proceso_finalizado.emit(resultados)

    def procesar_renombrado_raiz(self, nombre_original, resultados):
        self.progreso_actualizado.emit(f"<p style='color:{COLOR_DEFAULT};'>Archivo de respuesta encontrado: <b>{nombre_original}</b></p>")
        
        if self.modo == 'glosa':
            prefijo = 'R-800209891-'
            if nombre_original.startswith(prefijo): return self.emit_fallo(resultados, nombre_original, "Ya tiene el prefijo 'R-8002098917-'", 'warning')
            nuevo_nombre = f"{prefijo}{nombre_original}"
        elif self.modo == 'devolucion':
            prefijo = '800209891-'
            if nombre_original.startswith(prefijo): return self.emit_fallo(resultados, nombre_original, "Ya tiene el prefijo '8002098917-'", 'warning')
            nuevo_nombre = f"{prefijo}{nombre_original}"
        else: return

        ruta_original = os.path.join(self.ruta_carpeta_raiz, nombre_original)
        nueva_ruta = os.path.join(self.ruta_carpeta_raiz, nuevo_nombre)
        try:
            os.rename(ruta_original, nueva_ruta)
            mensaje = f"Renombrado: {nombre_original} -> <b>{nuevo_nombre}</b>"
            resultados['exitosos'].append({"archivo": nombre_original, "razon": mensaje})
            self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- {mensaje}</p>")
        except Exception as e:
            self.emit_fallo(resultados, nombre_original, f"Error al intentar renombrar: {e}")

    def renombrar_escolares_en_subcarpetas(self):
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            subcarpetas = gestor_archivos.listar_subdirectorios(self.ruta_carpeta_raiz)
            if not subcarpetas:
                self.emit_fallo(resultados, "N/A", "No se encontraron subcarpetas en el directorio raíz.")
                self.proceso_finalizado.emit(resultados)
                return

            for ruta_carpeta in subcarpetas:
                if self.esta_cancelado: break
                nombre_carpeta = os.path.basename(ruta_carpeta)
                self.progreso_actualizado.emit(f"<br><p style='color:{COLOR_DEFAULT};'>Procesando subcarpeta: <b>{nombre_carpeta}</b></p>")

                archivos_pdf = gestor_archivos.obtener_archivos_pdf(ruta_carpeta)
                if not archivos_pdf: continue

                documentos = identificador_archivos.identificar_documentos_aseguradoras(archivos_pdf, ruta_carpeta)
                respuesta_glosa = documentos.get('respuesta_glosa')

                if documentos.get('carta_glosa') and respuesta_glosa:
                    ruta_original = respuesta_glosa['path']
                    nombre_original = os.path.basename(ruta_original)
                    nombre_base, extension = os.path.splitext(nombre_original)
                    sufijo = '_PRG_1'

                    if nombre_base.endswith(sufijo):
                        self.emit_fallo(resultados, nombre_original, "Ya tiene el sufijo '_PRG_1'.", 'warning')
                    else:
                        nuevo_nombre = f"{nombre_base}{sufijo}{extension}"
                        nueva_ruta = os.path.join(ruta_carpeta, nuevo_nombre)
                        try:
                            os.rename(ruta_original, nueva_ruta)
                            mensaje = f"Renombrado: {nombre_original} -> <b>{nuevo_nombre}</b>"
                            resultados['exitosos'].append({"archivo": nombre_original, "razon": mensaje})
                            self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- {mensaje}</p>")
                        except Exception as e:
                            self.emit_fallo(resultados, nombre_original, f"Error al renombrar: {e}")
                else:
                    self.emit_fallo(resultados, nombre_carpeta, "No se encontró el par 'carta_glosa' y 'respuesta_glosa'.", 'warning')
        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado: {e}")
        self.proceso_finalizado.emit(resultados)

    def renombrar_carpetas_sura_arl(self):
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            subcarpetas = gestor_archivos.listar_subdirectorios(self.ruta_carpeta_raiz)
            if not subcarpetas:
                self.emit_fallo(resultados, "N/A", "No se encontraron subcarpetas en el directorio raíz.")
                self.proceso_finalizado.emit(resultados)
                return

            for ruta_carpeta in subcarpetas:
                if self.esta_cancelado:
                    break

                nombre_carpeta = os.path.basename(ruta_carpeta)
                self.progreso_actualizado.emit(
                    f"<br><p style='color:{COLOR_DEFAULT};'>Procesando subcarpeta SURA-ARL: <b>{nombre_carpeta}</b></p>"
                )

                archivos_pdf = gestor_archivos.obtener_archivos_pdf(ruta_carpeta)
                if not archivos_pdf:
                    self.emit_fallo(resultados, nombre_carpeta, "No se encontraron PDF dentro de la carpeta.", 'warning')
                    continue

                documentos = identificador_archivos.identificar_documentos_aseguradoras(archivos_pdf, ruta_carpeta)
                respuesta_glosa = documentos.get('respuesta_glosa')
                if not respuesta_glosa:
                    self.emit_fallo(resultados, nombre_carpeta, "No se encontró respuesta glosa dentro de la carpeta.", 'warning')
                    continue

                nombre_objetivo = os.path.splitext(os.path.basename(respuesta_glosa['path']))[0].strip()
                if not nombre_objetivo:
                    self.emit_fallo(resultados, nombre_carpeta, "La respuesta glosa no produjo un nombre válido para la carpeta.", 'warning')
                    continue

                ruta_padre = os.path.dirname(ruta_carpeta)
                ruta_destino = self._construir_ruta_carpeta_unica(ruta_padre, nombre_objetivo, ruta_carpeta)

                if os.path.normcase(ruta_destino) == os.path.normcase(ruta_carpeta):
                    self.emit_fallo(resultados, nombre_carpeta, "La carpeta ya tiene el nombre objetivo.", 'warning')
                    continue

                try:
                    os.rename(ruta_carpeta, ruta_destino)
                    mensaje = f"Renombrada carpeta: {nombre_carpeta} -> <b>{os.path.basename(ruta_destino)}</b>"
                    resultados['exitosos'].append({"archivo": nombre_carpeta, "razon": mensaje})
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- {mensaje}</p>")
                except Exception as e:
                    self.emit_fallo(resultados, nombre_carpeta, f"Error al renombrar la carpeta: {e}")
        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado: {e}")
        self.proceso_finalizado.emit(resultados)

    def renombrar_json_en_raiz(self):
        resultados = {'exitosos': [], 'fallidos': []}
        nit_coex = "730010082602"
        nit_general = "730010082601"

        patron_resultadosmsps = re.compile(r"^resultadosmsps_([^_]+)_id.*_a_cuv\.json$", re.IGNORECASE)
        patron_simple = re.compile(r"^([a-zA-Z0-9]+)\.json$", re.IGNORECASE)

        try:
            if not os.path.isdir(self.ruta_carpeta_raiz):
                self.emit_fallo(resultados, "N/A", "La ruta seleccionada no existe o no es un directorio.")
                self.proceso_finalizado.emit(resultados)
                return

            archivos = os.listdir(self.ruta_carpeta_raiz)
            if not archivos:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos en la carpeta raíz.", 'warning')
                self.proceso_finalizado.emit(resultados)
                return

            for archivo in archivos:
                if self.esta_cancelado:
                    break

                ruta_origen = os.path.join(self.ruta_carpeta_raiz, archivo)
                if not os.path.isfile(ruta_origen):
                    continue

                nuevo_nombre = None
                match_resultadosmsps = patron_resultadosmsps.match(archivo)

                if match_resultadosmsps:
                    identificador_original = match_resultadosmsps.group(1)
                    identificador = identificador_original.upper()
                    nit = nit_coex if 'coex' in identificador_original.lower() else nit_general
                    nuevo_nombre = f"{nit}_{identificador}_CUV.json"
                else:
                    match_simple = patron_simple.match(archivo)
                    if not match_simple:
                        continue

                    if archivo.lower().startswith('resultadosmsps'):
                        continue

                    identificador_original = match_simple.group(1)
                    identificador = identificador_original.upper()
                    nit = nit_coex if 'coex' in identificador_original.lower() else nit_general
                    nuevo_nombre = f"{nit}_{identificador}_RIP.json"

                if not nuevo_nombre or archivo == nuevo_nombre:
                    continue

                ruta_destino = os.path.join(self.ruta_carpeta_raiz, nuevo_nombre)
                if os.path.exists(ruta_destino):
                    self.emit_fallo(resultados, archivo, f"[OMITIDO] El destino ya existe: {nuevo_nombre}", 'warning')
                    continue

                try:
                    os.rename(ruta_origen, ruta_destino)
                    mensaje = f"Renombrado JSON: {archivo} -> <b>{nuevo_nombre}</b>"
                    resultados['exitosos'].append({"archivo": archivo, "razon": mensaje})
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- {mensaje}</p>")
                except Exception as e:
                    self.emit_fallo(resultados, archivo, f"Error al renombrar JSON: {e}")

            if self.esta_cancelado:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>Proceso cancelado por el usuario.</p>")

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado en modo JSON: {e}")

        self.proceso_finalizado.emit(resultados)

    def emit_fallo(self, resultados, archivo, razon, level='error'):
        color = COLOR_ERROR if level == 'error' else COLOR_WARNING
        resultados['fallidos'].append({"archivo": archivo, "razon": razon})
        self.progreso_actualizado.emit(f"<p style='color:{color};'>- {razon} (Archivo/Carpeta: {archivo})</p>")

    def cancelar(self):
        self.esta_cancelado = True

    def procesar_json_cascada_y_carpetas(self):
        import json
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            if not os.path.isdir(self.ruta_carpeta_raiz):
                self.emit_fallo(resultados, "N/A", "La ruta seleccionada no existe o no es un directorio.")
                self.proceso_finalizado.emit(resultados)
                return

            # Escanear recursivamente todos los JSONs en la raíz y subcarpetas
            todos_archivos = []
            for root, dirs, files in os.walk(self.ruta_carpeta_raiz):
                if self.esta_cancelado:
                    break
                for f in files:
                    if f.lower().endswith('.json'):
                        todos_archivos.append(os.path.join(root, f))

            if not todos_archivos:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos JSON en la carpeta ni en sus subcarpetas.", 'warning')
                self.proceso_finalizado.emit(resultados)
                return

            # Separar archivos base de los resultadosmsps
            base_jsons = []
            results_jsons = []
            for filepath in todos_archivos:
                filename = os.path.basename(filepath)
                if filename.lower().startswith('resultadosmsps_'):
                    results_jsons.append(filepath)
                else:
                    base_jsons.append(filepath)

            self.progreso_actualizado.emit(f"<p style='color:{COLOR_INFO};'>Se encontraron {len(base_jsons)} JSONs base y {len(results_jsons)} JSONs de resultados (recursivo).</p>")
            if len(results_jsons) == 0 and len(base_jsons) > 0:
                self.progreso_actualizado.emit(
                    f"<p style='color:{COLOR_WARNING};'><b>Nota:</b> No se detectaron archivos de resultados ('resultadosmsps_...'). "
                    f"Si buscas formatear en cascada los archivos JSON sin renombrarlos ni colocarlos en subcarpetas, usa la opción <b>'Solo Cascada JSON'</b>.</p>"
                )

            for base_path in base_jsons:
                if self.esta_cancelado:
                    break

                base_dir = os.path.dirname(base_path)
                base_file = os.path.basename(base_path)
                
                # Parse JSON base
                data = None
                for enc in ['utf-8', 'latin-1', 'cp1252']:
                    try:
                        with open(base_path, 'r', encoding=enc) as f:
                            data = json.load(f)
                            break
                    except Exception:
                        continue

                if data is None:
                    try:
                        with open(base_path, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                    except Exception as e:
                        self.emit_fallo(resultados, base_file, f"Error leyendo/parseando JSON: {e}")
                        continue

                nit = data.get("numDocumentoIdObligado", "800209891")
                num_factura = data.get("numFactura")

                if not num_factura:
                    self.emit_fallo(resultados, base_file, "El JSON no contiene el campo 'numFactura'. Omitiendo.")
                    continue

                # Extraer serie y número de la factura
                match = re.match(r'^([a-zA-Z]+)(\d+)$', num_factura.strip())
                if match:
                    serie = match.group(1).upper()
                    numero = match.group(2)
                else:
                    serie = num_factura.strip().upper()
                    numero = ""

                # Buscar el JSON de resultados correspondiente en el mismo directorio (base_dir)
                res_match_path = None
                prefix_to_match = f"resultadosmsps_{num_factura.lower()}_"
                suffix_to_match = "_a_cuv.json"

                for rp in results_jsons:
                    if os.path.dirname(rp) == base_dir:
                        rf_name = os.path.basename(rp)
                        if rf_name.lower().startswith(prefix_to_match) and rf_name.lower().endswith(suffix_to_match):
                            res_match_path = rp
                            break

                if not res_match_path:
                    self.emit_fallo(resultados, base_file, f"No se encontró el JSON de resultados correspondiente para {num_factura} en la misma carpeta (patrón: {prefix_to_match}...{suffix_to_match})")
                    continue

                # Procesar archivo de resultados
                res_file = os.path.basename(res_match_path)
                res_data = None
                for enc in ['utf-8', 'latin-1', 'cp1252']:
                    try:
                        with open(res_match_path, 'r', encoding=enc) as f:
                            res_data = json.load(f)
                            break
                    except Exception:
                        continue

                if res_data is None:
                    try:
                        with open(res_match_path, 'r', encoding='utf-8') as f:
                            res_data = json.load(f)
                    except Exception as e:
                        self.emit_fallo(resultados, res_file, f"Error leyendo/parseando JSON de resultados: {e}")
                        continue

                # Determinar si ya está organizado (está en una subcarpeta)
                # Si base_dir es exactamente ruta_carpeta_raiz, entonces no está organizado y creamos la carpeta.
                ya_organizado = os.path.normpath(base_dir) != os.path.normpath(self.ruta_carpeta_raiz)

                if ya_organizado:
                    target_dir = base_dir
                    folder_name = os.path.basename(base_dir)
                else:
                    folder_name = f"{nit}_{serie}_{numero}" if numero else f"{nit}_{serie}"
                    target_dir = os.path.join(self.ruta_carpeta_raiz, folder_name)
                    os.makedirs(target_dir, exist_ok=True)

                # Escribir el JSON base formateado (cascada)
                ruta_base_destino = os.path.join(target_dir, base_file)
                # Escribir el JSON de resultados renombrado y formateado
                new_res_name = res_file[:-11] + "_a-cuv.json"
                ruta_res_destino = os.path.join(target_dir, new_res_name)

                try:
                    # Escribir base
                    with open(ruta_base_destino, 'w', encoding='utf-8') as f:
                        json.dump(data, f, indent=4, ensure_ascii=False)

                    # Escribir resultados
                    with open(ruta_res_destino, 'w', encoding='utf-8') as f:
                        json.dump(res_data, f, indent=4, ensure_ascii=False)

                    # Si NO es in-place (es decir, creamos carpeta), eliminamos los archivos origen de la raíz
                    # Si SÍ es in-place, como el nombre del resultados cambia de _a_cuv.json a _a-cuv.json, eliminamos el _a_cuv.json original.
                    if not ya_organizado:
                        os.remove(base_path)
                        os.remove(res_match_path)
                    else:
                        # Si es el mismo archivo base_path (mismo nombre y ruta), al escribirlo en w se sobreescribe, pero por seguridad si es in-place lo manejamos bien.
                        # El archivo de resultados cambia de nombre por lo que hay que borrar el viejo.
                        if os.path.exists(res_match_path) and os.path.normcase(res_match_path) != os.path.normcase(ruta_res_destino):
                            os.remove(res_match_path)

                    mensaje = f"Procesados JSONs en carpeta {folder_name} (Res resultados renombrado a {new_res_name})"
                    resultados['exitosos'].append({"archivo": base_file, "razon": mensaje})
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- {mensaje}</p>")

                except Exception as e:
                    self.emit_fallo(resultados, base_file, f"Error al guardar/eliminar archivos: {e}")

            if self.esta_cancelado:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>Proceso cancelado por el usuario.</p>")

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado en cascada JSON: {e}")

        self.proceso_finalizado.emit(resultados)

    def procesar_solo_cascada_json(self):
        """Formatea en cascada (indent=4) todos los archivos .json encontrados en la ruta seleccionada
        y sus subcarpetas, sin cambiarles el nombre ni moverlos a otras carpetas."""
        import json
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            if not os.path.isdir(self.ruta_carpeta_raiz):
                self.emit_fallo(resultados, "N/A", "La ruta seleccionada no existe o no es un directorio.")
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_INFO};'>Buscando archivos JSON en: {self.ruta_carpeta_raiz} (modo Solo Cascada / In Situ)...</p>"
            )

            archivos_candidatos = []
            for root, dirs, files in os.walk(self.ruta_carpeta_raiz):
                if self.esta_cancelado:
                    break
                for f in files:
                    if f.lower().endswith('.json'):
                        archivos_candidatos.append(os.path.join(root, f))

            if not archivos_candidatos:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos .json en la carpeta raíz ni en subcarpetas.", 'warning')
                self.proceso_finalizado.emit(resultados)
                return

            total = len(archivos_candidatos)
            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_DEFAULT};'>Se encontraron <b>{total}</b> archivo(s) JSON para formatear en cascada (sin mover ni renombrar).</p>"
            )

            procesados = 0
            for ruta_json in archivos_candidatos:
                if self.esta_cancelado:
                    break

                nombre_archivo = os.path.basename(ruta_json)
                rel_path = os.path.relpath(ruta_json, self.ruta_carpeta_raiz)

                data = None
                for enc in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
                    try:
                        with open(ruta_json, 'r', encoding=enc) as f:
                            data = json.load(f)
                            break
                    except Exception:
                        continue

                if data is None:
                    try:
                        with open(ruta_json, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                    except Exception as e:
                        self.emit_fallo(resultados, rel_path, f"Error leyendo o parseando JSON: {e}")
                        continue

                try:
                    with open(ruta_json, 'w', encoding='utf-8') as f:
                        json.dump(data, f, indent=4, ensure_ascii=False)

                    procesados += 1
                    mensaje = f"JSON formateado en cascada: {nombre_archivo}"
                    resultados['exitosos'].append({'archivo': rel_path, 'razon': mensaje})
                    if total <= 50 or procesados % 10 == 0 or procesados == total:
                        self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- ({procesados}/{total}) {rel_path}</p>")
                except Exception as e:
                    self.emit_fallo(resultados, rel_path, f"Error al guardar archivo JSON: {e}")

            if self.esta_cancelado:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>Proceso cancelado por el usuario.</p>")
            else:
                self.progreso_actualizado.emit(
                    f"<br><p style='color:{COLOR_SUCCESS}; font-size:13px;'><b>[RESUMEN SOLO CASCADA]</b>: Se formatearon con éxito <b>{procesados}</b> de <b>{total}</b> archivo(s) JSON en cascada (indent=4) sin mover ni renombrar.</p>"
                )

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado en Solo Cascada JSON: {e}")

        self.proceso_finalizado.emit(resultados)

    def validar_modo_mundial(self):
        import shutil
        import re
        import pypdf
        import pandas as pd

        resultados = {'exitosos': [], 'fallidos': []}
        try:
            if not os.path.isdir(self.ruta_carpeta_raiz):
                self.emit_fallo(resultados, "N/A", "La ruta seleccionada no existe o no es un directorio.")
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_INFO};'>Iniciando validación y organización de <b>Modo Mundial</b>...</p>"
            )

            carpetas_reservadas = {'nuevo_metodo', 'antiguo_metodo', 'metodo_nuevo', 'metodo_antiguo', 'nuevo', 'antiguo'}
            
            # Detectar subcarpetas que no sean las de destino
            subdirs = [
                os.path.join(self.ruta_carpeta_raiz, d)
                for d in os.listdir(self.ruta_carpeta_raiz)
                if os.path.isdir(os.path.join(self.ruta_carpeta_raiz, d)) and d.lower() not in carpetas_reservadas
            ]

            es_modo_subcarpetas = len(subdirs) > 0
            targets = []

            if es_modo_subcarpetas:
                for s in sorted(subdirs):
                    targets.append((os.path.basename(s), s, True))
            else:
                # Si no hay subcarpetas sueltas, revisar si ya están organizadas en NUEVO_METODO / ANTIGUO_METODO
                ya_organizadas = []
                for cat in ['NUEVO_METODO', 'ANTIGUO_METODO']:
                    cat_path = os.path.join(self.ruta_carpeta_raiz, cat)
                    if os.path.isdir(cat_path):
                        for d in sorted(os.listdir(cat_path)):
                            full_d = os.path.join(cat_path, d)
                            if os.path.isdir(full_d):
                                ya_organizadas.append((d, full_d, True))
                
                if ya_organizadas:
                    targets = ya_organizadas
                else:
                    # Si no hay subcarpetas, buscar archivos PDF en la raíz
                    archivos_raiz = [
                        f for f in os.listdir(self.ruta_carpeta_raiz)
                        if f.lower().endswith('.pdf') and not f.lower().endswith('-soporte.pdf')
                    ]
                    for f in sorted(archivos_raiz):
                        targets.append((os.path.splitext(f)[0], os.path.join(self.ruta_carpeta_raiz, f), False))

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_DEFAULT};'>Analizando y organizando <b>{len(targets)}</b> elementos...</p>"
            )

            def parse_monto(pattern, text):
                m = re.search(pattern, text, re.IGNORECASE)
                if m:
                    s = m.group(1).replace('$', '').replace(',', '').strip()
                    try:
                        return float(s)
                    except:
                        return None
                return None

            def determinar_estado_glosa(full_text, doc_code, v_rec, v_obj, v_pag):
                prefijo = doc_code.split('-')[0].upper() if '-' in doc_code else doc_code.upper()
                if prefijo in ['DEV', 'GIN'] or 'tipo devolucin' in full_text.lower() or 'tipo devolucion' in full_text.lower() or 'debe ser radicada nuevamente' in full_text.lower():
                    return 'DEVOLUCION'
                if prefijo == 'OBJ':
                    return 'OBJECION TOTAL'
                if v_pag is not None:
                    if v_pag == 0:
                        return 'OBJECION TOTAL'
                    elif v_pag > 0:
                        if v_obj is not None and v_obj > 0:
                            return 'GLOSA PARCIAL'
                        else:
                            return 'PAGO TOTAL (SIN GLOSA)'
                if v_obj is not None and v_rec is not None:
                    if v_obj >= v_rec and v_rec > 0:
                        return 'OBJECION TOTAL'
                    elif v_obj > 0:
                        return 'GLOSA PARCIAL'
                if v_obj and v_obj > 0:
                    return 'GLOSA PARCIAL'
                if 'rechazo' in full_text.lower() or 'objecin total' in full_text.lower():
                    return 'OBJECION TOTAL'
                if 'aclarar' in full_text.lower():
                    return 'DEVOLUCION'
                return 'LIQUIDACION'

            dir_nuevo = os.path.join(self.ruta_carpeta_raiz, "NUEVO_METODO")
            dir_antiguo = os.path.join(self.ruta_carpeta_raiz, "ANTIGUO_METODO")

            lista_nuevo_parcial = []
            lista_nuevo_devolucion = []
            lista_nuevo_total = []
            lista_antiguo = []
            lista_no_identificados = []
            registros_excel = []

            for nombre_item, ruta_item, es_subcarpeta in targets:
                if self.esta_cancelado:
                    break

                carta_pdf = None
                ruta_carta = None

                if es_subcarpeta:
                    try:
                        archivos = os.listdir(ruta_item)
                    except Exception as e:
                        self.emit_fallo(resultados, nombre_item, f"Error listando carpeta: {e}")
                        continue

                    pdfs = [f for f in archivos if f.lower().endswith('.pdf')]
                    if not pdfs:
                        continue

                    # Prioridad 1: mundial, glosa, liq, obj, dev, gin
                    for f in pdfs:
                        f_low = f.lower()
                        if any(k in f_low for k in ['mundial', 'glosa', 'liq', 'obj', 'dev', 'gin']) and not f_low.endswith('-soporte.pdf'):
                            carta_pdf = f
                            break

                    # Prioridad 2: consecutivo numérico inicial
                    if not carta_pdf:
                        for f in pdfs:
                            f_low = f.lower()
                            if re.match(r'^\d{4,}', f) and not f_low.endswith('-soporte.pdf'):
                                carta_pdf = f
                                break

                    # Prioridad 3: descartar anexos
                    if not carta_pdf:
                        descartes = ['soporte', 'hc', 'epi', 'fur', 'certificado', 'peticion']
                        for f in pdfs:
                            f_low = f.lower()
                            if not any(d in f_low for d in descartes) and f_low != f'{nombre_item.lower()}.pdf':
                                carta_pdf = f
                                break

                    # Prioridad 4: primer PDF no soporte
                    if not carta_pdf:
                        for f in pdfs:
                            if not f.lower().endswith('-soporte.pdf'):
                                carta_pdf = f
                                break

                    if not carta_pdf:
                        continue

                    ruta_carta = os.path.join(ruta_item, carta_pdf)
                else:
                    carta_pdf = os.path.basename(ruta_item)
                    ruta_carta = ruta_item

                rel_path = os.path.relpath(ruta_carta, self.ruta_carpeta_raiz)

                try:
                    reader = pypdf.PdfReader(ruta_carta)
                    full_text = ''
                    for p in reader.pages:
                        full_text += '\n' + (p.extract_text() or '')

                    # Extraer Factura / Reclamación
                    factura = None
                    m_arch = re.search(r'(COEX|FECR|FERR|HAM|EPI|DQX|RAD|[A-Za-z]{3,4})[-_]?(\d+)', carta_pdf, re.IGNORECASE)
                    if m_arch:
                        factura = f"{m_arch.group(1).upper()}{m_arch.group(2)}"
                    else:
                        m_rec = re.search(r'reclamaci[oó]n\s*:?\s*([A-Za-z0-9_-]+)', full_text, re.IGNORECASE)
                        if m_rec:
                            val = m_rec.group(1).strip()
                            if len(val) >= 3 and val.lower() not in ['es', 'de', 'del', 'la', 'para', 'en', 'por', 'con', 'formulada']:
                                factura = val
                        if not factura:
                            m_fac = re.search(r'Facturas?\s*:?\s*([A-Za-z0-9_-]+)', full_text, re.IGNORECASE)
                            if m_fac:
                                val = m_fac.group(1).strip()
                                if len(val) >= 3 and val.lower() not in ['es', 'de', 'del', 'la', 'item']:
                                    factura = val

                    if not factura or len(factura) < 3 or 'formulada' in factura.lower():
                        factura = nombre_item

                    # Extraer Siniestro
                    siniestro = ''
                    m_sin = re.search(r'siniestro\s*(?:No\.?)?\s*:?\s*([0-9-]+)', full_text, re.IGNORECASE)
                    if m_sin:
                        siniestro = m_sin.group(1).strip()

                    # Extraer Radicación
                    radicacion = ''
                    m_rad = re.search(r'(?:radicaci[oó]n\s*:?\s*|)(CMVIQ\w+|RIQ\w+|DIQ\w+)', full_text, re.IGNORECASE)
                    if not m_rad:
                        m_rad = re.search(r'\b([A-Z]{2,}\d*(?:037|034)\d+)\b', full_text)
                    if not m_rad:
                        m_rad = re.search(r'radicaci[oó]n\s*:?\s*([A-Za-z0-9]+)', full_text, re.IGNORECASE)

                    if m_rad:
                        radicacion = m_rad.group(1).strip()

                    # Extraer Código de Documento
                    doc_codes = re.findall(r'\b(DEV-\d+|LIQ-\d+|OBJ-\d+|GNS-LIQ-\d+|GIN-\d+)\b', full_text, re.IGNORECASE)
                    doc_code = doc_codes[0].upper() if doc_codes else ''

                    # Extraer Valores Monetarios
                    v_rec = parse_monto(r'Valor\s+de\s+Reclamaci[oó]n\s*:?\s*[$]?\s*([0-9.,]+)', full_text)
                    v_obj = parse_monto(r'Valor\s+objetado(?:\s+Actual)?\s*:?\s*[$]?\s*([0-9.,]+)', full_text)
                    v_pag = parse_monto(r'Valor\s+Pagado(?:\s+Actual)?\s*:?\s*[$]?\s*([0-9.,]+)', full_text)

                    # Clasificar Método
                    if '037' in radicacion:
                        metodo = 'NUEVO (037)'
                        carpeta_destino_categoria = dir_nuevo
                        nombre_destino_visible = "NUEVO_METODO"
                    elif '034' in radicacion:
                        metodo = 'ANTIGUO (034)'
                        carpeta_destino_categoria = dir_antiguo
                        nombre_destino_visible = "ANTIGUO_METODO"
                    elif 'rpt_solicitud_stro_soat' in full_text or 'sise' in full_text.lower():
                        metodo = 'ANTIGUO (SISE)'
                        radicacion = 'SISE'
                        carpeta_destino_categoria = dir_antiguo
                        nombre_destino_visible = "ANTIGUO_METODO"
                    else:
                        metodo = 'NO DETERMINADO'
                        carpeta_destino_categoria = None
                        nombre_destino_visible = "Sin mover"

                    # Determinar Estado de Glosa
                    estado_glosa = determinar_estado_glosa(full_text, doc_code, v_rec, v_obj, v_pag)

                    # Agrupar para resumen
                    if metodo == 'NUEVO (037)':
                        if estado_glosa == 'GLOSA PARCIAL':
                            lista_nuevo_parcial.append(factura)
                            color_estado = COLOR_SUCCESS
                        elif estado_glosa == 'DEVOLUCION':
                            lista_nuevo_devolucion.append(factura)
                            color_estado = '#e74c3c'  # Rojo
                        elif estado_glosa == 'OBJECION TOTAL':
                            lista_nuevo_total.append(factura)
                            color_estado = '#e67e22'  # Naranja
                        else:
                            color_estado = COLOR_DEFAULT
                    elif 'ANTIGUO' in metodo:
                        lista_antiguo.append(factura)
                        color_estado = '#e67e22'
                    else:
                        lista_no_identificados.append(factura)
                        color_estado = COLOR_ERROR

                    # Mover carpeta o archivo a su carpeta correspondiente
                    ruta_final = ruta_item
                    if carpeta_destino_categoria:
                        os.makedirs(carpeta_destino_categoria, exist_ok=True)
                        dest_item = os.path.join(carpeta_destino_categoria, os.path.basename(ruta_item))
                        if not os.path.exists(dest_item):
                            try:
                                shutil.move(ruta_item, dest_item)
                                ruta_final = dest_item
                            except Exception as em:
                                self.progreso_actualizado.emit(
                                    f"<p style='color:{COLOR_ERROR};'>Error al mover '{nombre_item}': {em}</p>"
                                )
                        else:
                            ruta_final = dest_item

                    # Detalle en el log
                    info_montos = ""
                    if v_pag is not None or v_obj is not None:
                        pag_txt = f"${v_pag:,.0f}" if v_pag is not None else "N/A"
                        obj_txt = f"${v_obj:,.0f}" if v_obj is not None else "N/A"
                        info_montos = f"[Pagado: {pag_txt} | Objetado: {obj_txt}] "

                    msg = (
                        f"Factura: <b>{factura}</b> | Carpeta: {nombre_item} -> "
                        f"<b>{metodo}</b> | "
                        f"<span style='color:{color_estado}; font-weight:bold;'>[{estado_glosa}]</span> "
                        f"{info_montos} "
                        f"<i>-> {nombre_destino_visible}/</i>"
                    )
                    self.progreso_actualizado.emit(f"<p style='margin:2px 0;'>{msg}</p>")

                    item_registro = {
                        'Carpeta': nombre_item,
                        'Factura': factura,
                        'Metodo': metodo,
                        'Estado_Glosa': estado_glosa,
                        'Codigo_Documento': doc_code,
                        'Radicacion': radicacion,
                        'Siniestro': siniestro,
                        'Valor_Reclamado': v_rec,
                        'Valor_Objetado': v_obj,
                        'Valor_Pagado': v_pag,
                        'Archivo_Carta': carta_pdf,
                        'Ubicacion_Final': ruta_final
                    }
                    registros_excel.append(item_registro)

                    if metodo != 'NO DETERMINADO':
                        resultados['exitosos'].append({'archivo': rel_path, 'razon': f"{metodo} [{estado_glosa}]"})
                    else:
                        self.emit_fallo(resultados, rel_path, "No se pudo determinar si es 037 o 034 en carta glosa.")

                except Exception as e:
                    self.emit_fallo(resultados, rel_path, f"Error leyendo PDF: {e}")

            # Generar Excel estructurado con pestañas
            if registros_excel:
                try:
                    df_total = pd.DataFrame(registros_excel)
                    ruta_excel = os.path.join(self.ruta_carpeta_raiz, "Clasificacion_Mundial_Metodos.xlsx")

                    df_nuevo = df_total[df_total['Metodo'] == 'NUEVO (037)']
                    df_antiguo = df_total[df_total['Metodo'].str.startswith('ANTIGUO')]

                    with pd.ExcelWriter(ruta_excel, engine='openpyxl') as writer:
                        df_total.to_excel(writer, sheet_name='Todas_Facturas', index=False)
                        if not df_nuevo.empty:
                            df_nuevo.to_excel(writer, sheet_name='Nuevo_Metodo', index=False)
                        if not df_antiguo.empty:
                            df_antiguo.to_excel(writer, sheet_name='Antiguo_Metodo', index=False)

                    self.progreso_actualizado.emit(
                        f"<br><p style='color:{COLOR_SUCCESS};'>[EXCEL] <b>Reporte Excel completo generado en:</b> {ruta_excel}</p>"
                    )
                except Exception as e:
                    self.progreso_actualizado.emit(
                        f"<p style='color:{COLOR_ERROR};'>No se pudo guardar el archivo Excel: {e}</p>"
                    )

            # Resumen final en log
            total_analizadas = len(registros_excel)
            total_nuevo = len(lista_nuevo_parcial) + len(lista_nuevo_devolucion) + len(lista_nuevo_total)
            
            self.progreso_actualizado.emit("<br><b>================ RESUMEN MODO MUNDIAL ================</b>")
            self.progreso_actualizado.emit(f"<p><b>Total Facturas Procesadas y Separadas:</b> {total_analizadas}</p>")
            
            # Nuevo Método Detallado
            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_SUCCESS}; font-size:13px;'><b>[NUEVO METODO 037] -> Total: {total_nuevo} facturas (Movidas a NUEVO_METODO/)</b></p>"
            )
            self.progreso_actualizado.emit(
                f"<p style='margin-left:15px; color:{COLOR_SUCCESS};'>- <b>Glosas Parciales: {len(lista_nuevo_parcial)}</b></p>"
            )
            if lista_nuevo_parcial:
                self.progreso_actualizado.emit(f"<p style='margin-left:25px; color:{COLOR_DEFAULT};'><i>Lista Parciales:</i> {', '.join(lista_nuevo_parcial)}</p>")

            self.progreso_actualizado.emit(
                f"<p style='margin-left:15px; color:#e74c3c;'>- <b>Devoluciones: {len(lista_nuevo_devolucion)}</b></p>"
            )
            if lista_nuevo_devolucion:
                self.progreso_actualizado.emit(f"<p style='margin-left:25px; color:{COLOR_DEFAULT};'><i>Lista Devoluciones:</i> {', '.join(lista_nuevo_devolucion)}</p>")

            self.progreso_actualizado.emit(
                f"<p style='margin-left:15px; color:#e67e22;'>- <b>Objeciones Totales (Pagado $0): {len(lista_nuevo_total)}</b></p>"
            )
            if lista_nuevo_total:
                self.progreso_actualizado.emit(f"<p style='margin-left:25px; color:{COLOR_DEFAULT};'><i>Lista Objeciones Totales:</i> {', '.join(lista_nuevo_total)}</p>")

            # Antiguo Método
            if lista_antiguo:
                self.progreso_actualizado.emit(
                    f"<br><p style='color:#e67e22; font-size:13px;'><b>[ANTIGUO METODO 034 / SISE] -> Total: {len(lista_antiguo)} facturas (Movidas a ANTIGUO_METODO/)</b></p>"
                )
                self.progreso_actualizado.emit(f"<p style='margin-left:15px; color:{COLOR_DEFAULT};'><i>Lista Antiguo:</i> {', '.join(lista_antiguo)}</p>")

            if lista_no_identificados:
                self.progreso_actualizado.emit(
                    f"<br><p style='color:{COLOR_ERROR}; font-size:13px;'><b>[NO DETERMINADAS]: {len(lista_no_identificados)} facturas</b></p>"
                )
                self.progreso_actualizado.emit(f"<p style='margin-left:15px; color:{COLOR_DEFAULT};'><i>Lista:</i> {', '.join(lista_no_identificados)}</p>")
            self.progreso_actualizado.emit("<b>======================================================</b><br>")

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error general al validar modo mundial: {e}")

        self.proceso_finalizado.emit(resultados)

    def ajustar_cuv_nota_ajuste(self):
        import json
        resultados = {'exitosos': [], 'fallidos': []}
        try:
            if not os.path.isdir(self.ruta_carpeta_raiz):
                self.emit_fallo(resultados, "N/A", "La ruta seleccionada no existe o no es un directorio.")
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_INFO};'>Buscando archivos CUV JSON en: {self.ruta_carpeta_raiz} (búsqueda recursiva)...</p>"
            )

            archivos_candidatos = []
            for root, dirs, files in os.walk(self.ruta_carpeta_raiz):
                if self.esta_cancelado:
                    break
                for f in files:
                    if f.lower().endswith('.json'):
                        archivos_candidatos.append(os.path.join(root, f))

            if not archivos_candidatos:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos .json en la carpeta raíz ni en subcarpetas.", 'warning')
                self.proceso_finalizado.emit(resultados)
                return

            procesados = 0
            modificados = 0
            ya_al_dia = 0

            for ruta_json in archivos_candidatos:
                if self.esta_cancelado:
                    break
                
                nombre_archivo = os.path.basename(ruta_json)
                rel_path = os.path.relpath(ruta_json, self.ruta_carpeta_raiz)
                
                # Cargar JSON con detección de encoding
                data = None
                for enc in ['utf-8', 'latin-1', 'cp1252']:
                    try:
                        with open(ruta_json, 'r', encoding=enc) as f:
                            data = json.load(f)
                            break
                    except Exception:
                        continue

                if data is None or not isinstance(data, dict):
                    continue

                # Determinar si es un archivo CUV
                # Es CUV si tiene CodigoUnicoValidacion o el nombre contiene 'cuv' o 'a-cuv' o 'a_cuv'
                es_cuv = False
                if "CodigoUnicoValidacion" in data or "codigoUnicoValidacion" in data or "cuv" in nombre_archivo.lower():
                    es_cuv = True

                if not es_cuv:
                    continue

                procesados += 1
                modulo_actual = data.get("Modulo") or data.get("modulo")

                if modulo_actual == "NotaAjuste":
                    ya_al_dia += 1
                    # Asegurar que la clave sea 'Modulo' y no 'modulo'
                    if "modulo" in data:
                        del data["modulo"]
                        data["Modulo"] = "NotaAjuste"
                        with open(ruta_json, 'w', encoding='utf-8') as f:
                            json.dump(data, f, indent=4, ensure_ascii=False)
                    resultados['exitosos'].append({'archivo': rel_path, 'razon': "Ya tiene 'Modulo': 'NotaAjuste'"})
                    self.progreso_actualizado.emit(
                        f"<p style='color:{COLOR_DEFAULT};'>- {rel_path} ya contenía 'Modulo': 'NotaAjuste'</p>"
                    )
                    continue

                # Modificar a 'NotaAjuste'
                if "modulo" in data:
                    del data["modulo"]
                data["Modulo"] = "NotaAjuste"

                try:
                    with open(ruta_json, 'w', encoding='utf-8') as f:
                        json.dump(data, f, indent=4, ensure_ascii=False)

                    modificados += 1
                    mensaje = f"CUV actualizado: {rel_path} ('Modulo': '{modulo_actual}' -> <b>'NotaAjuste'</b>)"
                    resultados['exitosos'].append({'archivo': rel_path, 'razon': mensaje})
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>- {mensaje}</p>")
                except Exception as e:
                    self.emit_fallo(resultados, rel_path, f"Error al guardar archivo JSON: {e}")

            if procesados == 0:
                self.progreso_actualizado.emit(
                    f"<p style='color:{COLOR_WARNING};'>No se encontraron archivos CUV JSON (que contengan 'CodigoUnicoValidacion' o nombre con 'cuv').</p>"
                )
            else:
                self.progreso_actualizado.emit(
                    f"<br><p style='color:{COLOR_SUCCESS}; font-size:13px;'><b>[RESUMEN CUV NOTAAJUSTE]</b>: {procesados} archivos CUV identificados ({modificados} modificados a 'NotaAjuste', {ya_al_dia} ya tenían el valor correcto).</p>"
                )

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado en CUV NotaAjuste: {e}")

        self.proceso_finalizado.emit(resultados)

    def procesar_rips_cuv_zip(self):
        """
        Renombra JSONs RIPS base (ej: fecr409731.json) y CUV (ej: resultadosmsps_fecr409731_id...json)
        al formato:
          - 800209891_FECR409731_RIPS.json
          - 800209891_FECR409731_CUV.json
        Y crea el archivo comprimido 800209891_FECR409731.zip con ambos archivos adentro.
        """
        import json
        import zipfile

        resultados = {'exitosos': [], 'fallidos': []}
        nit_defecto = "800209891"

        patron_cuv_msps = re.compile(r"^resultadosmsps_([a-zA-Z0-9]+)_.*\.json$", re.IGNORECASE)
        patron_cuv_ya = re.compile(r"^(\d+)_([a-zA-Z0-9]+)_CUV\.json$", re.IGNORECASE)
        patron_rips_ya = re.compile(r"^(\d+)_([a-zA-Z0-9]+)_RIPS\.json$", re.IGNORECASE)
        patron_rips_base = re.compile(r"^([a-zA-Z]+\d+)\.json$", re.IGNORECASE)

        try:
            if not os.path.isdir(self.ruta_carpeta_raiz):
                self.emit_fallo(resultados, "N/A", "La ruta seleccionada no existe o no es un directorio.")
                self.proceso_finalizado.emit(resultados)
                return

            archivos = [
                f for f in sorted(os.listdir(self.ruta_carpeta_raiz))
                if f.lower().endswith(".json") and os.path.isfile(os.path.join(self.ruta_carpeta_raiz, f))
            ]

            if not archivos:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos .json en la carpeta raíz.", 'warning')
                self.proceso_finalizado.emit(resultados)
                return

            grupos = {}  # factura_upper -> {'rips': path, 'cuv': path, 'nit': nit}

            for archivo in archivos:
                ruta = os.path.join(self.ruta_carpeta_raiz, archivo)

                m_cuv_msps = patron_cuv_msps.match(archivo)
                if m_cuv_msps:
                    fac = m_cuv_msps.group(1).upper()
                    grupos.setdefault(fac, {'rips': None, 'cuv': None, 'nit': nit_defecto})['cuv'] = ruta
                    continue

                m_cuv_ya = patron_cuv_ya.match(archivo)
                if m_cuv_ya:
                    nit_f, fac = m_cuv_ya.group(1), m_cuv_ya.group(2).upper()
                    g = grupos.setdefault(fac, {'rips': None, 'cuv': None, 'nit': nit_f})
                    g['cuv'] = ruta
                    g['nit'] = nit_f
                    continue

                m_rips_ya = patron_rips_ya.match(archivo)
                if m_rips_ya:
                    nit_f, fac = m_rips_ya.group(1), m_rips_ya.group(2).upper()
                    g = grupos.setdefault(fac, {'rips': None, 'cuv': None, 'nit': nit_f})
                    g['rips'] = ruta
                    g['nit'] = nit_f
                    continue

                m_rips_base = patron_rips_base.match(archivo)
                if m_rips_base:
                    fac = m_rips_base.group(1).upper()
                    g = grupos.setdefault(fac, {'rips': None, 'cuv': None, 'nit': nit_defecto})
                    g['rips'] = ruta
                    # Intentar leer NIT del JSON base
                    for enc in ('utf-8', 'utf-8-sig', 'latin-1', 'cp1252'):
                        try:
                            with open(ruta, 'r', encoding=enc) as fj:
                                data = json.load(fj)
                            if isinstance(data, dict):
                                nit_json = str(data.get("numDocumentoIdObligado", "")).strip()
                                if nit_json.isdigit():
                                    g['nit'] = nit_json
                            break
                        except Exception:
                            continue

            if not grupos:
                self.emit_fallo(resultados, "N/A", "No se encontraron archivos RIPS base o CUV (resultadosmsps) reconocibles.", 'warning')
                self.proceso_finalizado.emit(resultados)
                return

            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_INFO};'>Se identificaron <b>{len(grupos)}</b> factura(s) para renombrar (RIPS/CUV) y comprimir en ZIP.</p>"
            )

            zips_creados = 0
            for fac, info in sorted(grupos.items()):
                if self.esta_cancelado:
                    break

                nit = info.get('nit') or nit_defecto
                ruta_rips = info.get('rips')
                ruta_cuv = info.get('cuv')

                ruta_rips_final = os.path.join(self.ruta_carpeta_raiz, f"{nit}_{fac}_RIPS.json")
                ruta_cuv_final = os.path.join(self.ruta_carpeta_raiz, f"{nit}_{fac}_CUV.json")
                ruta_zip_final = os.path.join(self.ruta_carpeta_raiz, f"{nit}_{fac}.zip")

                # Renombrar RIPS
                if ruta_rips and os.path.normcase(ruta_rips) != os.path.normcase(ruta_rips_final):
                    try:
                        if os.path.exists(ruta_rips_final):
                            os.remove(ruta_rips_final)
                        os.rename(ruta_rips, ruta_rips_final)
                        self.progreso_actualizado.emit(
                            f"<p style='color:{COLOR_DEFAULT};'>- RIPS: {os.path.basename(ruta_rips)} ➔ <b>{os.path.basename(ruta_rips_final)}</b></p>"
                        )
                    except Exception as e:
                        self.emit_fallo(resultados, os.path.basename(ruta_rips), f"Error renombrando RIPS: {e}")
                        continue
                elif ruta_rips:
                    ruta_rips_final = ruta_rips

                # Renombrar CUV
                if ruta_cuv and os.path.normcase(ruta_cuv) != os.path.normcase(ruta_cuv_final):
                    try:
                        if os.path.exists(ruta_cuv_final):
                            os.remove(ruta_cuv_final)
                        os.rename(ruta_cuv, ruta_cuv_final)
                        self.progreso_actualizado.emit(
                            f"<p style='color:{COLOR_DEFAULT};'>- CUV: {os.path.basename(ruta_cuv)} ➔ <b>{os.path.basename(ruta_cuv_final)}</b></p>"
                        )
                    except Exception as e:
                        self.emit_fallo(resultados, os.path.basename(ruta_cuv), f"Error renombrando CUV: {e}")
                        continue
                elif ruta_cuv:
                    ruta_cuv_final = ruta_cuv

                # Crear ZIP si existen ambos archivos
                tiene_rips = bool(ruta_rips and os.path.isfile(ruta_rips_final))
                tiene_cuv = bool(ruta_cuv and os.path.isfile(ruta_cuv_final))

                if tiene_rips and tiene_cuv:
                    try:
                        with zipfile.ZipFile(ruta_zip_final, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
                            zf.write(ruta_rips_final, arcname=os.path.basename(ruta_rips_final))
                            zf.write(ruta_cuv_final, arcname=os.path.basename(ruta_cuv_final))
                        zips_creados += 1
                        mensaje = f"ZIP creado: <b>{os.path.basename(ruta_zip_final)}</b> (RIPS + CUV)"
                        resultados['exitosos'].append({'archivo': fac, 'razon': mensaje})
                        self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>✔ {mensaje}</p>")
                    except Exception as e:
                        self.emit_fallo(resultados, fac, f"Error creando ZIP {os.path.basename(ruta_zip_final)}: {e}")
                else:
                    faltante = "CUV" if tiene_rips else "RIPS"
                    self.emit_fallo(
                        resultados,
                        fac,
                        f"Par incompleto (falta archivo {faltante}). Se renombró el existente pero no se generó .zip.",
                        'warning',
                    )

            if self.esta_cancelado:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>Proceso cancelado por el usuario.</p>")
            else:
                self.progreso_actualizado.emit(
                    f"<br><p style='color:{COLOR_SUCCESS}; font-size:13px;'><b>[RESUMEN RIPS/CUV + ZIP]</b>: {zips_creados} archivo(s) .zip generados correctamente.</p>"
                )

        except Exception as e:
            self.emit_fallo(resultados, "CRÍTICO", f"Error inesperado en RIPS/CUV + ZIP: {e}")

        self.proceso_finalizado.emit(resultados)


