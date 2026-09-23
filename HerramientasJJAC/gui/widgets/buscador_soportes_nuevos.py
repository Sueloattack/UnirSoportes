# gui/widgets/buscador_soportes_nuevos.py
import sys
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QGroupBox, QLabel, QLineEdit,
                               QPushButton, QTextEdit, QMessageBox, QTextBrowser, QFileDialog, QHBoxLayout,
                               QCheckBox, QProgressBar)
from PySide6.QtCore import QThread, Qt

from logica.workers.buscador_soportes_nuevos_logic import BuscadorSoportesNuevosWorker

class BuscadorSoportesNuevosWidget(QWidget):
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

        label_titulo = QLabel("Buscador de Soportes Nuevos (NU)")
        label_titulo.setObjectName("AyudaTitulo")
        label_titulo.setAlignment(Qt.AlignCenter)
        layout_principal.addWidget(label_titulo)
        
        group_inputs = QGroupBox("1. Entradas de Datos")
        layout_inputs = QVBoxLayout(group_inputs)
        layout_inputs.setSpacing(10)

        self.editor_facturas = QTextEdit()
        self.editor_facturas.setPlaceholderText("Pega aquí la lista de facturas con su serie (una por línea).\nEjemplo:\ncoex12345\nfecr67890\nferr2722")
        layout_inputs.addWidget(self.editor_facturas)
        
        selector_busqueda_layout = QHBoxLayout()
        self.line_busqueda = QLineEdit()
        self.line_busqueda.setPlaceholderText("Seleccione la carpeta raíz de la entidad en radicación. El sistema intentará ubicar año, mes y cuenta por GEMA antes de buscar soportes.")
        self.line_busqueda.setReadOnly(True)
        btn_busqueda = QPushButton("Seleccionar...")
        btn_busqueda.clicked.connect(lambda: self._seleccionar_carpeta(self.line_busqueda))
        selector_busqueda_layout.addWidget(self.line_busqueda)
        selector_busqueda_layout.addWidget(btn_busqueda)
        layout_inputs.addLayout(selector_busqueda_layout)
        
        selector_destino_layout = QHBoxLayout()
        self.line_destino = QLineEdit()
        self.line_destino.setPlaceholderText("Selecciona la carpeta de destino para los soportes. ")
        self.line_destino.setReadOnly(True)
        btn_destino = QPushButton("Seleccionar...")
        btn_destino.clicked.connect(lambda: self._seleccionar_carpeta(self.line_destino))
        selector_destino_layout.addWidget(self.line_destino)
        selector_destino_layout.addWidget(btn_destino)
        layout_inputs.addLayout(selector_destino_layout)

        label_info = QLabel("Fases de búsqueda: carpeta de cuenta, nombres renombrados por resolución 2284, nombre exacto de factura y patrón _SOP_1. También se permiten archivos JSON.")
        label_info.setWordWrap(True)
        layout_inputs.addWidget(label_info)

        layout_checkboxes = QHBoxLayout()

        self.checkbox_solo_factura = QCheckBox("Traer solo la factura principal")
        self.checkbox_solo_factura.setChecked(False)
        self.checkbox_solo_factura.setToolTip("Si está activo, NU copiará solo el PDF principal de la factura y omitirá soportes complementarios.")
        self.checkbox_solo_factura.toggled.connect(self._on_solo_factura_toggled)
        layout_checkboxes.addWidget(self.checkbox_solo_factura)

        self.checkbox_buscar_cuenta = QCheckBox("Buscar cuenta de cobro facturación")
        self.checkbox_buscar_cuenta.setChecked(False)
        self.checkbox_buscar_cuenta.setToolTip("Si está activo, buscará la cuenta de cobro en W:\\CUENTAS DE COBRO basándose en la fecha de radicación y número de cuenta.")
        self.checkbox_buscar_cuenta.toggled.connect(self._on_buscar_cuenta_toggled)
        layout_checkboxes.addWidget(self.checkbox_buscar_cuenta)

        self.checkbox_unir_cuentas = QCheckBox("Unir cuentas de cobro facturación")
        self.checkbox_unir_cuentas.setChecked(False)
        self.checkbox_unir_cuentas.setToolTip("Si está activo, une cada cuenta de cobro al final de su respectiva factura.")
        self.checkbox_unir_cuentas.toggled.connect(self._on_unir_cuentas_toggled)
        layout_checkboxes.addWidget(self.checkbox_unir_cuentas)

        layout_inputs.addLayout(layout_checkboxes)
        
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

    def _on_solo_factura_toggled(self, checked):
        if checked:
            self.checkbox_buscar_cuenta.setChecked(False)
            self.checkbox_unir_cuentas.setChecked(False)

    def _on_unir_cuentas_toggled(self, checked):
        if checked:
            self.checkbox_solo_factura.setChecked(False)
            self.checkbox_buscar_cuenta.setChecked(False)
            self.editor_facturas.setPlaceholderText(
                "Pega aquí la lista de factura y número de cuenta de cobro (una por línea, separadas por espacio o tabulador).\n"
                "Ejemplo:\n"
                "FECR361182\t75231\n"
                "FECR361587\t75231\n"
                "FECR361699\t75231\n"
                "FECR361286\t75232"
            )
            self.line_busqueda.setPlaceholderText("Ruta donde están las cuentas de cobro (ej: W:\\CUENTAS DE COBRO)")
            self.line_destino.setPlaceholderText("Ruta donde están las facturas")
        else:
            self._restablecer_placeholders()

    def _on_buscar_cuenta_toggled(self, checked):
        if checked:
            self.checkbox_solo_factura.setChecked(False)
            self.checkbox_unir_cuentas.setChecked(False)
            self.editor_facturas.setPlaceholderText(
                "Pega aquí la lista de fecha y cuenta de cobro (una por línea).\n"
                "Ejemplo:\n"
                "8/01/2026\t73990\n"
                "5/01/2026\t74082"
            )
            if not self.line_busqueda.text():
                self.line_busqueda.setText("W:\\CUENTAS DE COBRO")
            self.line_busqueda.setPlaceholderText("Seleccione la carpeta raíz de la entidad en radicación...")
            self.line_destino.setPlaceholderText("Selecciona la carpeta de destino para los soportes.")
        else:
            if self.line_busqueda.text() == "W:\\CUENTAS DE COBRO":
                self.line_busqueda.clear()
            self._restablecer_placeholders()

    def _restablecer_placeholders(self):
        if not self.checkbox_buscar_cuenta.isChecked() and not self.checkbox_unir_cuentas.isChecked():
            self.editor_facturas.setPlaceholderText(
                "Pega aquí la lista de facturas con su serie (una por línea).\n"
                "Ejemplo:\n"
                "coex12345\n"
                "fecr67890\n"
                "ferr2722"
            )
            self.line_busqueda.setPlaceholderText("Seleccione la carpeta raíz de la entidad en radicación. El sistema intentará ubicar año, mes y cuenta por GEMA antes de buscar soportes.")
            self.line_destino.setPlaceholderText("Selecciona la carpeta de destino para los soportes.")
            
    def iniciar_proceso(self):
        facturas_raw = self.editor_facturas.toPlainText().strip()
        dir_busqueda = self.line_busqueda.text()
        dir_destino = self.line_destino.text()

        if not facturas_raw or not dir_busqueda or not dir_destino:
            QMessageBox.warning(self, "Datos incompletos", "Por favor, complete todos los campos.")
            return

        if self.thread and self.thread.isRunning():
            QMessageBox.warning(self, "Proceso en curso", "Espere a que termine el proceso actual.")
            return

        facturas_con_serie = [line.strip() for line in facturas_raw.splitlines() if line.strip()]
        solo_factura = self.checkbox_solo_factura.isChecked()
        buscar_cuenta = self.checkbox_buscar_cuenta.isChecked()
        unir_cuentas = self.checkbox_unir_cuentas.isChecked()

        self.cancelacion_solicitada = False
        self._actualizar_estado_ejecucion(True)
        self.log_viewer.clear()
        self.log_viewer.append("<b>Iniciando búsqueda de soportes (NU)...</b>")
        self.barra_progreso.setValue(0)
        self.label_progreso.setText("Iniciando proceso...")
        
        self.thread = QThread()
        self.worker = BuscadorSoportesNuevosWorker(
            facturas_con_serie, 
            dir_busqueda, 
            dir_destino, 
            solo_factura=solo_factura, 
            buscar_cuenta_cobro=buscar_cuenta,
            unir_cuentas_cobro=unir_cuentas
        )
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
            self.label_progreso.setText("Búsqueda cancelada.")
        else:
            self.log_viewer.append("<b>Proceso finalizado.</b>")
            self.label_progreso.setText("Búsqueda completada.")
            self.barra_progreso.setValue(100)
        self._actualizar_estado_ejecucion(False)
        self.thread.quit()
        self.thread.wait()
        self.thread = None
        self.worker = None
        if self.cancelacion_solicitada:
            QMessageBox.information(self, "Proceso detenido", "La búsqueda de soportes para facturas NUEVAS (NU) fue detenida.")
        else:
            QMessageBox.information(self, "Proceso Finalizado", "La búsqueda de soportes para facturas NUEVAS (NU) ha terminado.")
        self.cancelacion_solicitada = False

    def _actualizar_estado_ejecucion(self, en_ejecucion: bool):
        self.btn_iniciar.setText("Procesando..." if en_ejecucion else "Iniciar Búsqueda y Copia")
        self.btn_iniciar.setEnabled(not en_ejecucion)
        self.btn_detener.setEnabled(en_ejecucion)
