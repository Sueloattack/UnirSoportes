import os
import re

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QGroupBox,
                               QLabel, QTextEdit, QProgressBar, QStackedWidget,
                               QButtonGroup, QFileDialog)
from PySide6.QtCore import QThread, Qt

from gui.common.componentes_comunes import (crear_selector_carpeta, crear_selector_archivo,
                                            setup_logging_browser)
from logica.workers.proformas_dp_logic import (ProformasDPWorker, MoverProformasDPWorker,
                                               MODO_PROFORMA, MODO_DP)


class _PanelModo(QWidget):
    """Formulario de un modo: Excel, Word base, listado de facturas y carpeta de salida."""

    def __init__(self, modo: str, descripcion: str, parent=None):
        super().__init__(parent)
        self.modo = modo
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        grupo = QGroupBox("Configuración")
        g = QVBoxLayout(grupo)

        info = QLabel(descripcion)
        info.setWordWrap(True)
        info.setStyleSheet("color: #85929e; font-size: 10px;")
        g.addWidget(info)

        self.excel_le, ly_excel = crear_selector_archivo(
            "Excel:", "Seleccionar Excel", "Excel (*.xlsx *.xlsm);;Todos los archivos (*.*)")
        self.word_le, ly_word = crear_selector_archivo(
            "Word base:", "Seleccionar Word base", "Word (*.docx);;Todos los archivos (*.*)")
        self.salida_le, ly_salida = crear_selector_carpeta("Carpeta de PDFs:", "Seleccionar carpeta de salida")
        self.destino_mover_le, ly_destino_mover = crear_selector_carpeta(
            "Carpeta destino (subcarpetas):", "Seleccionar carpeta de cuentas/facturas"
        )
        g.addLayout(ly_excel)
        g.addLayout(ly_word)

        g.addWidget(QLabel("Listado de facturas (una por línea, o separadas por espacio/coma):"))
        self.lista_te = QTextEdit()
        self.lista_te.setPlaceholderText("FECR216830\nFECR210300\n...")
        self.lista_te.setMinimumHeight(100)
        g.addWidget(self.lista_te)

        g.addLayout(ly_salida)
        g.addLayout(ly_destino_mover)

        etiqueta_mover = "📂 Mover DP a Carpetas" if modo == MODO_DP else "📂 Mover Proformas a Carpetas"
        self.btn_mover = QPushButton(etiqueta_mover)
        self.btn_mover.setMinimumHeight(34)
        self.btn_mover.setCursor(Qt.PointingHandCursor)
        self.btn_mover.setStyleSheet("""
            QPushButton {
                background-color: #d35400;
                color: white;
                border: none;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #e67e22; }
            QPushButton:disabled { background-color: #5d6d7e; color: #a6acaf; }
        """)
        g.addWidget(self.btn_mover)

        layout.addWidget(grupo)

    def parametros(self) -> dict:
        ids = [x.strip() for x in re.split(r"[,\s;]+", self.lista_te.toPlainText()) if x.strip()]
        return {
            "excel": self.excel_le.text().strip(),
            "word": self.word_le.text().strip(),
            "carpeta_salida": self.salida_le.text().strip(),
            "lista_ids": ids,
        }

    def validar(self):
        p = self.parametros()
        if not p["excel"] or not os.path.isfile(p["excel"]):
            return None, "Selecciona un archivo Excel válido."
        if not p["word"] or not os.path.isfile(p["word"]):
            return None, "Selecciona un Word base válido."
        if not p["lista_ids"]:
            return None, "Escribe o pega el listado de facturas."
        if not p["carpeta_salida"]:
            return None, "Selecciona la carpeta donde se guardarán los PDFs."
        return p, None


class ProformasDPWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hilo_trabajo = None
        self.worker = None

        self.color_exito = "#2ecc71"
        self.color_error = "#e74c3c"
        self.color_advertencia = "#f39c12"

        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        titulo = QLabel("Proformas y DP")
        titulo.setAlignment(Qt.AlignCenter)
        titulo.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(titulo)

        # --- Selector de modo ---
        fila_modo = QHBoxLayout()
        self.btn_proforma = QPushButton("Proformas ADRES")
        self.btn_dp = QPushButton("Derechos de petición")
        self.grupo_modo = QButtonGroup(self)
        self.grupo_modo.setExclusive(True)
        for i, b in enumerate((self.btn_proforma, self.btn_dp)):
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(34)
            b.setStyleSheet("""
                QPushButton { background: #2c3e50; color: #bdc3c7; border: 1px solid #34495e;
                              border-radius: 5px; font-weight: bold; }
                QPushButton:checked { background: #27ae60; color: #ffffff; border-color: #1e8449; }
            """)
            self.grupo_modo.addButton(b, i)
            fila_modo.addWidget(b)
        self.btn_proforma.setChecked(True)
        layout.addLayout(fila_modo)

        # --- Paneles por modo ---
        self.paneles = QStackedWidget()
        self.panel_proforma = _PanelModo(
            MODO_PROFORMA,
            "Columnas del Excel usadas: Número de Factura, Número de Radicación, Valor Glosado y Paquete.\n"
            "Se reemplazan en el Word: PAQUETE No., RADICADO ADRES No., RECLAMACION OBJETO DE CONTROL, "
            "VALOR TOTAL OBJETADO (número y letras) y el valor en 'RECONOCER Y ORDENAR'. "
            "PDF resultante: «PROFORMA <factura>.pdf».")
        self.panel_dp = _PanelModo(
            MODO_DP,
            "Columnas del Excel usadas: Nit (aseguradora), NOMBRE PACIENTE, FECHA ACCIDENTE TRANSITO, Factura, "
            "Motivo Objeción y Fecha Notificacion ERP. Las celdas combinadas se leen correctamente.\n"
            "Se reemplazan en el Word las partes resaltadas en amarillo (fecha de la carta = hoy). "
            "PDF resultante: «DP <factura>.pdf».")
        self.paneles.addWidget(self.panel_proforma)
        self.paneles.addWidget(self.panel_dp)
        self.panel_proforma.btn_mover.clicked.connect(self.iniciar_mover)
        self.panel_dp.btn_mover.clicked.connect(self.iniciar_mover)
        layout.addWidget(self.paneles)
        self.grupo_modo.idClicked.connect(self.paneles.setCurrentIndex)

        # --- Acciones ---
        self.btn_generar = QPushButton("Generar PDFs")
        self.btn_generar.setMinimumHeight(38)
        self.btn_generar.setStyleSheet("font-weight: bold;")
        self.btn_generar.clicked.connect(self.iniciar)
        layout.addWidget(self.btn_generar)

        self.barra = QProgressBar()
        self.barra.setValue(0)
        layout.addWidget(self.barra)

        self.log_browser, log_group = setup_logging_browser("Resultados del Proceso")
        layout.addWidget(log_group, 1)

        self.btn_cancelar = QPushButton("Cancelar Proceso")
        self.btn_cancelar.setEnabled(False)
        self.btn_cancelar.clicked.connect(self.cancelar)
        layout.addWidget(self.btn_cancelar)

    def _panel_actual(self) -> _PanelModo:
        return self.paneles.currentWidget()

    def _bloquear(self, bloquear: bool):
        self.paneles.setEnabled(not bloquear)
        self.btn_proforma.setEnabled(not bloquear)
        self.btn_dp.setEnabled(not bloquear)
        self.btn_generar.setEnabled(not bloquear)
        self.btn_cancelar.setEnabled(bloquear)

    def iniciar(self):
        panel = self._panel_actual()
        params, error = panel.validar()
        if error:
            self.log_browser.append(f"<font color='{self.color_error}'>{error}</font>")
            return

        self.log_browser.clear()
        self.barra.setValue(0)
        self._bloquear(True)

        self.hilo_trabajo = QThread()
        self.worker = ProformasDPWorker(params, panel.modo)
        self.worker.moveToThread(self.hilo_trabajo)
        self.worker.progreso_actualizado.connect(self.log_browser.append)
        self.worker.progreso_valor.connect(self.barra.setValue)
        self.worker.proceso_finalizado.connect(self.finalizar)
        self.hilo_trabajo.started.connect(self.worker.ejecutar)
        self.hilo_trabajo.start()

    def iniciar_mover(self):
        panel = self._panel_actual()
        carpeta_origen = panel.salida_le.text().strip()
        if not carpeta_origen or not os.path.isdir(carpeta_origen):
            self.log_browser.append(
                f"<font color='{self.color_error}'>Selecciona primero una 'Carpeta de PDFs' válida donde están los archivos generados.</font>"
            )
            return

        carpeta_destino = panel.destino_mover_le.text().strip()
        if not carpeta_destino or not os.path.isdir(carpeta_destino):
            carpeta_sel = QFileDialog.getExistingDirectory(
                self, "Seleccionar carpeta raíz con subcarpetas de facturas"
            )
            if not carpeta_sel:
                return
            panel.destino_mover_le.setText(carpeta_sel)
            carpeta_destino = carpeta_sel

        self.log_browser.clear()
        self.barra.setValue(0)
        self._bloquear(True)

        self.hilo_trabajo = QThread()
        self.worker = MoverProformasDPWorker(carpeta_origen, carpeta_destino, panel.modo)
        self.worker.moveToThread(self.hilo_trabajo)
        self.worker.progreso_actualizado.connect(self.log_browser.append)
        self.worker.progreso_valor.connect(self.barra.setValue)
        self.worker.proceso_finalizado.connect(self.finalizar)
        self.hilo_trabajo.started.connect(self.worker.ejecutar)
        self.hilo_trabajo.start()

    def cancelar(self):
        if self.worker and self.hilo_trabajo and self.hilo_trabajo.isRunning():
            self.worker.cancelar()
            self.log_browser.append(f"<font color='{self.color_advertencia}'>Cancelando... espere un momento.</font>")
            self.btn_cancelar.setEnabled(False)

    def finalizar(self, resultados: dict):
        self._bloquear(False)
        accion = resultados.get('accion', 'generar')
        if 'error' in resultados:
            self.log_browser.append(f"<font color='{self.color_error}'><b>Error: {resultados['error']}</b></font>")
        elif resultados.get('estado') == 'cancelado':
            self.log_browser.append(f"<font color='{self.color_advertencia}'><b>Proceso cancelado.</b></font>")
        elif accion == 'mover':
            self.log_browser.append(
                f"<br><font color='{self.color_exito}'><b>Movimiento finalizado: "
                f"{resultados.get('movidos', 0)} archivo(s) movido(s) a {resultados.get('carpeta', '')}</b></font>")
            if resultados.get('no_encontradas'):
                self.log_browser.append(
                    f"<font color='{self.color_advertencia}'>Sin carpeta destino ({len(resultados['no_encontradas'])}): "
                    f"{', '.join(resultados['no_encontradas'])}</font>")
            if resultados.get('errores'):
                self.log_browser.append(
                    f"<font color='{self.color_error}'>Con error/ambigüedad ({len(resultados['errores'])}): "
                    f"{', '.join(resultados['errores'])}</font>")
        else:
            self.log_browser.append(
                f"<br><font color='{self.color_exito}'><b>Proceso finalizado: "
                f"{resultados.get('generados', 0)} PDF(s) en {resultados.get('carpeta', '')}</b></font>")
            if resultados.get('no_encontradas'):
                self.log_browser.append(
                    f"<font color='{self.color_advertencia}'>No encontradas en el Excel: "
                    f"{', '.join(resultados['no_encontradas'])}</font>")
            if resultados.get('errores'):
                self.log_browser.append(
                    f"<font color='{self.color_error}'>Con error: {', '.join(resultados['errores'])}</font>")
        if self.hilo_trabajo:
            self.hilo_trabajo.quit()
            self.hilo_trabajo.wait()
