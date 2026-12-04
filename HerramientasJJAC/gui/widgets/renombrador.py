# gui/widgets/renombrador.py
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QLineEdit, QGroupBox, QLabel
from PySide6.QtCore import QThread, Qt
from gui.common.componentes_comunes import crear_selector_carpeta, setup_logging_browser
from logica.workers.renombrador_logic import RenombradorWorker

class RenombradorWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hilo_trabajo = None
        self.worker = None
        
        # Paleta de colores para logs
        self.color_exito = "#2ecc71"
        self.color_error = "#e74c3c"
        self.color_advertencia = "#f39c12"
        self.color_info = "#3498db"

        self.init_ui()

    def init_ui(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(15)

        # --- Título Principal --- #
        label_titulo = QLabel("Renombrador archivos mundial")
        label_titulo.setObjectName("AyudaTitulo")
        label_titulo.setAlignment(Qt.AlignCenter)
        layout_principal.addWidget(label_titulo)

        # --- Selector de Carpeta --- #
        self.ruta_carpeta_line_edit, selector_carpeta_layout = crear_selector_carpeta(
            "Carpeta Raíz:", 
            "Seleccionar Carpeta Raíz",
            self.habilitar_botones
        )
        layout_principal.addLayout(selector_carpeta_layout)

        # --- Grupo de Acciones --- #
        grupo_acciones = QGroupBox("Acciones de Renombrado")
        layout_acciones = QGridLayout()
        layout_acciones.setSpacing(8)
        
        self.boton_activa = QPushButton("ACTIVA")
        self.boton_devolucion = QPushButton("Devolución")
        self.boton_glosa = QPushButton("Glosa")
        self.boton_sura_arl = QPushButton("SURA-ARL")
        self.boton_json = QPushButton("JSON")
        self.boton_json_cascada = QPushButton("JSON Cascada/Carpetas")
        self.boton_solo_cascada = QPushButton("Solo Cascada JSON")
        self.boton_cuv_nota_ajuste = QPushButton("CUV NotaAjuste")
        self.boton_rips_cuv_zip = QPushButton("RIPS/CUV + ZIP (800209891)")
        self.boton_validar_mundial = QPushButton("Validar Modo Mundial")

        self.boton_solo_cascada.setToolTip("Formatea en cascada (indent=4) todos los archivos .json de la carpeta seleccionada sin moverlos ni renombrarlos.")
        self.boton_rips_cuv_zip.setToolTip("Renombra RIPS base y CUV (resultadosmsps) a 800209891_FACTURA_RIPS.json / _CUV.json y crea 800209891_FACTURA.zip con ambos.")

        self.botones_modo = {
            'activa': self.boton_activa,
            'escolar': self.boton_activa,
            'devolucion': self.boton_devolucion,
            'glosa': self.boton_glosa,
            'sura-arl': self.boton_sura_arl,
            'json': self.boton_json,
            'json_cascada': self.boton_json_cascada,
            'solo_cascada': self.boton_solo_cascada,
            'json_rips_cuv_zip': self.boton_rips_cuv_zip,
            'validar_mundial': self.boton_validar_mundial,
            'cuv_nota_ajuste': self.boton_cuv_nota_ajuste,
        }

        self.boton_activa.clicked.connect(lambda: self.iniciar_proceso('activa'))
        self.boton_devolucion.clicked.connect(lambda: self.iniciar_proceso('devolucion'))
        self.boton_glosa.clicked.connect(lambda: self.iniciar_proceso('glosa'))
        self.boton_sura_arl.clicked.connect(lambda: self.iniciar_proceso('sura-arl'))
        self.boton_json.clicked.connect(lambda: self.iniciar_proceso('json'))
        self.boton_json_cascada.clicked.connect(lambda: self.iniciar_proceso('json_cascada'))
        self.boton_solo_cascada.clicked.connect(lambda: self.iniciar_proceso('solo_cascada'))
        self.boton_rips_cuv_zip.clicked.connect(lambda: self.iniciar_proceso('json_rips_cuv_zip'))
        self.boton_validar_mundial.clicked.connect(lambda: self.iniciar_proceso('validar_mundial'))
        self.boton_cuv_nota_ajuste.clicked.connect(lambda: self.iniciar_proceso('cuv_nota_ajuste'))

        # Fila 0
        layout_acciones.addWidget(self.boton_activa, 0, 0)
        layout_acciones.addWidget(self.boton_devolucion, 0, 1)
        layout_acciones.addWidget(self.boton_glosa, 0, 2)
        layout_acciones.addWidget(self.boton_sura_arl, 0, 3)

        # Fila 1
        layout_acciones.addWidget(self.boton_json, 1, 0)
        layout_acciones.addWidget(self.boton_json_cascada, 1, 1)
        layout_acciones.addWidget(self.boton_solo_cascada, 1, 2)
        layout_acciones.addWidget(self.boton_cuv_nota_ajuste, 1, 3)

        # Fila 2
        layout_acciones.addWidget(self.boton_rips_cuv_zip, 2, 0, 1, 2)
        layout_acciones.addWidget(self.boton_validar_mundial, 2, 2, 1, 2)

        grupo_acciones.setLayout(layout_acciones)
        layout_principal.addWidget(grupo_acciones)

        # --- Botón de Cancelar --- #
        self.boton_cancelar = QPushButton("Cancelar Proceso")
        self.boton_cancelar.clicked.connect(self.cancelar_proceso)
        layout_principal.addWidget(self.boton_cancelar)

        # --- Log de Resultados --- #
        self.log_browser, log_group_box = setup_logging_browser("Resultados del Renombrado")
        layout_principal.addWidget(log_group_box)
        
        layout_principal.addStretch()

        self.habilitar_botones() # Llamada inicial para establecer el estado correcto

    def habilitar_botones(self):
        hay_ruta = bool(self.ruta_carpeta_line_edit.text())
        for boton in self.botones_modo.values():
            boton.setEnabled(hay_ruta)
        self.boton_cancelar.setEnabled(False)

    def iniciar_proceso(self, modo):
        ruta_carpeta = self.ruta_carpeta_line_edit.text()
        if not ruta_carpeta:
            self.log_browser.append(f"<font color='{self.color_advertencia}'>Por favor, selecciona una carpeta raíz primero.</font>")
            return

        self.log_browser.clear()
        self.log_browser.append(f"<font color='{self.color_info}'>Iniciando proceso de renombrado modo '{modo}'...</font>")
        
        self.set_controles_habilitados(False, modo_activo=modo)

        self.hilo_trabajo = QThread()
        self.worker = RenombradorWorker(ruta_carpeta, modo)
        self.worker.moveToThread(self.hilo_trabajo)

        self.worker.progreso_actualizado.connect(self.actualizar_log)
        self.worker.proceso_finalizado.connect(self.finalizar_proceso)
        self.hilo_trabajo.started.connect(self.worker.ejecutar)
        
        self.hilo_trabajo.start()

    def actualizar_log(self, mensaje):
        self.log_browser.append(mensaje)

    def finalizar_proceso(self, resultados):
        num_exitosos = len(resultados.get('exitosos', []))
        num_fallidos = len(resultados.get('fallidos', []))

        self.log_browser.append("<br><b>--- Proceso Finalizado ---</b>")
        resumen = f"<b>Resumen: <font color='{self.color_exito}'>{num_exitosos} exitosos</font>, <font color='{self.color_error}'>{num_fallidos} fallidos/advertencias</font></b>"
        self.log_browser.append(resumen)
        self.log_browser.append("<br>")

        if num_fallidos > 0:
            self.log_browser.append(f"<font color='{self.color_error}'><b>Detalles de fallos o advertencias:</b></font>")
            for item in resultados['fallidos']:
                self.log_browser.append(f"- {item['razon']} (Archivo: {item['archivo']})")

        self.set_controles_habilitados(True)
        if self.hilo_trabajo:
            self.hilo_trabajo.quit()
            self.hilo_trabajo.wait()

    def set_controles_habilitados(self, habilitado, modo_activo=None):
        self.ruta_carpeta_line_edit.parent().parent().setEnabled(habilitado)

        for modo, boton in self.botones_modo.items():
            boton.setEnabled(habilitado)
            
            if habilitado:
                boton.setStyleSheet("")
            else:
                if modo == modo_activo:
                    boton.setStyleSheet(f"background-color: {self.color_exito}; color: white;")
                else:
                    boton.setEnabled(False)

        self.boton_cancelar.setEnabled(not habilitado)

    def cancelar_proceso(self):
        if self.worker and self.hilo_trabajo.isRunning():
            self.worker.cancelar()
            self.log_browser.append(f"<font color='{self.color_advertencia}'><b>Cancelando proceso... por favor espere.</b></font>")
            self.boton_cancelar.setEnabled(False)