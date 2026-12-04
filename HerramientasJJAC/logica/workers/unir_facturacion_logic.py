import os
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import pypdf
from PySide6.QtCore import QObject, Signal

from api_gema import query_api_gema

PATRON_SOLO_NUM = re.compile(r"^(\d+)\.pdf$", re.IGNORECASE)
PATRON_FACTURA_CON_ADM = re.compile(r"^([A-Z]{2,6})[\s_-]*(\d+)[_-](\d+)\.pdf$", re.IGNORECASE)
PATRON_SERIE_NUM = re.compile(r"^([A-Z]{2,6})[\s_-]*(\d+)\.pdf$", re.IGNORECASE)


def _consultar_pedido_gema(serie: str, docn: str, anios_atras: int = 5) -> dict | None:
    """Consulta el campo pedido (número de admisión) en VTFACC{AA} de FoxPro vía API GEMA."""
    anio_actual = date.today().year % 100
    for anio in range(anio_actual, max(anio_actual - anios_atras, -1), -1):
        tabla = f"GEMA10.D/VENTAS/DATOS/VTFACC{anio:02d}"
        consulta = f"pedido, serie, docn FROM [{tabla}] WHERE serie = '{serie}' AND docn = {docn}"
        try:
            filas = query_api_gema(consulta)
        except Exception:
            continue
        if not filas:
            continue
        pedido = str(filas[0].get("pedido", "")).strip()
        if pedido and pedido != "0":
            return {"pedido": pedido, "tabla": f"VTFACC{anio:02d}"}
    return None


def _unir_lista_pdfs(rutas: list[str], ruta_salida: str):
    writer = pypdf.PdfWriter()
    for ruta in rutas:
        reader = pypdf.PdfReader(ruta)
        for pagina in reader.pages:
            writer.add_page(pagina)
    with open(ruta_salida, "wb") as f:
        writer.write(f)


class UnirFacturacionWorker(QObject):
    """
    Une archivos de Facturación desde la carpeta de cuenta de cobro en orden:
      1. Factura (ej: FECR326541.pdf)
      2. FURIPS (número de admisión, ej: 128165.pdf)
      3. Anexos (serie + admisión, ej: FECR128165.pdf o FECR 128165.pdf)

    Usa hilos en paralelo para:
      - Pre-unir FURIPS + Anexos por número de admisión.
      - Consultar simultáneamente el campo `pedido` en VTFACC{AA} de FoxPro (API GEMA).
      - Fusionar Factura + (FURIPS + Anexos) directamente en la carpeta raíz y eliminar los archivos originales unidos.
    """
    progreso_actualizado = Signal(str, int)
    proceso_finalizado = Signal(dict)

    def __init__(self, ruta_carpeta: str, filtro_facturas: list[str] | None = None, max_hilos: int = 6):
        super().__init__()
        self.ruta_carpeta = ruta_carpeta
        self.filtro_facturas = filtro_facturas or []
        self.max_hilos = max_hilos
        self.esta_cancelado = False

    def cancelar(self):
        self.esta_cancelado = True

    def _coincide_filtro(self, serie: str, docn: str) -> bool:
        if not self.filtro_facturas:
            return True
        factura_up = f"{serie}{docn}".upper()
        for raw in self.filtro_facturas:
            t = raw.strip().upper()
            if not t:
                continue
            m = re.search(r"([A-Z]{2,6})[-_\s]*(\d+)", t)
            if m:
                s_f, n_f = m.group(1), m.group(2)
                if n_f == docn and (s_f == serie or (s_f in ("FECR", "FCR") and serie in ("FECR", "FCR"))):
                    return True
            else:
                nums = re.findall(r"\d+", t)
                if nums and nums[-1] == docn:
                    return True
            if t == factura_up:
                return True
        return False

    def ejecutar(self):
        resultados = {"exitosos": [], "fallidos": []}

        if not os.path.isdir(self.ruta_carpeta):
            resultados["fallidos"].append({"carpeta": "N/A", "razon": f"La carpeta no existe: {self.ruta_carpeta}"})
            self.proceso_finalizado.emit(resultados)
            return

        # 1. Clasificar archivos PDF en la carpeta
        archivos_pdf = [
            f for f in sorted(os.listdir(self.ruta_carpeta))
            if f.lower().endswith(".pdf") and os.path.isfile(os.path.join(self.ruta_carpeta, f))
        ]

        if not archivos_pdf:
            resultados["fallidos"].append({"carpeta": "N/A", "razon": "No se encontraron archivos PDF en la carpeta seleccionada."})
            self.proceso_finalizado.emit(resultados)
            return

        furips_por_adm: dict[str, str] = {}
        serie_num_archivos: list[tuple[str, str, str]] = []  # (serie, numero, ruta)
        facturas_con_adm: list[tuple[str, str, str, str]] = []  # (serie, docn, adm_archivo, ruta)

        for fn in archivos_pdf:
            ruta = os.path.join(self.ruta_carpeta, fn)
            m_num = PATRON_SOLO_NUM.match(fn)
            if m_num:
                furips_por_adm[m_num.group(1)] = ruta
                continue
            m_fadm = PATRON_FACTURA_CON_ADM.match(fn)
            if m_fadm:
                facturas_con_adm.append((m_fadm.group(1).upper(), m_fadm.group(2), m_fadm.group(3), ruta))
                continue
            m_sn = PATRON_SERIE_NUM.match(fn)
            if m_sn:
                serie_num_archivos.append((m_sn.group(1).upper(), m_sn.group(2), ruta))

        # Separar Anexos (serie + admisión conocida) de Facturas (serie + número factura)
        anexos_por_adm: dict[str, str] = {}
        facturas_candidatas: list[tuple[str, str, str | None, str]] = []  # (serie, docn, adm_directa, ruta)

        for serie, docn, adm_directa, ruta in facturas_con_adm:
            if self._coincide_filtro(serie, docn):
                facturas_candidatas.append((serie, docn, adm_directa, ruta))

        for serie, num, ruta in serie_num_archivos:
            if num in furips_por_adm:
                anexos_por_adm[num] = ruta
            else:
                if self._coincide_filtro(serie, num):
                    facturas_candidatas.append((serie, num, None, ruta))

        if not facturas_candidatas:
            resultados["fallidos"].append({
                "carpeta": "N/A",
                "razon": f"No se encontraron archivos de factura (ej: FECR326541.pdf o fecr416063_1272691.pdf). FURIPS detectados: {len(furips_por_adm)}, Anexos: {len(anexos_por_adm)}."
            })
            self.proceso_finalizado.emit(resultados)
            return

        self.progreso_actualizado.emit(
            f"Detectadas {len(facturas_candidatas)} factura(s), {len(furips_por_adm)} FURIPS y {len(anexos_por_adm)} anexo(s). Iniciando hilos...",
            10,
        )

        temp_dir = tempfile.mkdtemp(prefix="unir_facturacion_")

        preunidos_adm: dict[str, str] = {}
        pedidos_por_factura: dict[str, dict | None] = {}
        errores_preunion: dict[str, str] = {}

        try:
            # 2. En paralelo: pre-unir (FURIPS + Anexos) y consultar FoxPro VTFACC{AA} solo si la factura no trae admisión
            facturas_requieren_gema = []
            for serie, docn, adm_directa, _ in facturas_candidatas:
                clave = f"{serie}{docn}"
                if adm_directa and (adm_directa in furips_por_adm or adm_directa in anexos_por_adm):
                    pedidos_por_factura[clave] = {"pedido": adm_directa, "tabla": "nombre archivo"}
                else:
                    facturas_requieren_gema.append((serie, docn))

            total_tareas_fase1 = len(furips_por_adm) + len(facturas_requieren_gema)
            completadas_fase1 = 0

            def tarea_preunir(adm: str) -> tuple[str, str, str | None, str | None]:
                rutas = [furips_por_adm[adm]]
                if adm in anexos_por_adm:
                    rutas.append(anexos_por_adm[adm])
                destino_tmp = os.path.join(temp_dir, f"adm_{adm}.pdf")
                try:
                    _unir_lista_pdfs(rutas, destino_tmp)
                    return ("preunion", adm, destino_tmp, None)
                except Exception as e:
                    return ("preunion", adm, None, str(e))

            def tarea_gema(serie: str, docn: str) -> tuple[str, str, dict | None, str | None]:
                clave = f"{serie}{docn}"
                try:
                    info = _consultar_pedido_gema(serie, docn)
                    return ("gema", clave, info, None)
                except Exception as e:
                    return ("gema", clave, None, str(e))

            with ThreadPoolExecutor(max_workers=self.max_hilos) as executor:
                futuros = []
                for adm in furips_por_adm:
                    futuros.append(executor.submit(tarea_preunir, adm))
                for serie, docn in facturas_requieren_gema:
                    futuros.append(executor.submit(tarea_gema, serie, docn))

                for fut in as_completed(futuros):
                    if self.esta_cancelado:
                        break
                    tipo, clave, valor, err = fut.result()
                    if tipo == "preunion":
                        if err:
                            errores_preunion[clave] = err
                        elif valor:
                            preunidos_adm[clave] = valor
                    else:
                        pedidos_por_factura[clave] = valor

                    completadas_fase1 += 1
                    pct = 10 + int((completadas_fase1 / max(total_tareas_fase1, 1)) * 55)
                    self.progreso_actualizado.emit(
                        f"Pre-uniendo FURIPS/Anexos y consultando FoxPro ({completadas_fase1}/{total_tareas_fase1})...",
                        pct,
                    )

            if self.esta_cancelado:
                resultados["fallidos"].append({"carpeta": "N/A", "razon": "Proceso cancelado por el usuario."})
                self.proceso_finalizado.emit(resultados)
                return

            # 3. Unión final en paralelo: Factura + (FURIPS + Anexos)
            total_facturas = len(facturas_candidatas)
            procesadas = 0

            def tarea_union_final(serie: str, docn: str, ruta_factura: str) -> tuple[str, bool, str]:
                clave = f"{serie}{docn}"
                info_gema = pedidos_por_factura.get(clave)
                if not info_gema:
                    return (clave, False, "No se encontró el campo 'pedido' (admisión) en VTFACC de FoxPro.")

                pedido = info_gema["pedido"]
                tabla = info_gema["tabla"]

                if pedido in errores_preunion:
                    return (clave, False, f"Pedido {pedido} ({tabla}): error al pre-unir FURIPS/Anexos: {errores_preunion[pedido]}")

                rutas_finales = [ruta_factura]
                originales_a_borrar = [ruta_factura]
                detalle_partes = [os.path.basename(ruta_factura)]

                if pedido in preunidos_adm:
                    rutas_finales.append(preunidos_adm[pedido])
                    originales_a_borrar.append(furips_por_adm[pedido])
                    detalle_partes.append(os.path.basename(furips_por_adm[pedido]))
                    if pedido in anexos_por_adm:
                        originales_a_borrar.append(anexos_por_adm[pedido])
                        detalle_partes.append(os.path.basename(anexos_por_adm[pedido]))
                else:
                    # Respaldo: buscar si existe un anexo cuyo número sea el pedido aunque no haya FURIPS
                    anexo_suelto = next((r for _, n, r in serie_num_archivos if n == pedido), None)
                    if anexo_suelto:
                        rutas_finales.append(anexo_suelto)
                        originales_a_borrar.append(anexo_suelto)
                        detalle_partes.append(os.path.basename(anexo_suelto))
                    else:
                        return (
                            clave,
                            False,
                            f"Pedido/Admisión en {tabla} = {pedido}, pero no se encontró FURIPS ({pedido}.pdf) ni Anexos ({serie}{pedido}.pdf) en la carpeta.",
                        )

                ruta_final = os.path.join(self.ruta_carpeta, f"{clave}.pdf")
                ruta_tmp_final = os.path.join(temp_dir, f"final_{clave}.pdf")
                try:
                    _unir_lista_pdfs(rutas_finales, ruta_tmp_final)
                    if not os.path.isfile(ruta_tmp_final) or os.path.getsize(ruta_tmp_final) == 0:
                        return (clave, False, "El PDF unido quedó vacío; no se eliminaron los originales.")

                    # Eliminar los archivos originales que se unieron
                    for orig in originales_a_borrar:
                        if os.path.exists(orig):
                            try:
                                os.remove(orig)
                            except Exception:
                                pass

                    # Colocar el PDF unido definitivo en la carpeta raíz
                    shutil.move(ruta_tmp_final, ruta_final)
                    return (
                        clave,
                        True,
                        f"Unido ({tabla}, pedido {pedido}): {' + '.join(detalle_partes)} ➔ {clave}.pdf (originales eliminados)",
                    )
                except Exception as e:
                    return (clave, False, f"Error al generar PDF final: {e}")

            with ThreadPoolExecutor(max_workers=self.max_hilos) as executor:
                futuros_final = [
                    executor.submit(tarea_union_final, s, d, r)
                    for s, d, _, r in facturas_candidatas
                ]
                for fut in as_completed(futuros_final):
                    if self.esta_cancelado:
                        break
                    clave, ok, msg = fut.result()
                    if ok:
                        resultados["exitosos"].append({"carpeta": clave, "razon": msg})
                    else:
                        resultados["fallidos"].append({"carpeta": clave, "razon": msg})
                    procesadas += 1
                    pct = 65 + int((procesadas / max(total_facturas, 1)) * 35)
                    self.progreso_actualizado.emit(f"Uniendo factura {clave} ({procesadas}/{total_facturas})...", pct)

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

        self.progreso_actualizado.emit("Proceso de Unir Facturación finalizado.", 100)
        self.proceso_finalizado.emit(resultados)
