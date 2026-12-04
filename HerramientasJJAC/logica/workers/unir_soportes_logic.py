# logica/logica_unir_soportes.py
import os
import re
from PySide6.QtCore import QObject, Signal

# Importamos los módulos de la nueva estructura
from logica.core import gestor_archivos
from logica.core import identificador_archivos
from logica.core import procesador_pdf

class UnirSoportesWorker(QObject):
    """
    Clase que ejecuta la lógica de negocio en un hilo de trabajo para no bloquear la GUI.
    Emite señales para comunicar el progreso y los resultados.
    """
    progreso_actualizado = Signal(str, float)
    proceso_finalizado = Signal(dict)
    barra_progreso_actualizada = Signal(float)

    def __init__(self, ruta_carpeta_raiz, modo, solo_soportes=False, filtro_facturas=None, modo_proforma=False, ruta_poder=None):
        super().__init__()
        self.ruta_carpeta_raiz = ruta_carpeta_raiz
        self.modo = modo
        self.solo_soportes = solo_soportes
        self.filtro_facturas = filtro_facturas or []
        self.modo_proforma = modo_proforma
        self.ruta_poder = ruta_poder
        self.esta_cancelado = False
        # Paleta de colores para logs HTML
        self.color_texto = "#ecf0f1"
        self.color_exito = "#2ecc71"
        self.color_error = "#e74c3c"
        self.color_advertencia = "#f39c12"
        self.color_info = "#3498db"

    def ejecutar(self):
        """
        Función principal que orquesta el proceso. Será llamada por el hilo.
        """
        resultados = {'exitosos': [], 'fallidos': []}
        
        subcarpetas = gestor_archivos.listar_subdirectorios(self.ruta_carpeta_raiz)
        subcarpetas.sort(key=lambda path: self._extraer_numero_de_cadena(os.path.basename(path)))

        if not subcarpetas:
            mensaje = "Error: No se encontraron subcarpetas para procesar."
            resultados['fallidos'].append({"carpeta": "N/A", "razon": mensaje})
            self.proceso_finalizado.emit(resultados)
            return

        # Aplicar filtro de facturas si se proporcionó
        if self.filtro_facturas and len(self.filtro_facturas) > 0:
            criterios = []
            for raw in self.filtro_facturas:
                t = raw.strip().upper()
                if not t:
                    continue
                m_sn = re.search(r'(FECR|FCR|COEX|FERR|FERD)[-_\s]*(\d+)', t)
                if m_sn:
                    serie = m_sn.group(1)
                    numero = m_sn.group(2)
                    criterios.append((t, serie, numero))
                else:
                    nums = re.findall(r'\d+', t)
                    numero = nums[-1] if nums else ""
                    criterios.append((t, "", numero))

            def _series_compatibles(s1: str, s2: str) -> bool:
                if not s1 or not s2:
                    return True
                if s1 == s2:
                    return True
                return s1 in ('FECR', 'FCR') and s2 in ('FECR', 'FCR')

            def _extraer_series_texto(texto: str) -> set[str]:
                return set(re.findall(r'(FECR|FCR|COEX|FERR|FERD)', texto))

            def _carpeta_coincide(sc_path: str) -> bool:
                nom_base = os.path.basename(sc_path).upper()
                archivos_carpeta = None
                for raw_t, serie, numero in criterios:
                    if numero:
                        pat_num = re.compile(rf'(?<!\d){re.escape(numero)}(?!\d)')
                        # 1. Revisar nombre de la subcarpeta
                        if pat_num.search(nom_base):
                            series_nom = _extraer_series_texto(nom_base)
                            if not serie or not series_nom or any(_series_compatibles(serie, s) for s in series_nom):
                                # Si el filtro exige serie y la carpeta solo tiene el número, validar que no haya conflicto con archivos internos
                                if serie and not series_nom:
                                    if archivos_carpeta is None:
                                        try:
                                            archivos_carpeta = [a.upper() for a in os.listdir(sc_path)]
                                        except Exception:
                                            archivos_carpeta = []
                                    series_arch = set()
                                    for a_up in archivos_carpeta:
                                        if pat_num.search(a_up):
                                            series_arch.update(_extraer_series_texto(a_up))
                                    if not series_arch or any(_series_compatibles(serie, s) for s in series_arch):
                                        return True
                                else:
                                    return True
                        # 2. Revisar nombres de archivos dentro de la subcarpeta
                        if archivos_carpeta is None:
                            try:
                                archivos_carpeta = [a.upper() for a in os.listdir(sc_path)]
                            except Exception:
                                archivos_carpeta = []
                        for a_up in archivos_carpeta:
                            if not a_up.endswith('.PDF'):
                                continue
                            if serie:
                                if re.search(rf'(?<![A-Z])(?:{re.escape(serie)}|{"FCR" if serie == "FECR" else "FECR" if serie == "FCR" else re.escape(serie)})[-_\s]*{re.escape(numero)}(?!\d)', a_up):
                                    return True
                            else:
                                if pat_num.search(a_up):
                                    return True
                    else:
                        if raw_t in nom_base:
                            return True
                return False

            subcarpetas_filtradas = [sc for sc in subcarpetas if _carpeta_coincide(sc)]

            if not subcarpetas_filtradas:
                mensaje = f"Ninguna subcarpeta coincidió con el filtro de facturas ({len(self.filtro_facturas)} especificadas)."
                resultados['fallidos'].append({"carpeta": "Filtro", "razon": mensaje})
                self.proceso_finalizado.emit(resultados)
                return

            subcarpetas = subcarpetas_filtradas

        total_carpetas = len(subcarpetas)
        for i, ruta_carpeta in enumerate(subcarpetas):
            if self.esta_cancelado:
                resultados['fallidos'].append({"carpeta": "N/A", "razon": "Proceso cancelado por el usuario."})
                break
            
            nombre_carpeta = os.path.basename(ruta_carpeta)
            porcentaje = (i + 1) / total_carpetas * 100
            
            self.progreso_actualizado.emit(nombre_carpeta, porcentaje)
            self.barra_progreso_actualizada.emit(porcentaje)
            
            self._procesar_carpeta(ruta_carpeta, nombre_carpeta, resultados)

        self.proceso_finalizado.emit(resultados)

    def _procesar_carpeta(self, ruta_carpeta, nombre_carpeta, resultados):
        """Refactorizado para procesar una carpeta y devolver el resultado como HTML."""
        try:
            if self.modo == "ADRES":
                if self.modo_proforma:
                    self._procesar_carpeta_adres_proforma(ruta_carpeta, nombre_carpeta, resultados)
                else:
                    self._procesar_carpeta_adres(ruta_carpeta, nombre_carpeta, resultados)
            else:  # "Aseguradoras"
                self._procesar_carpeta_aseguradoras(ruta_carpeta, nombre_carpeta, resultados)
        except Exception as e:
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": f"Error inesperado: {e}"})

    def cancelar(self):
        self.esta_cancelado = True

    def _extraer_numero_de_cadena(self, s):
        """Extrae el primer número de una cadena. Usado para ordenar carpetas."""
        match = re.search(r'\d+', s)
        return int(match.group()) if match else 99999999

    def _procesar_carpeta_aseguradoras(self, ruta_carpeta, nombre_carpeta, resultados):
        """Procesa una única carpeta para el modo Aseguradoras."""
        archivos_pdf = gestor_archivos.obtener_archivos_pdf(ruta_carpeta)
        if not archivos_pdf:
            return

        documentos = identificador_archivos.identificar_documentos_aseguradoras(archivos_pdf, ruta_carpeta)
        
        carta_glosa = documentos['carta_glosa']
        respuesta_glosa = documentos['respuesta_glosa']
        soportes = documentos['soportes']

        # MODO SOLO SOPORTES
        if self.solo_soportes:
            if not respuesta_glosa:
                resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": "No se encontró la Respuesta Glosa (archivo destino)."})
                return
            
            # Verificar qué soportes ya están unidos
            soportes_faltantes = []
            for soporte in soportes:
                try:
                    ya_unido = procesador_pdf.verificar_fusion_por_contenido(
                        ruta_pdf_destino=respuesta_glosa['path'],
                        ruta_pdf_fuente=soporte
                    )
                    if not ya_unido:
                        soportes_faltantes.append(soporte)
                except Exception:
                    soportes_faltantes.append(soporte)  # Si hay error, asumir que falta
            
            if not soportes_faltantes:
                mensaje = f"Todos los {len(soportes)} soportes ya están unidos."
                resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
                return
            
            # Unir solo los soportes faltantes
            try:
                soportes_faltantes.sort()
                procesador_pdf.fusionar_pdfs_en_destino(
                    ruta_pdf_destino=respuesta_glosa['path'],
                    rutas_pdf_fuentes=soportes_faltantes
                )
                ya_unidos = len(soportes) - len(soportes_faltantes)
                mensaje = f"✅ {ya_unidos} soportes ya unidos, {len(soportes_faltantes)} soportes agregados."
                resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
            except Exception as e:
                razon = f"Error al unir soportes: {e}"
                resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})
            return

        # MODO NORMAL (con Carta Glosa)
        if not carta_glosa:
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": "No se encontró la Carta Glosa."})
            return

        if not respuesta_glosa:
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": "No se encontró la Respuesta Glosa."})
            return
            
        if respuesta_glosa['type'] == 'VERIFICABLE':
            serie_carta = carta_glosa['serie'].upper()
            serie_resp = respuesta_glosa['serie'].upper()
            num_carta = str(carta_glosa['numero'])
            num_resp = str(respuesta_glosa['numero'])

            series_compatibles = (serie_carta == serie_resp) or (serie_carta in ('FECR', 'FCR') and serie_resp in ('FECR', 'FCR'))

            if not series_compatibles or num_carta != num_resp:
                razon = f"Discrepancia Serie/Número. Carta: {serie_carta}-{num_carta}, Respuesta: {serie_resp}-{num_resp}"
                resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})
                return
                
        try:
            ya_procesado = procesador_pdf.verificar_fusion_por_contenido(
                ruta_pdf_destino=respuesta_glosa['path'],
                ruta_pdf_fuente=carta_glosa['path']
            )
            if ya_procesado:
                mensaje = "Validación de contenido correcta. La Carta Glosa ya está unida."
                resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
                return
        except Exception as e:
            razon = f"Error al verificar el contenido del archivo: {e}"
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})
            return
            
        archivos_a_fusionar = [carta_glosa['path']] + soportes
        archivos_a_fusionar.sort()

        try:
            procesador_pdf.fusionar_pdfs_en_destino(
                ruta_pdf_destino=respuesta_glosa['path'],
                rutas_pdf_fuentes=archivos_a_fusionar
            )
            mensaje = f"¡Unión exitosa! Se anexó la Carta Glosa y {len(soportes)} soporte(s)."
            resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
        except Exception as e:
            razon = f"Error crítico al intentar unir los PDFs: {e}"
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})

    def _procesar_carpeta_adres(self, ruta_carpeta, nombre_carpeta, resultados):
        """Procesa una única carpeta según las reglas de ADRES."""
        archivos_pdf = gestor_archivos.obtener_archivos_pdf(ruta_carpeta)
        if not archivos_pdf:
            return

        documentos = identificador_archivos.identificar_documentos_adres(archivos_pdf, ruta_carpeta)
        
        epicrisis = documentos['epicrisis']
        respuesta_glosa = documentos['respuesta_glosa']
        soportes = documentos['soportes']

        # MODO SOLO SOPORTES
        if self.solo_soportes:
            if not epicrisis:
                resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": "Modo ADRES: No se encontró el archivo de Epicrisis (archivo destino)."})
                return
            
            # Verificar qué soportes ya están unidos
            soportes_faltantes = []
            for soporte in soportes:
                try:
                    ya_unido = procesador_pdf.verificar_fusion_por_contenido(
                        ruta_pdf_destino=epicrisis['path'],
                        ruta_pdf_fuente=soporte
                    )
                    if not ya_unido:
                        soportes_faltantes.append(soporte)
                except Exception:
                    soportes_faltantes.append(soporte)  # Si hay error, asumir que falta
            
            if not soportes_faltantes:
                mensaje = f"Todos los {len(soportes)} soportes ya están unidos a la Epicrisis."
                resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
                return
            
            # Unir solo los soportes faltantes
            try:
                soportes_faltantes.sort()
                procesador_pdf.fusionar_pdfs_en_destino(
                    ruta_pdf_destino=epicrisis['path'],
                    rutas_pdf_fuentes=soportes_faltantes
                )
                ya_unidos = len(soportes) - len(soportes_faltantes)
                mensaje = f"✅ {ya_unidos} soportes ya unidos, {len(soportes_faltantes)} soportes agregados a Epicrisis."
                resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
            except Exception as e:
                razon = f"Error al unir soportes a Epicrisis: {e}"
                resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})
            return

        # MODO NORMAL (con Respuesta Glosa)
        if not epicrisis:
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": "Modo ADRES: No se encontró el archivo de Epicrisis."})
            return

        if not respuesta_glosa:
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": "Modo ADRES: No se encontró el archivo de Respuesta Glosa."})
            return
            
        if procesador_pdf.verificar_fusion_por_contenido(
            ruta_pdf_destino=epicrisis['path'], 
            ruta_pdf_fuente=respuesta_glosa['path']
        ):
            mensaje = "Validación correcta. La Respuesta Glosa ya parece estar unida a la Epicrisis."
            resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
            return
            
        try:
            escritor = procesador_pdf.pypdf.PdfWriter()

            lector_respuesta = procesador_pdf.pypdf.PdfReader(respuesta_glosa['path'])
            for pagina in lector_respuesta.pages:
                escritor.add_page(pagina)

            lector_epicrisis = procesador_pdf.pypdf.PdfReader(epicrisis['path'])
            for pagina in lector_epicrisis.pages:
                escritor.add_page(pagina)
            
            soportes.sort()
            for ruta_soporte in soportes:
                lector_soporte = procesador_pdf.pypdf.PdfReader(ruta_soporte)
                for pagina in lector_soporte.pages:
                    escritor.add_page(pagina)

            ruta_salida = procesador_pdf.normalizar_ruta_pdf(epicrisis['path'])
            with open(ruta_salida, 'wb') as archivo_salida:
                escritor.write(archivo_salida)
            
            # Si el nombre cambió (por la extensión), el original ya no es "epicrisis['path']" 
            # pero en este flujo ADRES estamos sobrescribiendo la epicrisis original.
            # Si la extensión cambió, eliminamos el .PDF antiguo.
            if ruta_salida != epicrisis['path'] and os.path.exists(epicrisis['path']):
                try:
                    os.remove(epicrisis['path'])
                except Exception:
                    pass

            mensaje = f"¡Unión ADRES exitosa! Se unió Respuesta + Epicrisis + {len(soportes)} soporte(s) en '{os.path.basename(ruta_salida)}'."
            resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})

        except Exception as e:
            razon = f"Error crítico al intentar unir los PDFs en modo ADRES: {e}"
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})

    def _procesar_carpeta_adres_proforma(self, ruta_carpeta, nombre_carpeta, resultados):
        """
        Procesa una única carpeta según el Modo Proforma de ADRES:
        Orden de unión:
        1. Proforma o Recurso de Reposición (dentro de la carpeta de la factura)
        2. Poder.pdf (archivo único proporcionado por el usuario)
        3. Respuesta de la Glosa
        4. Epicrisis y demás soportes
        """
        if not self.ruta_poder or not os.path.isfile(self.ruta_poder):
            resultados['fallidos'].append({
                "carpeta": nombre_carpeta,
                "razon": "Modo Proforma: No se ha especificado un archivo 'Poder.pdf' válido o no existe."
            })
            return

        archivos_pdf = gestor_archivos.obtener_archivos_pdf(ruta_carpeta)
        if not archivos_pdf:
            return

        # 1. Buscar Proforma o Recurso de Reposición
        ruta_proforma = None
        for f in archivos_pdf:
            f_low = f.lower()
            if any(k in f_low for k in ['proforma', 'recurso', 'reposicion', 'reposición']):
                ruta_proforma = os.path.join(ruta_carpeta, f)
                break

        if not ruta_proforma:
            resultados['fallidos'].append({
                "carpeta": nombre_carpeta,
                "razon": "Modo Proforma ADRES: No se encontró archivo de Proforma o Recurso de Reposición."
            })
            return

        # 2. Identificar Documentos ADRES
        documentos = identificador_archivos.identificar_documentos_adres(archivos_pdf, ruta_carpeta)
        epicrisis = documentos['epicrisis']
        respuesta_glosa = documentos['respuesta_glosa']
        soportes = documentos['soportes']

        # Si respuesta_glosa no fue detectada con el patrón primario, buscar alternativos
        if not respuesta_glosa:
            for f in archivos_pdf:
                fp = os.path.join(ruta_carpeta, f)
                if fp == ruta_proforma or (epicrisis and fp == epicrisis['path']):
                    continue
                f_up = f.upper()
                if not f_up.endswith('_FACTURA.PDF') and not f_up.endswith('_FACOSTE.PDF') and not f_up.endswith('_EPICRIS.PDF'):
                    if re.match(r'^[A-Z]+\d+\.pdf$', f, re.IGNORECASE) or 'GLOSA' in f_up or 'RESP' in f_up:
                        respuesta_glosa = {'path': fp}
                        break

        if not epicrisis:
            resultados['fallidos'].append({
                "carpeta": nombre_carpeta,
                "razon": "Modo Proforma ADRES: No se encontró el archivo de Epicrisis (archivo destino)."
            })
            return

        if not respuesta_glosa:
            resultados['fallidos'].append({
                "carpeta": nombre_carpeta,
                "razon": "Modo Proforma ADRES: No se encontró la Respuesta de Glosa."
            })
            return

        # Validación si la Proforma ya fue unida a la Epicrisis
        try:
            if procesador_pdf.verificar_fusion_por_contenido(
                ruta_pdf_destino=epicrisis['path'],
                ruta_pdf_fuente=ruta_proforma
            ):
                mensaje = "Validación correcta. La Proforma / Recurso ya parece estar unida a la Epicrisis."
                resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})
                return
        except Exception:
            pass

        # Excluir de soportes adicionales los archivos ya seleccionados
        soportes_adicionales = [
            s for s in soportes
            if s != ruta_proforma and s != respuesta_glosa['path'] and s != epicrisis['path']
        ]
        soportes_adicionales.sort()

        try:
            escritor = procesador_pdf.pypdf.PdfWriter()

            # 1° Proforma o Recurso de Reposición
            lector_proforma = procesador_pdf.pypdf.PdfReader(ruta_proforma)
            for pagina in lector_proforma.pages:
                escritor.add_page(pagina)

            # 2° Poder.pdf
            lector_poder = procesador_pdf.pypdf.PdfReader(self.ruta_poder)
            for pagina in lector_poder.pages:
                escritor.add_page(pagina)

            # 3° Respuesta de la Glosa
            lector_respuesta = procesador_pdf.pypdf.PdfReader(respuesta_glosa['path'])
            for pagina in lector_respuesta.pages:
                escritor.add_page(pagina)

            # 4° Epicrisis
            lector_epicrisis = procesador_pdf.pypdf.PdfReader(epicrisis['path'])
            for pagina in lector_epicrisis.pages:
                escritor.add_page(pagina)

            # 5° Soportes adicionales (SOAT, exámenes, etc.)
            for ruta_sop in soportes_adicionales:
                lector_sop = procesador_pdf.pypdf.PdfReader(ruta_sop)
                for pagina in lector_sop.pages:
                    escritor.add_page(pagina)

            # Guardar en archivo temporal y reemplazar de forma atómica
            ruta_salida = procesador_pdf.normalizar_ruta_pdf(epicrisis['path'])
            ruta_temp = ruta_salida + ".temp_proforma.pdf"
            with open(ruta_temp, 'wb') as archivo_salida:
                escritor.write(archivo_salida)

            if os.path.exists(ruta_salida):
                try:
                    os.remove(ruta_salida)
                except Exception:
                    pass
            os.rename(ruta_temp, ruta_salida)

            mensaje = (
                f"¡Unión Proforma ADRES exitosa! Orden: Proforma + Poder + Respuesta + Epicrisis + "
                f"{len(soportes_adicionales)} soporte(s) en '{os.path.basename(ruta_salida)}'."
            )
            resultados['exitosos'].append({"carpeta": nombre_carpeta, "razon": mensaje})

        except Exception as e:
            razon = f"Error crítico al intentar unir los PDFs en Modo Proforma: {e}"
            resultados['fallidos'].append({"carpeta": nombre_carpeta, "razon": razon})
