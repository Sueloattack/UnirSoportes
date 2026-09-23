# gui/widgets/buscador_soportes_ratificados.py
import re
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGroupBox, QLabel, QLineEdit,
    QPushButton, QTextEdit, QMessageBox, QTextBrowser,
    QFileDialog, QHBoxLayout, QProgressBar
)
from PySide6.QtCore import QThread, Qt

from logica.workers.buscador_soportes_ratificados_logic import BuscadorSoportesRatificadosWorker


class BuscadorSoportesRatificadosWidget(QWidget):
    """
    Widget visualmente idéntico a BuscadorSoportesNuevosWidget (NU),
    adaptado para el flujo de Ratificados (R2) incorporando
    la barra de progreso de escaneo y copia.
    """
    def __init__(self):
        super().__init__()
        self.worker = None
        self.thread = None
        self.cancelacion_solicitada = False
        
        self.crear_widgets()

    def crear_widgets(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(15)

        label_titulo = QLabel("Buscador de Soportes Ratificados (R2)")
        label_titulo.setObjectName("AyudaTitulo")
        label_titulo.setAlignment(Qt.AlignCenter)
        layout_principal.addWidget(label_titulo)
        
        group_inputs = QGroupBox("1. Entradas de Datos")
        layout_inputs = QVBoxLayout(group_inputs)
        layout_inputs.setSpacing(10)

        self.editor_facturas = QTextEdit()
        self.editor_facturas.setPlaceholderText(
            "Pega aquí la lista de facturas con su serie (una por línea).\n"
            "Ejemplo:\n"
            "coex12345\n"
            "fecr67890\n"
            "ferr2722"
        )
        layout_inputs.addWidget(self.editor_facturas)
        
        selector_busqueda_layout = QHBoxLayout()
        self.line_busqueda = QLineEdit()
        self.line_busqueda.setPlaceholderText("Seleccione la carpeta raíz de búsqueda (donde están las glosas)...")
        self.line_busqueda.setReadOnly(True)
        btn_busqueda = QPushButton("Seleccionar...")
        btn_busqueda.clicked.connect(lambda: self._seleccionar_carpeta(self.line_busqueda))
        selector_busqueda_layout.addWidget(self.line_busqueda)
        selector_busqueda_layout.addWidget(btn_busqueda)
        layout_inputs.addLayout(selector_busqueda_layout)
        
        selector_destino_layout = QHBoxLayout()
        self.line_destino = QLineEdit()
        self.line_destino.setPlaceholderText("Selecciona la carpeta de destino para los soportes.")
        self.line_destino.setReadOnly(True)
        btn_destino = QPushButton("Seleccionar...")
        btn_destino.clicked.connect(lambda: self._seleccionar_carpeta(self.line_destino))
        selector_destino_layout.addWidget(self.line_destino)
        selector_destino_layout.addWidget(btn_destino)
        layout_inputs.addLayout(selector_destino_layout)

        label_info = QLabel(
            "Búsqueda multihilo concurrente de alto rendimiento. "
            "Localiza y extrae soportes de carpetas anteriores o con sufijo 'NA' para glosas ratificadas."
        )
        label_info.setWordWrap(True)
        layout_inputs.addWidget(label_info)

        layout_principal.addWidget(group_inputs)

        botones_layout = QHBoxLayout()
        self.btn_iniciar = QPushButton("Iniciar Búsqueda y Copia")
        self.btn_iniciar.setObjectName("BotonPrincipal")
        self.btn_iniciar.setFixedHeight(40)
        self.btn_iniciar.clicked.connect(self.iniciar_proceso)
        botones_layout.addWidget(self.btn_iniciar)

        self.btn_detener = QPushButton("Detener")
        self.btn_detener.setFixedHeight(40)
        self.btn_detener.setEnabled(False)
        self.btn_detener.clicked.connect(self.detener_proceso)
        botones_layout.addWidget(self.btn_detener)
        layout_principal.addLayout(botones_layout)

        # Barra de progreso y etiqueta de estado
        layout_progreso = QVBoxLayout()
        layout_progreso.setSpacing(4)

        self.label_progreso = QLabel("Esperando para iniciar...")
        self.label_progreso.setStyleSheet("color: #ecf0f1; font-size: 11px;")
        layout_progreso.addWidget(self.label_progreso)

        self.barra_progreso = QProgressBar()
        self.barra_progreso.setValue(0)
        self.barra_progreso.setTextVisible(True)
        self.barra_progreso.setFixedHeight(22)
        layout_progreso.addWidget(self.barra_progreso)

        layout_principal.addLayout(layout_progreso)

        group_results = QGroupBox("2. Resultados")
        layout_results = QVBoxLayout(group_results)
        self.log_viewer = QTextBrowser()
        layout_results.addWidget(self.log_viewer)
        layout_principal.addWidget(group_results)

    def _seleccionar_carpeta(self, line_edit_widget):
        directory = QFileDialog.getExistingDirectory(self, "Seleccionar Carpeta")
        if directory:
            line_edit_widget.setText(directory)

    def iniciar_proceso(self):
        facturas_raw = self.editor_facturas.toPlainText().strip()
        dir_busqueda = self.line_busqueda.text().strip()
        dir_destino = self.line_destino.text().strip()

        if not facturas_raw or not dir_busqueda or not dir_destino:
            QMessageBox.warning(self, "Datos incompletos", "Por favor, ingresa las facturas y selecciona ambas carpetas (búsqueda y destino).")
            return

        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Proceso en curso", "Ya hay un proceso en ejecución. Espera a que termine.")
            return

        facturas_con_serie = [t.strip() for t in re.split(r'[\r\n,;\t]+', facturas_raw) if t.strip()]

        self.cancelacion_solicitada = False
        self._actualizar_estado_ejecucion(True)
        self.log_viewer.clear()
        self.log_viewer.append("<b>Iniciando búsqueda concurrente R2...</b>")
        self.barra_progreso.setValue(0)
        self.label_progreso.setText("Preparando escaneo de directorios...")
        
        self.thread = QThread()
        self.worker = BuscadorSoportesRatificadosWorker(facturas_con_serie, dir_busqueda, dir_destino)
        self.worker.moveToThread(self.thread)
        
        self.worker.log_generado.connect(self.actualizar_log)
        self.worker.progreso_actualizado.connect(self.actualizar_progreso)
        self.worker.proceso_finalizado.connect(self.finalizar_proceso)
        self.thread.started.connect(self.worker.ejecutar)
        
        self.thread.start()

    def detener_proceso(self):
        if not self.worker or not self.thread or not self.thread.isRunning():
            return
        self.cancelacion_solicitada = True
        self.btn_detener.setEnabled(False)
        self.log_viewer.append("<b>Solicitando cancelación...</b>")
        self.label_progreso.setText("Cancelando...")
        self.worker.cancelar()

    def actualizar_progreso(self, mensaje: str, porcentaje: float):
        self.label_progreso.setText(mensaje)
        self.barra_progreso.setValue(int(porcentaje))

    def actualizar_log(self, mensaje_html: str):
        self.log_viewer.append(mensaje_html)

    def finalizar_proceso(self):
        if self.cancelacion_solicitada:
            self.log_viewer.append("<b>Proceso detenido por el usuario.</b>")
            self.label_progreso.setText("Búsqueda R2 cancelada.")
        else:
            self.log_viewer.append("<b>Proceso finalizado con éxito.</b>")
            self.label_progreso.setText("Búsqueda R2 completada.")
            self.barra_progreso.setValue(100)

        self._actualizar_estado_ejecucion(False)
        self.thread.quit()
        self.thread.wait()
        self.thread = None
        self.worker = None

        if self.cancelacion_solicitada:
            QMessageBox.information(self, "Proceso detenido", "La búsqueda de soportes R2 fue detenida.")
        else:
            QMessageBox.information(self, "Proceso Finalizado", "La búsqueda y copia de soportes R2 ha terminado.")
        self.cancelacion_solicitada = False

    def _actualizar_estado_ejecucion(self, en_ejecucion: bool):
        self.btn_iniciar.setText("Procesando R2..." if en_ejecucion else "Iniciar Búsqueda y Copia")
        self.btn_iniciar.setEnabled(not en_ejecucion)
        self.btn_detener.setEnabled(en_ejecucion)
