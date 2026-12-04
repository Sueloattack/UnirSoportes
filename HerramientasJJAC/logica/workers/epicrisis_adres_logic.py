import os
import re
from pathlib import Path
from PySide6.QtCore import QObject, Signal

try:
    from pypdf import PdfWriter, PdfReader
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False

# --- COLORES ---
COLOR_INFO = "#5DADE2"
COLOR_SUCCESS = "#2ECC71"
COLOR_WARNING = "#F39C12"
COLOR_ERROR = "#E74C3C"
COLOR_DEFAULT = "#ECF0F1"

class EpicrisisAdresWorker(QObject):
    progreso_actualizado = Signal(str)
    proceso_finalizado = Signal(dict)

    def __init__(self, parametros, modo="unir"):
        super().__init__()
        self.parametros = parametros
        self.modo = modo
        self.esta_cancelado = False

    def cancelar(self):
        self.esta_cancelado = True

    def ejecutar(self):
        if not PYPDF_AVAILABLE:
            self.proceso_finalizado.emit({'error': "Error: Instala pypdf ejecutando: pip install pypdf"})
            return

        try:
            if self.modo == "unir":
                self._unificar_solo_epicris()
            elif self.modo == "limpieza_total":
                self._limpieza_total_extrema()
            elif self.modo == "limpieza_automatica":
                self._limpieza_automatica_subcarpetas()
            elif self.modo == "eliminar_respuesta_adres":
                self._eliminar_respuesta_adres_en_epicrisis()
            else:
                self.proceso_finalizado.emit({'error': f"Modo desconocido: {self.modo}"})
        except Exception as e:
            self.proceso_finalizado.emit({'error': str(e)})

    def _unificar_solo_epicris(self):
        lista_ids = self.parametros.get('lista_ids', [])
        ruta_rta = self.parametros.get('ruta_respuestas')
        ruta_sop = self.parametros.get('ruta_soportes')
        
        self.progreso_actualizado.emit(f"<p style='color:{COLOR_INFO};'>Iniciando UNION de RTA a EPICRIS para {len(lista_ids)} IDs...</p>")

        for fid in lista_ids:
            if self.esta_cancelado: return self.proceso_finalizado.emit({'estado': 'cancelado'})
            
            # Búsqueda manual para ignorar mayúsculas/minúsculas en extensión (Windows/Linux safe)
            archivo_rta = None
            for root, dirs, files in os.walk(ruta_rta):
                for f in files:
                    if fid.lower() in f.lower() and f.lower().endswith(".pdf"):
                        archivo_rta = os.path.join(root, f)
                        break
                if archivo_rta: break

            if not archivo_rta:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[!] No existe respuesta para {fid} en {ruta_rta}</p>")
                continue

            soportes = []
            for root, dirs, files in os.walk(ruta_sop):
                for f in files:
                    if f"_{fid}_" in f and "EPICRIS" in f.upper() and f.lower().endswith(".pdf"):
                        soportes.append(os.path.join(root, f))
            
            if not soportes:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[!] No se encontraron soportes EPICRIS válidos para {fid}</p>")

            for s_path in soportes:
                try:
                    s_name = os.path.basename(s_path)
                    if os.path.abspath(s_path) == os.path.abspath(archivo_rta): continue
                    m = PdfWriter()
                    m.append(archivo_rta)
                    m.append(str(s_path))
                    with open(str(s_path) + ".tmp", "wb") as f: m.write(f)
                    m.close()
                    os.replace(str(s_path) + ".tmp", str(s_path))
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>[OK] Rta pegada en EPICRIS: {s_name}</p>")
                except Exception as e:
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_ERROR};'>[ERROR] {e} en org. {s_name}</p>")

        self.proceso_finalizado.emit({'estado': 'completado'})

    def _limpieza_total_extrema(self):
        lista_ids = self.parametros.get('lista_ids', [])
        ruta_rta = self.parametros.get('ruta_respuestas')
        ruta_sop = self.parametros.get('ruta_soportes')

        self.progreso_actualizado.emit(f"<p style='color:{COLOR_INFO};'>Iniciando LIMPIEZA TOTAL por ID...</p>")

        for fid in lista_ids:
            if self.esta_cancelado: return self.proceso_finalizado.emit({'estado': 'cancelado'})
            
            archivo_rta = next((str(f) for f in Path(ruta_rta).rglob(f"*{fid}*.pdf")), None)
            if not archivo_rta:
                self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[!] Sin rta original para medir. Saltando {fid}</p>")
                continue
            
            paginas_rta = len(PdfReader(archivo_rta).pages)
            archivos_a_limpiar = list(Path(ruta_sop).rglob(f"*{fid}*.pdf"))

            for path_pdf in archivos_a_limpiar:
                if self.esta_cancelado: return self.proceso_finalizado.emit({'estado': 'cancelado'})
                if os.path.abspath(path_pdf) == os.path.abspath(archivo_rta): continue

                try:
                    reader = PdfReader(str(path_pdf))
                    total = len(reader.pages)

                    if total > paginas_rta:
                        texto_pdf = (reader.pages[0].extract_text() or "")[:500]
                        texto_rta = (PdfReader(archivo_rta).pages[0].extract_text() or "")[:500]
                        
                        if texto_pdf == texto_rta:
                            writer = PdfWriter()
                            for i in range(paginas_rta, total):
                                writer.add_page(reader.pages[i])
                            temp = str(path_pdf) + ".tmp"
                            with open(temp, "wb") as f: writer.write(f)
                            os.replace(temp, str(path_pdf))
                            self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>[LIMPIO] {path_pdf.name} (coincidencia confirmada)</p>")
                        else:
                            self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[SKIP] {path_pdf.name}: Contenido distinto.</p>")
                except Exception as e:
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_ERROR};'>[ERROR] En {path_pdf.name}: {e}</p>")

        self.proceso_finalizado.emit({'estado': 'completado'})

    def _limpieza_automatica_subcarpetas(self):
        ruta_raiz = self.parametros.get('ruta_raiz')
        
        self.progreso_actualizado.emit(f"<p style='color:{COLOR_INFO};'>Iniciando LIMPIEZA AUTOMATICA POR CARPETAS...</p>")

        if not os.path.isdir(ruta_raiz):
            return self.proceso_finalizado.emit({'error': f"Error: '{ruta_raiz}' no es un directorio válido."})

        carpetas = [d for d in Path(ruta_raiz).iterdir() if d.is_dir() and d.name.upper() not in ["VALIDACION", "VALIDADORECAT_2026"]]
        
        for carpeta in carpetas:
            if self.esta_cancelado: return self.proceso_finalizado.emit({'estado': 'cancelado'})
            fid = carpeta.name
            
            archivos_pdf = [f for f in carpeta.iterdir() if f.is_file() and f.name.lower().endswith(".pdf")]
            nombres_validos = [f"coex{fid.lower()}.pdf", f"fecr{fid.lower()}.pdf", f"{fid.lower()}.pdf"]
            
            archivo_rta = next((f for f in archivos_pdf if f.name.lower() in nombres_validos), None)
            archivo_epi = next((f for f in archivos_pdf if "epicris" in f.name.lower()), None)

            if archivo_rta and archivo_epi:
                try:
                    reader_rta = PdfReader(str(archivo_rta))
                    paginas_rta = len(reader_rta.pages)
                    
                    reader_epi = PdfReader(str(archivo_epi))
                    total_epi = len(reader_epi.pages)

                    if total_epi > paginas_rta:
                        texto_rta_pag1 = (reader_rta.pages[0].extract_text() or "")[:500]
                        texto_epi_pag1 = (reader_epi.pages[0].extract_text() or "")[:500]

                        if texto_rta_pag1 == texto_epi_pag1:
                            writer = PdfWriter()
                            for i in range(paginas_rta, total_epi):
                                writer.add_page(reader_epi.pages[i])
                            
                            temp = str(archivo_epi) + ".tmp"
                            with open(temp, "wb") as f: writer.write(f)
                            os.replace(temp, str(archivo_epi))
                            self.progreso_actualizado.emit(f"<p style='color:{COLOR_SUCCESS};'>[LIMPIO] {archivo_epi.name} (se quitaron {paginas_rta} págs)</p>")
                        else:
                            self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[SKIP] {archivo_epi.name}: El primer txt no coincide con {archivo_rta.name}</p>")
                    else:
                        self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[INFO] {archivo_epi.name} tiene menos páginas que {archivo_rta.name}. Se omite.</p>")
                except Exception as e:
                    self.progreso_actualizado.emit(f"<p style='color:{COLOR_ERROR};'>[ERROR] {e} en carpeta {fid}</p>")
            else:
                if not archivo_rta: self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[!] Rta falante en la carpeta {fid}</p>")
                if not archivo_epi: self.progreso_actualizado.emit(f"<p style='color:{COLOR_WARNING};'>[!] Epicris faltante en la carpeta {fid}</p>")

        self.proceso_finalizado.emit({'estado': 'completado'})

    @staticmethod
    def es_pagina_respuesta_glosa_adres(texto_pagina: str) -> tuple[bool, str]:
        """
        Detecta si una página de un PDF pertenece a una Respuesta a Glosa ADRES en cualquiera
        de sus dos formatos conocidos, evitando falsos positivos en FURIPS o Proformas.

        Returns:
            (es_respuesta, formato_detectado)
        """
        if not texto_pagina:
            return False, ""

        t = re.sub(r"\s+", " ", texto_pagina).upper()

        # Exclusiones explícitas: FURIPS contiene una casilla "Respuesta a glosa" y Proforma no es respuesta
        if "FORMULARIO UNICO DE RECLAMACION" in t or "PERSONAS JURIDICAS - FURIPS" in t:
            return False, ""
        if "PAQUETE NO.:" in t and "RADICADO ADRES NO.:" in t and "RECLAMACION OBJETO DE" in t:
            return False, ""

        # Formato 1: Encabezado "RESPUESTA A GLOSA PRACTICADA" presente en todas sus páginas
        if "RESPUESTA A GLOSA PRACTICADA" in t:
            return True, "F1 (RESPUESTA A GLOSA PRACTICADA)"

        # Formato 2: Formato tabla/resumen CLINICA ASOTRAUMA SAS ("RESPUESTA A GLOSA")
        if "RESPUESTA A GLOSA" in t:
            marcadores_f2 = (
                "MOTIVO DE GLOSA/RESPUESTA",
                "DEVOLUCION - GLOSA TOTAL - GLOSA PARCIAL",
                "POR LA PRESENTE ME PERMITO CONTESTAR A USTEDES LA GLOSA",
                "GLOSAS Y AUDITORÍA DE CUENTAS MÉDICAS",
                "GLOSAS Y AUDITORIA DE CUENTAS MEDICAS",
            )
            if any(m in t for m in marcadores_f2):
                return True, "F2 (RESPUESTA A GLOSA - ASOTRAUMA)"
            if "VR FACTURADO" in t and "VR GLOSADO" in t:
                return True, "F2 (RESPUESTA A GLOSA - ASOTRAUMA)"
            if "VALOR TOTAL FACTURA:" in t and "VALOR GLOSADO" in t and "VALOR REFUTADO:" in t:
                return True, "F2 (RESPUESTA A GLOSA - ASOTRAUMA)"

        return False, ""

    def _eliminar_respuesta_adres_en_epicrisis(self):
        """
        Recorre la ruta de la cuenta de cobro, localiza todos los archivos EPICRIS (ej. *_EPICRIS.pdf)
        en sus subcarpetas (o en la raíz) y elimina las páginas correspondientes a Respuestas de Glosa
        (Formato 1 y Formato 2), conservando el resto del documento intacto.
        """
        ruta_raiz = self.parametros.get('ruta_raiz', '')
        self.progreso_actualizado.emit(
            f"<p style='color:{COLOR_INFO};'>Iniciando eliminación de Respuestas ADRES en archivos EPICRISIS...</p>"
            f"<p style='color:{COLOR_DEFAULT};'>Ruta: {ruta_raiz}</p>"
        )

        if not os.path.isdir(ruta_raiz):
            return self.proceso_finalizado.emit({'error': f"Error: '{ruta_raiz}' no es un directorio válido."})

        # Buscar archivos EPICRIS (priorizando *_EPICRIS*.pdf en subcarpetas o raíz)
        archivos_epicris = []
        for root, dirs, files in os.walk(ruta_raiz):
            dirs[:] = [d for d in sorted(dirs) if d.upper() not in ("VALIDACION", "VALIDADORECAT_2026")]
            for fn in sorted(files):
                if fn.lower().endswith(".pdf") and "epicris" in fn.lower():
                    # Evitar tocar archivos auxiliares si existe el principal *_EPICRIS.pdf en la misma carpeta
                    archivos_epicris.append(os.path.join(root, fn))

        if not archivos_epicris:
            self.progreso_actualizado.emit(
                f"<p style='color:{COLOR_WARNING};'>No se encontraron archivos PDF con 'EPICRIS' en el nombre.</p>"
            )
            return self.proceso_finalizado.emit({'estado': 'completado', 'limpiados': 0, 'sin_cambios': 0, 'errores': 0})

        self.progreso_actualizado.emit(
            f"<p style='color:{COLOR_DEFAULT};'>Se encontraron <b>{len(archivos_epicris)}</b> archivo(s) EPICRIS para analizar.</p>"
        )

        limpiados = 0
        sin_cambios = 0
        errores = 0
        total_paginas_eliminadas = 0

        for ruta_pdf in archivos_epicris:
            if self.esta_cancelado:
                return self.proceso_finalizado.emit({'estado': 'cancelado'})

            rel_path = os.path.relpath(ruta_pdf, ruta_raiz)
            try:
                reader = PdfReader(ruta_pdf)
                total_pags = len(reader.pages)
                paginas_a_eliminar = []
                formatos_vistos = set()

                for idx, pagina in enumerate(reader.pages):
                    texto = pagina.extract_text() or ""
                    es_rta, fmt = self.es_pagina_respuesta_glosa_adres(texto)
                    if es_rta:
                        paginas_a_eliminar.append(idx)
                        formatos_vistos.add(fmt)

                if not paginas_a_eliminar:
                    sin_cambios += 1
                    continue

                if len(paginas_a_eliminar) >= total_pags:
                    self.progreso_actualizado.emit(
                        f"<p style='color:{COLOR_WARNING};'>[OMITIDO] {rel_path}: todas sus páginas ({total_pags}) parecen ser respuesta de glosa; no se vacía el archivo por seguridad.</p>"
                    )
                    sin_cambios += 1
                    continue

                set_eliminar = set(paginas_a_eliminar)
                writer = PdfWriter()
                for idx in range(total_pags):
                    if idx not in set_eliminar:
                        writer.add_page(reader.pages[idx])

                temp_path = ruta_pdf + ".tmp_clean.pdf"
                with open(temp_path, "wb") as f_out:
                    writer.write(f_out)
                writer.close()
                os.replace(temp_path, ruta_pdf)

                limpiados += 1
                total_paginas_eliminadas += len(paginas_a_eliminar)
                pags_nuevas = total_pags - len(paginas_a_eliminar)
                self.progreso_actualizado.emit(
                    f"<p style='color:{COLOR_SUCCESS};'>[LIMPIO] <b>{rel_path}</b>: se eliminaron {len(paginas_a_eliminar)} pág(s) "
                    f"[{', '.join(sorted(formatos_vistos))}] ({total_pags} ➔ {pags_nuevas} págs).</p>"
                )
            except Exception as e:
                errores += 1
                self.progreso_actualizado.emit(
                    f"<p style='color:{COLOR_ERROR};'>[ERROR] {rel_path}: {e}</p>"
                )

        self.progreso_actualizado.emit(
            f"<br><p style='color:{COLOR_INFO}; font-weight:bold;'>"
            f"Resumen: {limpiados} archivo(s) limpiado(s) ({total_paginas_eliminadas} págs eliminadas), "
            f"{sin_cambios} sin cambios, {errores} error(es).</p>"
        )
        self.proceso_finalizado.emit({
            'estado': 'completado',
            'limpiados': limpiados,
            'sin_cambios': sin_cambios,
            'errores': errores,
            'paginas_eliminadas': total_paginas_eliminadas,
        })
