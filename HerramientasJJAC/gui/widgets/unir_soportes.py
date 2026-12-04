import sys
import os
import re
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QFrame, QLabel, QLineEdit, QPushButton, QHBoxLayout, 
                               QFileDialog, QMessageBox, QProgressBar, QDialog, QScrollArea, QGridLayout, 
                               QGroupBox, QTextEdit, QCheckBox, QApplication)
from PySide6.QtCore import Qt, QThread, Signal, QObject
from logica.workers.unir_soportes_logic import UnirSoportesWorker
from logica.workers.mover_respuesta_raiz_logic import MoverRespuestaRaizWorker
from logica.workers.unir_axa_calixto_logic import unir_axa_calixto_logic
from logica.workers.renombrar_previsora_logic import renombrar_previsora_logic
from logica.workers.unir_facturacion_logic import UnirFacturacionWorker
from gui.common.componentes_comunes import SelectorCarpeta

# Worker para la nueva funcionalidad de AXA Calixto
class UnirAxaCalixtoWorker(QObject):
    progreso_actualizado = Signal(str, int)
    proceso_finalizado = Signal(dict)
    error_ocurrido = Signal(str)

    def __init__(self, dir_origen, dir_destino):
        super().__init__()
        self.dir_origen = dir_origen
        self.dir_destino = dir_destino
        self.running = True

    def ejecutar(self):
        try:
            unir_axa_calixto_logic(
                self.dir_origen,
                self.dir_destino,
                self.progreso_actualizado,
                self.proceso_finalizado,
                self.error_ocurrido
            )
        except Exception as e:
            self.error_ocurrido.emit(str(e))

    def stop(self):
        self.running = False

# Worker para Previsora
class RenombrarPrevisoraWorker(QObject):
    progreso_actualizado = Signal(str, int)
    proceso_finalizado = Signal(dict)
    error_ocurrido = Signal(str)

    def __init__(self, dir_origen):
        super().__init__()
        self.dir_origen = dir_origen
        self.running = True

    def ejecutar(self):
        try:
            renombrar_previsora_logic(
                self.dir_origen,
                self.progreso_actualizado,
                self.proceso_finalizado,
                self.error_ocurrido
            )
        except Exception as e:
            self.error_ocurrido.emit(str(e))

    def stop(self):
        self.running = False


class ResultadosDialog(QDialog):
    """
    Ventana de resultados que muestra los éxitos y fallos del proceso en un formato que permite copiar.
    """
    def __init__(self, resultados, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Resultados de la Unión de Soportes")
        self.setMinimumSize(850, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        
        label_titulo = QLabel("📊 Resultados del Procesamiento")
        label_titulo.setStyleSheet("""
            font-size: 20px; 
            font-weight: bold; 
            color: #ecf0f1; 
            padding: 8px;
            background-color: #34495e;
            border-radius: 6px;
        """)
        label_titulo.setAlignment(Qt.AlignCenter)
        layout.addWidget(label_titulo)

        # Resumen superior en badges
        layout_resumen = QHBoxLayout()
        layout_resumen.setSpacing(12)
        
        cant_exitos = len(resultados.get('exitosos', []))
        cant_fallidos = len(resultados.get('fallidos', []))
        
        badge_exito = QLabel(f"✔ Éxitos: {cant_exitos}")
        badge_exito.setStyleSheet("""
            background-color: #27ae60;
            color: white;
            font-weight: bold;
            font-size: 13px;
            padding: 6px 16px;
            border-radius: 12px;
        """)
        badge_exito.setAlignment(Qt.AlignCenter)
        layout_resumen.addWidget(badge_exito)

        badge_error = QLabel(f"✖ Fallidos: {cant_fallidos}")
        badge_error.setStyleSheet("""
            background-color: #e74c3c;
            color: white;
            font-weight: bold;
            font-size: 13px;
            padding: 6px 16px;
            border-radius: 12px;
        """)
        badge_error.setAlignment(Qt.AlignCenter)
        layout_resumen.addWidget(badge_error)

        layout_resumen.addStretch()
        layout.addLayout(layout_resumen)

        resultados_texto = QTextEdit()
        resultados_texto.setReadOnly(True)
        resultados_texto.setStyleSheet("""
            QTextEdit {
                background-color: #2c3e50;
                color: #ecf0f1;
                border: 2px solid #34495e;
                border-radius: 6px;
                padding: 10px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 13px;
            }
        """)
        
        html_content = ""

        if resultados.get('exitosos'):
            html_content += f'<h3 style="color: #2ecc71; margin-bottom: 8px;">✔ FACTURAS PROCESADAS CON ÉXITO ({cant_exitos})</h3>'
            html_content += '<div style="color: #ecf0f1; margin-bottom: 15px;">'
            for item in resultados['exitosos']:
                html_content += f'<div style="margin-bottom: 4px; padding: 4px 8px; background-color: #34495e; border-radius: 4px;">'
                html_content += f'<span style="color: #2ecc71; font-weight: bold;">✔ {item["carpeta"]}</span>: {item["razon"]}'
                html_content += '</div>'
            html_content += '</div>'

        if resultados.get('fallidos'):
            html_content += f'<h3 style="color: #e74c3c; margin-top: 15px; margin-bottom: 8px;">✖ ADVERTENCIAS / ERRORES ({cant_fallidos})</h3>'
            html_content += '<div style="color: #ecf0f1;">'
            for item in resultados['fallidos']:
                html_content += f'<div style="margin-bottom: 4px; padding: 4px 8px; background-color: #3b2323; border-radius: 4px;">'
                html_content += f'<span style="color: #e74c3c; font-weight: bold;">✖ {item["carpeta"]}</span>: {item["razon"]}'
                html_content += '</div>'
            html_content += '</div>'
        
        resultados_texto.setHtml(html_content)
        layout.addWidget(resultados_texto)

        layout_botones = QHBoxLayout()
        boton_copiar = QPushButton("📋 Copiar Reporte")
        boton_copiar.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 18px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        boton_copiar.clicked.connect(lambda: self._copiar_reporte(resultados_texto))

        boton_cerrar = QPushButton("Cerrar")
        boton_cerrar.setStyleSheet("""
            QPushButton {
                background-color: #7f8c8d;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 18px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #95a5a6; }
        """)
        boton_cerrar.clicked.connect(self.accept)

        layout_botones.addStretch()
        layout_botones.addWidget(boton_copiar)
        layout_botones.addWidget(boton_cerrar)
        layout.addLayout(layout_botones)

    def _copiar_reporte(self, text_edit):
        clipboard = QApplication.clipboard()
        clipboard.setText(text_edit.toPlainText())
        QMessageBox.information(self, "Copiado", "El reporte ha sido copiado al portapapeles.")


class ResultadosProcesamientoDialog(QDialog):
    """
    Ventana de resultados genérica para procesos de unión/renombrado.
    Muestra éxitos y errores en un formato visual y permite copiar el texto.
    """
    def __init__(self, resultados, parent=None):
        super().__init__(parent)
        tipo = resultados.get('tipo_proceso', 'Previsora')
        titulo = "Renombrar Previsora" if tipo == 'Previsora' else "Unir AXA Calixto"
        color_tema = "#9b59b6" if tipo == 'Previsora' else "#3498db"
        
        self.setWindowTitle(f"Resultados - {titulo}")
        self.setMinimumSize(900, 650)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Título principal
        label_titulo = QLabel(f"📊 Reporte de {titulo}")
        label_titulo.setStyleSheet(f"""
            font-size: 22px;
            font-weight: bold;
            color: {color_tema};
            padding: 10px;
            background-color: #34495e;
            border-radius: 5px;
        """)
        label_titulo.setAlignment(Qt.AlignCenter)
        layout.addWidget(label_titulo)

        # Resumen en tarjetas
        layout_resumen = QHBoxLayout()
        layout_resumen.setSpacing(10)
        layout_resumen.addStretch()
        
        card_total = self._crear_tarjeta("📦 ZIPs", str(resultados.get('total_zips', 0)), "#3498db")
        layout_resumen.addWidget(card_total)
        
        card_exitos = self._crear_tarjeta("✅ Éxitos", str(len(resultados.get('renombrados', []))), "#27ae60")
        layout_resumen.addWidget(card_exitos)
        
        if resultados.get('sin_codigo'):
            card_sin_codigo = self._crear_tarjeta("⚠️ Sin Código", str(len(resultados.get('sin_codigo', []))), "#f39c12")
            layout_resumen.addWidget(card_sin_codigo)
        
        if resultados.get('errores'):
            card_errores = self._crear_tarjeta("❌ Errores", str(len(resultados.get('errores', []))), "#e74c3c")
            layout_resumen.addWidget(card_errores)
        
        layout_resumen.addStretch()
        layout.addLayout(layout_resumen)

        # Área de texto
        resultados_texto = QTextEdit()
        resultados_texto.setReadOnly(True)
        resultados_texto.setStyleSheet("""
            QTextEdit {
                background-color: #2c3e50;
                color: #ecf0f1;
                border: 2px solid #34495e;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 14px;
            }
        """)
        
        html_content = ""
        if resultados.get('renombrados'):
            html_content += f'<h2 style="color: #27ae60; font-size: 16px; margin-top: 5px; margin-bottom: 10px;">✅ ARCHIVOS GENERADOS ({len(resultados["renombrados"])})</h2>'
            html_content += '<div style="color: #ecf0f1;">'
            for item in resultados['renombrados']:
                html_content += f'<div style="margin-bottom: 4px; padding: 4px 8px; background-color: #34495e; border-radius: 3px;">'
                html_content += f'{item["original"]} <span style="color: #27ae60; font-weight: bold;">→</span> <span style="color: #2ecc71; font-weight: bold;">{item["nuevo"]}</span>'
                html_content += '</div>'
            html_content += '</div><br>'

        if resultados.get('sin_codigo'):
            html_content += f'<h2 style="color: #f39c12; font-size: 16px; margin-top: 10px;">⚠️ ARCHIVOS SIN CÓDIGO DETECTADO ({len(resultados["sin_codigo"])})</h2>'
            html_content += '<div style="color: #ecf0f1;">'
            for nombre in resultados['sin_codigo']:
                html_content += f'<div style="margin-bottom: 2px;">• {nombre}</div>'
            html_content += '</div><br>'
        
        if resultados.get('errores'):
            html_content += f'<h2 style="color: #e74c3c; font-size: 16px; margin-top: 10px;">❌ ERRORES DE PROCESAMIENTO ({len(resultados["errores"])})</h2>'
            html_content += '<div style="color: #ecf0f1;">'
            for error in resultados['errores']:
                html_content += f'<div style="margin-bottom: 5px;">'
                html_content += f'<span style="color: #e74c3c; font-weight: bold;">{error["archivo"]}</span>: {error["error"]}'
                html_content += '</div>'
            html_content += '</div>'
        
        resultados_texto.setHtml(html_content)
        layout.addWidget(resultados_texto)

        # Botones
        layout_botones = QHBoxLayout()
        boton_copiar = QPushButton("📋 Copiar Todo")
        boton_copiar.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 20px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        boton_copiar.clicked.connect(lambda: self._copiar_texto(resultados_texto))
        
        boton_cerrar = QPushButton("✖ Cerrar")
        boton_cerrar.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 20px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #c0392b; }
        """)
        boton_cerrar.clicked.connect(self.accept)
        
        layout_botones.addStretch()
        layout_botones.addWidget(boton_copiar)
        layout_botones.addWidget(boton_cerrar)
        layout.addLayout(layout_botones)

    def _crear_tarjeta(self, titulo, valor, color):
        frame = QFrame()
        frame.setStyleSheet(f"""
            QFrame {{
                background-color: {color};
                border-radius: 6px;
                padding: 5px;
            }}
        """)
        frame.setFixedWidth(100)
        frame.setFixedHeight(60)
        
        layout = QVBoxLayout(frame)
        layout.setSpacing(0)
        layout.setContentsMargins(2, 2, 2, 2)
        
        label_titulo = QLabel(titulo)
        label_titulo.setStyleSheet("color: white; font-size: 10px; font-weight: bold;")
        label_titulo.setAlignment(Qt.AlignCenter)
        
        label_valor = QLabel(valor)
        label_valor.setStyleSheet("color: white; font-size: 18px; font-weight: bold;")
        label_valor.setAlignment(Qt.AlignCenter)
        
        layout.addWidget(label_titulo)
        layout.addWidget(label_valor)
        return frame
    
    def _copiar_texto(self, text_edit):
        clipboard = QApplication.clipboard()
        clipboard.setText(text_edit.toPlainText())
        QMessageBox.information(self, "Copiado", "El texto ha sido copiado al portapapeles.")


class UnirSoportesWidget(QWidget):
    """
    Widget principal para la herramienta "Unir Soportes", con diseño moderno,
    filtro selectivo de facturas y soporte para Modo Proforma en radicación ADRES.
    """
    def __init__(self):
        super().__init__()
        self.worker_thread = None
        self.worker = None
        self.mover_worker_thread = None
        self.mover_worker = None
        self.axa_worker_thread = None
        self.axa_worker = None
        self.previsora_worker_thread = None
        self.previsora_worker = None
        self.facturacion_worker_thread = None
        self.facturacion_worker = None
        self.modo_procesamiento = "Aseguradoras"

        self.crear_widgets()

    def crear_widgets(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(0, 0, 0, 0)
        layout_principal.setSpacing(0)

        # ScrollArea principal para garantizar adaptabilidad y estética limpia
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        widget_contenedor = QWidget()
        widget_contenedor.setStyleSheet("background: transparent;")
        layout_contenido = QVBoxLayout(widget_contenedor)
        layout_contenido.setContentsMargins(20, 15, 20, 20)
        layout_contenido.setSpacing(16)

        # === 0. ENCABEZADO MODERNO ===
        header_frame = QFrame()
        header_frame.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1f2c39, stop:1 #2c3e50);
                border-radius: 8px;
                padding: 12px 18px;
                border: 1px solid #34495e;
            }
        """)
        layout_header = QVBoxLayout(header_frame)
        layout_header.setSpacing(4)
        layout_header.setContentsMargins(0, 0, 0, 0)

        label_titulo = QLabel("📑 Unir Soportes y Cartas Glosas")
        label_titulo.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff;")
        label_subtitulo = QLabel("Fusión organizada de cartas glosas y soportes para Aseguradoras y radicación ADRES (incluyendo Modo Proforma).")
        label_subtitulo.setStyleSheet("font-size: 11px; color: #bdc3c7;")
        layout_header.addWidget(label_titulo)
        layout_header.addWidget(label_subtitulo)
        layout_contenido.addWidget(header_frame)

        # === 1. CARPETA DE ORIGEN Y FILTRO SELECTIVO ===
        group_origen = QGroupBox("1. Directorio de Trabajo y Filtro de Facturas")
        group_origen.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                border: 1px solid #3a506b;
                border-radius: 8px;
                margin-top: 10px;
                padding: 12px;
                background-color: #273746;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 5px;
                color: #5dade2;
            }
        """)
        layout_origen = QVBoxLayout(group_origen)
        layout_origen.setSpacing(10)

        # Selector de carpeta principal
        self.selector_origen = SelectorCarpeta("Carpeta de Cuenta de Cobro / Facturas:")
        layout_origen.addWidget(self.selector_origen)

        # Card del Filtro de Facturas
        filtro_frame = QFrame()
        filtro_frame.setStyleSheet("""
            QFrame {
                background-color: #202d3a;
                border: 1px solid #2e4053;
                border-radius: 6px;
                padding: 8px;
            }
        """)
        layout_filtro = QVBoxLayout(filtro_frame)
        layout_filtro.setSpacing(6)
        layout_filtro.setContentsMargins(8, 8, 8, 8)

        # Barra superior del filtro con badges y botones de acción rápida
        layout_barra_filtro = QHBoxLayout()
        label_filtro_titulo = QLabel("🎯 Filtro de Facturas / IDs a procesar (Opcional):")
        label_filtro_titulo.setStyleSheet("font-weight: bold; font-size: 11px; color: #ecf0f1;")
        layout_barra_filtro.addWidget(label_filtro_titulo)

        self.label_contador_filtro = QLabel("ℹ️ Sin filtro (se procesarán todas)")
        self.label_contador_filtro.setStyleSheet("color: #95a5a6; font-size: 11px; font-style: italic;")
        layout_barra_filtro.addWidget(self.label_contador_filtro)

        layout_barra_filtro.addStretch()

        btn_pegar_filtro = QPushButton("📋 Pegar")
        btn_pegar_filtro.setToolTip("Pegar texto desde el portapapeles")
        btn_pegar_filtro.setCursor(Qt.PointingHandCursor)
        btn_pegar_filtro.setStyleSheet("""
            QPushButton {
                background-color: #2980b9;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #3498db; }
        """)
        btn_pegar_filtro.clicked.connect(self._pegar_portapapeles_filtro)
        layout_barra_filtro.addWidget(btn_pegar_filtro)

        btn_limpiar_filtro = QPushButton("🧹 Limpiar")
        btn_limpiar_filtro.setToolTip("Limpiar el filtro para procesar todas las facturas")
        btn_limpiar_filtro.setCursor(Qt.PointingHandCursor)
        btn_limpiar_filtro.setStyleSheet("""
            QPushButton {
                background-color: #4a5d6e;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 4px 10px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #5d6d7e; }
        """)
        btn_limpiar_filtro.clicked.connect(self._limpiar_filtro)
        layout_barra_filtro.addWidget(btn_limpiar_filtro)

        layout_filtro.addLayout(layout_barra_filtro)

        self.text_lista_facturas = QTextEdit()
        self.text_lista_facturas.setPlaceholderText(
            "Pega aquí los IDs o números de las facturas que deseas unir (ej: FECR360105, 360105, etc. uno por línea).\n"
            "Si lo dejas en blanco, el sistema procesará todas las subcarpetas encontradas."
        )
        self.text_lista_facturas.setMaximumHeight(68)
        self.text_lista_facturas.setStyleSheet("""
            QTextEdit {
                background-color: #1a252f;
                color: #ecf0f1;
                border: 1px solid #34495e;
                border-radius: 4px;
                padding: 6px;
                font-size: 11px;
                font-family: 'Consolas', 'Segoe UI', monospace;
            }
            QTextEdit:focus {
                border: 1px solid #3498db;
            }
        """)
        self.text_lista_facturas.textChanged.connect(self._actualizar_contador_filtro)
        layout_filtro.addWidget(self.text_lista_facturas)

        layout_origen.addWidget(filtro_frame)
        layout_contenido.addWidget(group_origen)

        # === 2. UNIÓN PRINCIPAL (ASEGURADORAS / ADRES) ===
        group_union = QGroupBox("2. Unión de Soportes y Modalidades")
        group_union.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                border: 1px solid #3a506b;
                border-radius: 8px;
                margin-top: 10px;
                padding: 14px;
                background-color: #273746;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 5px;
                color: #2ecc71;
            }
        """)
        layout_union = QVBoxLayout(group_union)
        layout_union.setSpacing(12)

        # Botones selectores de modo (Segmented Style)
        layout_selector_modo = QHBoxLayout()
        layout_selector_modo.setSpacing(10)

        self.boton_aseguradoras = QPushButton("🏥 Aseguradoras (SOAT / EPS / Seguros)")
        self.boton_aseguradoras.setCheckable(True)
        self.boton_aseguradoras.setChecked(True)
        self.boton_aseguradoras.setCursor(Qt.PointingHandCursor)
        self.boton_aseguradoras.setMinimumHeight(40)
        self.boton_aseguradoras.clicked.connect(lambda: self.seleccionar_modo("Aseguradoras"))

        self.boton_adres = QPushButton("🏛️ ADRES (Cuentas Médicas / Fosyga)")
        self.boton_adres.setCheckable(True)
        self.boton_adres.setCursor(Qt.PointingHandCursor)
        self.boton_adres.setMinimumHeight(40)
        self.boton_adres.clicked.connect(lambda: self.seleccionar_modo("ADRES"))

        self._actualizar_estilo_botones_modo()
        layout_selector_modo.addWidget(self.boton_aseguradoras)
        layout_selector_modo.addWidget(self.boton_adres)
        layout_union.addLayout(layout_selector_modo)

        # Contenedor de opciones de unión
        frame_opciones_union = QFrame()
        frame_opciones_union.setStyleSheet("""
            QFrame {
                background-color: #202d3a;
                border: 1px solid #2e4053;
                border-radius: 6px;
                padding: 10px;
            }
        """)
        layout_opciones_union = QVBoxLayout(frame_opciones_union)
        layout_opciones_union.setSpacing(8)
        layout_opciones_union.setContentsMargins(10, 10, 10, 10)

        # Checkbox Solo Soportes
        self.checkbox_solo_soportes = QCheckBox("🔧 Modo Solo Soportes (unir archivos sin requerir Carta/Respuesta Glosa)")
        self.checkbox_solo_soportes.setStyleSheet("""
            QCheckBox {
                color: #ecf0f1;
                font-size: 11px;
                padding: 2px;
            }
            QCheckBox::indicator {
                width: 17px;
                height: 17px;
            }
        """)
        self.checkbox_solo_soportes.setToolTip(
            "Activa este modo para fusionar únicamente los archivos de soporte,\n"
            "sin requerir la presencia de la Carta Glosa o Respuesta Glosa."
        )
        layout_opciones_union.addWidget(self.checkbox_solo_soportes)

        # Opciones exclusivas de ADRES
        self.widget_opciones_adres = QWidget()
        self.widget_opciones_adres.setStyleSheet("background: transparent;")
        layout_opciones_adres = QVBoxLayout(self.widget_opciones_adres)
        layout_opciones_adres.setContentsMargins(0, 0, 0, 0)
        layout_opciones_adres.setSpacing(8)

        # Checkbox Modo Proforma
        self.checkbox_modo_proforma = QCheckBox("⚖️ Modo Proforma ADRES (Recurso + Poder + Glosa + Soportes)")
        self.checkbox_modo_proforma.setStyleSheet("""
            QCheckBox {
                color: #f1c40f;
                font-weight: bold;
                font-size: 11px;
                padding: 2px;
            }
            QCheckBox::indicator {
                width: 17px;
                height: 17px;
            }
        """)
        self.checkbox_modo_proforma.setToolTip(
            "Une los documentos respetando el orden estricto de radicación proforma:\n"
            "1. Proforma / Recurso de Reposición\n"
            "2. Poder.pdf (archivo común exterior)\n"
            "3. Respuesta de Glosa\n"
            "4. Epicrisis y demás soportes"
        )
        self.checkbox_modo_proforma.toggled.connect(self._toggle_modo_proforma)
        layout_opciones_adres.addWidget(self.checkbox_modo_proforma)

        # Subframe para selección de Poder.pdf
        self.frame_proforma = QFrame()
        self.frame_proforma.setVisible(False)
        self.frame_proforma.setStyleSheet("""
            QFrame {
                background-color: #17202a;
                border: 1px dashed #f39c12;
                border-radius: 6px;
                padding: 8px;
            }
        """)
        layout_frame_proforma = QVBoxLayout(self.frame_proforma)
        layout_frame_proforma.setSpacing(6)
        layout_frame_proforma.setContentsMargins(8, 8, 8, 8)

        label_orden_proforma = QLabel("📋 Orden de fusión: 1° Proforma ➔ 2° Poder.pdf ➔ 3° Respuesta Glosa ➔ 4° Epicrisis y soportes")
        label_orden_proforma.setStyleSheet("color: #f39c12; font-size: 10px; font-weight: bold;")
        layout_frame_proforma.addWidget(label_orden_proforma)

        layout_poder_input = QHBoxLayout()
        layout_poder_input.setSpacing(6)

        label_poder = QLabel("📄 Archivo Poder.pdf:")
        label_poder.setStyleSheet("color: #ecf0f1; font-size: 11px; font-weight: bold;")
        layout_poder_input.addWidget(label_poder)

        self.entry_poder = QLineEdit()
        self.entry_poder.setPlaceholderText("Selecciona el archivo Poder.pdf común para todas las facturas...")
        self.entry_poder.setReadOnly(True)
        self.entry_poder.setStyleSheet("""
            QLineEdit {
                background-color: #2c3e50;
                color: #ecf0f1;
                border: 1px solid #34495e;
                border-radius: 4px;
                padding: 5px;
                font-size: 11px;
            }
        """)
        layout_poder_input.addWidget(self.entry_poder)

        btn_examinar_poder = QPushButton("Examinar...")
        btn_examinar_poder.setCursor(Qt.PointingHandCursor)
        btn_examinar_poder.setStyleSheet("""
            QPushButton {
                background-color: #d35400;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 5px 12px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #e67e22; }
        """)
        btn_examinar_poder.clicked.connect(self._examinar_poder)
        layout_poder_input.addWidget(btn_examinar_poder)

        btn_quitar_poder = QPushButton("✖")
        btn_quitar_poder.setToolTip("Quitar selección de archivo Poder")
        btn_quitar_poder.setCursor(Qt.PointingHandCursor)
        btn_quitar_poder.setFixedWidth(28)
        btn_quitar_poder.setStyleSheet("""
            QPushButton {
                background-color: #7f8c8d;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 5px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #c0392b; }
        """)
        btn_quitar_poder.clicked.connect(self._quitar_poder)
        layout_poder_input.addWidget(btn_quitar_poder)

        layout_frame_proforma.addLayout(layout_poder_input)
        layout_opciones_adres.addWidget(self.frame_proforma)

        layout_opciones_union.addWidget(self.widget_opciones_adres)
        self.widget_opciones_adres.setVisible(False) # Inicialmente en Aseguradoras

        layout_union.addWidget(frame_opciones_union)

        # Botón Principal de Iniciar Unión
        self.boton_procesar = QPushButton("▶ Iniciar Unión de Soportes")
        self.boton_procesar.setMinimumHeight(48)
        self.boton_procesar.setCursor(Qt.PointingHandCursor)
        self.boton_procesar.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2ecc71, stop:1 #27ae60);
                color: white;
                border: 1px solid #1e8449;
                border-radius: 6px;
                padding: 10px;
                font-weight: bold;
                font-size: 14px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #38d97a, stop:1 #2ecc71);
                border-color: #27ae60;
            }
            QPushButton:pressed {
                background: #1e8449;
            }
            QPushButton:disabled {
                background: #5d6d7e;
                border: none;
                color: #a6acaf;
            }
        """)
        self.boton_procesar.clicked.connect(self.iniciar_procesamiento)
        layout_union.addWidget(self.boton_procesar)

        layout_contenido.addWidget(group_union)

        # === 3. HERRAMIENTAS ESPECIALIZADAS Y ORGANIZACIÓN ===
        group_especializado = QGroupBox("3. Herramientas Especializadas y Organización")
        group_especializado.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                border: 1px solid #3a506b;
                border-radius: 8px;
                margin-top: 10px;
                padding: 12px;
                background-color: #273746;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 5px;
                color: #e67e22;
            }
        """)
        layout_especializado = QGridLayout(group_especializado)
        layout_especializado.setSpacing(10)

        # Botón AXA Calixto
        self.boton_unir_axa = QPushButton("🔗 Unir AXA Calixto")
        self.boton_unir_axa.setMinimumHeight(42)
        self.boton_unir_axa.setCursor(Qt.PointingHandCursor)
        self.boton_unir_axa.setStyleSheet("""
            QPushButton {
                background-color: #2980b9;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #3498db; }
            QPushButton:pressed { background-color: #1f618d; }
            QPushButton:disabled { background-color: #5d6d7e; }
        """)
        self.boton_unir_axa.clicked.connect(self.iniciar_union_axa)

        # Botón Previsora
        self.boton_renombrar_previsora = QPushButton("📝 Renombrar Previsora")
        self.boton_renombrar_previsora.setMinimumHeight(42)
        self.boton_renombrar_previsora.setCursor(Qt.PointingHandCursor)
        self.boton_renombrar_previsora.setStyleSheet("""
            QPushButton {
                background-color: #8e44ad;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #9b59b6; }
            QPushButton:pressed { background-color: #71368a; }
            QPushButton:disabled { background-color: #5d6d7e; }
        """)
        self.boton_renombrar_previsora.clicked.connect(self.iniciar_renombrar_previsora)

        # Botón Mover Respuestas a Raíz
        self.boton_mover_respuestas = QPushButton("📤 Mover Respuestas a Raíz")
        self.boton_mover_respuestas.setMinimumHeight(42)
        self.boton_mover_respuestas.setCursor(Qt.PointingHandCursor)
        self.boton_mover_respuestas.setStyleSheet("""
            QPushButton {
                background-color: #d35400;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #e67e22; }
            QPushButton:pressed { background-color: #a04000; }
            QPushButton:disabled { background-color: #5d6d7e; }
        """)
        self.boton_mover_respuestas.clicked.connect(self.iniciar_movimiento_respuestas)

        # Botón Unir Facturación
        self.boton_unir_facturacion = QPushButton("🧾 Unir Facturación")
        self.boton_unir_facturacion.setMinimumHeight(42)
        self.boton_unir_facturacion.setCursor(Qt.PointingHandCursor)
        self.boton_unir_facturacion.setToolTip(
            "Une en orden: 1° Factura (FECR...) ➔ 2° FURIPS (admisión) ➔ 3° Anexos (FECR + admisión),\n"
            "relacionando cada factura con su admisión (pedido) desde FoxPro (VTFACC) usando hilos."
        )
        self.boton_unir_facturacion.setStyleSheet("""
            QPushButton {
                background-color: #16a085;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #1abc9c; }
            QPushButton:pressed { background-color: #0e6655; }
            QPushButton:disabled { background-color: #5d6d7e; }
        """)
        self.boton_unir_facturacion.clicked.connect(self.iniciar_union_facturacion)

        layout_especializado.addWidget(self.boton_unir_axa, 0, 0)
        layout_especializado.addWidget(self.boton_renombrar_previsora, 0, 1)
        layout_especializado.addWidget(self.boton_mover_respuestas, 1, 0)
        layout_especializado.addWidget(self.boton_unir_facturacion, 1, 1)

        layout_contenido.addWidget(group_especializado)

        # === 4. PROGRESO Y ESTADO ===
        group_progreso = QGroupBox("4. Progreso y Estado")
        group_progreso.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 12px;
                border: 1px solid #3a506b;
                border-radius: 8px;
                margin-top: 10px;
                padding: 12px;
                background-color: #273746;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 5px;
                color: #3498db;
            }
        """)
        layout_progreso = QVBoxLayout(group_progreso)
        layout_progreso.setSpacing(8)

        self.label_progreso = QLabel("Listo para procesar.")
        self.label_progreso.setStyleSheet("color: #ecf0f1; font-size: 11px;")
        layout_progreso.addWidget(self.label_progreso)

        self.barra_progreso = QProgressBar()
        self.barra_progreso.setValue(0)
        self.barra_progreso.setTextVisible(True)
        self.barra_progreso.setStyleSheet("""
            QProgressBar {
                border: 1px solid #34495e;
                border-radius: 5px;
                text-align: center;
                color: white;
                background-color: #1a252f;
                height: 22px;
                font-size: 11px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #27ae60;
                border-radius: 4px;
            }
        """)
        layout_progreso.addWidget(self.barra_progreso)

        layout_contenido.addWidget(group_progreso)
        layout_contenido.addStretch()

        scroll_area.setWidget(widget_contenedor)
        layout_principal.addWidget(scroll_area)

    def _actualizar_estilo_botones_modo(self):
        estilo_activo = """
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: 2px solid #2ecc71;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
                font-size: 12px;
            }
        """
        estilo_inactivo = """
            QPushButton {
                background-color: #2c3e50;
                color: #bdc3c7;
                border: 1px solid #34495e;
                border-radius: 6px;
                padding: 8px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #34495e;
                color: white;
            }
        """
        if self.modo_procesamiento == "Aseguradoras":
            self.boton_aseguradoras.setStyleSheet(estilo_activo)
            self.boton_adres.setStyleSheet(estilo_inactivo)
        else:
            self.boton_aseguradoras.setStyleSheet(estilo_inactivo)
            self.boton_adres.setStyleSheet(estilo_activo)

    def seleccionar_modo(self, modo):
        self.modo_procesamiento = modo
        if modo == "Aseguradoras":
            self.boton_aseguradoras.setChecked(True)
            self.boton_adres.setChecked(False)
            self.widget_opciones_adres.setVisible(False)
        else:
            self.boton_adres.setChecked(True)
            self.boton_aseguradoras.setChecked(False)
            self.widget_opciones_adres.setVisible(True)
        self._actualizar_estilo_botones_modo()

    def _parsear_tokens_filtro(self, texto: str) -> list[str]:
        tokens = []
        for linea in re.split(r'[\r\n,;\t]+', texto):
            linea = linea.strip()
            if not linea:
                continue
            linea = re.sub(r'\b(FECR|FCR|COEX|FERR|FERD)\s+(\d+)\b', r'\1\2', linea, flags=re.IGNORECASE)
            for part in linea.split():
                p = part.strip()
                if p:
                    tokens.append(p)
        return tokens

    def _actualizar_contador_filtro(self):
        texto = self.text_lista_facturas.toPlainText().strip()
        if not texto:
            self.label_contador_filtro.setText("ℹ️ Sin filtro (se procesarán todas)")
            self.label_contador_filtro.setStyleSheet("color: #95a5a6; font-size: 11px; font-style: italic;")
        else:
            tokens = self._parsear_tokens_filtro(texto)
            self.label_contador_filtro.setText(f"🎯 Filtro activo: {len(tokens)} factura(s)")
            self.label_contador_filtro.setStyleSheet("color: #2ecc71; font-size: 11px; font-weight: bold;")

    def _pegar_portapapeles_filtro(self):
        clipboard = QApplication.clipboard()
        texto = clipboard.text()
        if texto and texto.strip():
            texto_actual = self.text_lista_facturas.toPlainText().strip()
            if texto_actual:
                self.text_lista_facturas.setPlainText(texto_actual + "\n" + texto.strip())
            else:
                self.text_lista_facturas.setPlainText(texto.strip())

    def _limpiar_filtro(self):
        self.text_lista_facturas.clear()

    def _toggle_modo_proforma(self, checked):
        self.frame_proforma.setVisible(checked)
        if checked and self.checkbox_solo_soportes.isChecked():
            self.checkbox_solo_soportes.setChecked(False)

    def _examinar_poder(self):
        ruta_sugerida = self.selector_origen.path() or ""
        archivo, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar archivo Poder (PDF)",
            ruta_sugerida,
            "Archivos PDF (*.pdf)"
        )
        if archivo:
            self.entry_poder.setText(archivo)

    def _quitar_poder(self):
        self.entry_poder.clear()

    def es_proceso_en_ejecucion(self):
        if (self.worker_thread and self.worker_thread.isRunning()) or \
           (self.mover_worker_thread and self.mover_worker_thread.isRunning()) or \
           (self.axa_worker_thread and self.axa_worker_thread.isRunning()) or \
           (self.previsora_worker_thread and self.previsora_worker_thread.isRunning()) or \
           (self.facturacion_worker_thread and self.facturacion_worker_thread.isRunning()):
            QMessageBox.warning(self, "Proceso en curso", "Ya hay un proceso en ejecución. Por favor, espere a que termine.")
            return True
        return False

    def iniciar_procesamiento(self):
        if self.es_proceso_en_ejecucion(): return
        
        ruta_origen = self.selector_origen.path()
        if not ruta_origen:
            QMessageBox.critical(self, "Error", "Por favor, selecciona una carpeta de origen para la unión estándar.")
            return

        # Parsear filtro de facturas si fue suministrado
        texto_filtro = self.text_lista_facturas.toPlainText().strip()
        filtro_facturas = self._parsear_tokens_filtro(texto_filtro) if texto_filtro else []

        solo_soportes = self.checkbox_solo_soportes.isChecked()
        modo_proforma = False
        ruta_poder = None

        # Validación Modo Proforma ADRES
        if self.modo_procesamiento == "ADRES" and self.checkbox_modo_proforma.isChecked():
            modo_proforma = True
            ruta_poder = self.entry_poder.text().strip()
            if not ruta_poder or not os.path.isfile(ruta_poder):
                # Pedir al usuario el archivo Poder.pdf mediante diálogo
                archivo_poder, _ = QFileDialog.getOpenFileName(
                    self,
                    "Seleccionar archivo Poder (PDF) para Modo Proforma",
                    ruta_origen,
                    "Archivos PDF (*.pdf)"
                )
                if archivo_poder and os.path.isfile(archivo_poder):
                    self.entry_poder.setText(archivo_poder)
                    ruta_poder = archivo_poder
                else:
                    QMessageBox.warning(
                        self,
                        "Poder Requerido",
                        "El Modo Proforma requiere especificar el archivo 'Poder.pdf' común para unir en cada factura.\n"
                        "Por favor, selecciona el archivo antes de continuar."
                    )
                    return

        self.deshabilitar_botones()
        self.boton_procesar.setText("Procesando unión...")
        
        self.worker_thread = QThread()
        self.worker = UnirSoportesWorker(
            ruta_carpeta_raiz=ruta_origen,
            modo=self.modo_procesamiento,
            solo_soportes=solo_soportes,
            filtro_facturas=filtro_facturas,
            modo_proforma=modo_proforma,
            ruta_poder=ruta_poder
        )
        self.worker.moveToThread(self.worker_thread)
        self.worker.progreso_actualizado.connect(self.actualizar_progreso_simple)
        self.worker.proceso_finalizado.connect(self.proceso_finalizado_estandar)
        self.worker_thread.started.connect(self.worker.ejecutar)
        self.worker_thread.start()

    def iniciar_movimiento_respuestas(self):
        if self.es_proceso_en_ejecucion(): return

        ruta_origen = self.selector_origen.path()
        if not ruta_origen:
            QMessageBox.critical(self, "Error", "Por favor, selecciona una carpeta de origen para mover las respuestas.")
            return

        self.deshabilitar_botones()
        self.boton_mover_respuestas.setText("Moviendo...")

        self.mover_worker_thread = QThread()
        self.mover_worker = MoverRespuestaRaizWorker(ruta_origen)
        self.mover_worker.moveToThread(self.mover_worker_thread)
        self.mover_worker.progreso_actualizado.connect(self.actualizar_progreso_simple)
        self.mover_worker.proceso_finalizado.connect(self.proceso_movimiento_finalizado)
        self.mover_worker_thread.started.connect(self.mover_worker.ejecutar)
        self.mover_worker_thread.start()

    def iniciar_union_axa(self):
        if self.es_proceso_en_ejecucion(): return

        dir_origen = self.selector_origen.path()
        if not dir_origen:
            QMessageBox.critical(self, "Error", "Debe seleccionar la carpeta de origen que contiene los archivos .zip.")
            return

        dir_destino = QFileDialog.getExistingDirectory(self, "Seleccione la carpeta donde se guardarán los PDFs unidos")
        if not dir_destino:
            return

        self.deshabilitar_botones()
        self.boton_unir_axa.setText("Procesando AXA...")

        self.axa_worker_thread = QThread()
        self.axa_worker = UnirAxaCalixtoWorker(dir_origen, dir_destino)
        self.axa_worker.moveToThread(self.axa_worker_thread)
        self.axa_worker.progreso_actualizado.connect(self.actualizar_progreso_axa)
        self.axa_worker.proceso_finalizado.connect(self.proceso_axa_finalizado)
        self.axa_worker.error_ocurrido.connect(self.proceso_axa_error)
        self.axa_worker_thread.started.connect(self.axa_worker.ejecutar)
        self.axa_worker_thread.start()

    def iniciar_renombrar_previsora(self):
        if self.es_proceso_en_ejecucion(): return

        dir_origen = self.selector_origen.path()
        if not dir_origen:
            QMessageBox.critical(self, "Error", "Debe seleccionar la carpeta que contiene los archivos .zip de Previsora.")
            return

        self.deshabilitar_botones()
        self.boton_renombrar_previsora.setText("Procesando Previsora...")

        self.previsora_worker_thread = QThread()
        self.previsora_worker = RenombrarPrevisoraWorker(dir_origen)
        self.previsora_worker.moveToThread(self.previsora_worker_thread)
        self.previsora_worker.progreso_actualizado.connect(self.actualizar_progreso_axa)
        self.previsora_worker.proceso_finalizado.connect(self.proceso_previsora_finalizado)
        self.previsora_worker.error_ocurrido.connect(self.proceso_previsora_error)
        self.previsora_worker_thread.started.connect(self.previsora_worker.ejecutar)
        self.previsora_worker_thread.start()

    def actualizar_progreso_simple(self, nombre_carpeta, porcentaje):
        self.label_progreso.setText(f"Procesando: {nombre_carpeta}...")
        self.barra_progreso.setValue(int(porcentaje))

    def actualizar_progreso_axa(self, mensaje, porcentaje):
        self.label_progreso.setText(mensaje)
        self.barra_progreso.setValue(int(porcentaje))
        
    def proceso_finalizado_estandar(self, resultados):
        self.habilitar_botones()
        self.label_progreso.setText("Proceso finalizado. Listo para empezar de nuevo.")
        self.worker_thread.quit()
        self.worker_thread.wait()
        dialogo_resultados = ResultadosDialog(resultados, self)
        dialogo_resultados.exec()

    def proceso_movimiento_finalizado(self, resultados):
        self.habilitar_botones()
        self.label_progreso.setText("Movimiento de respuestas finalizado.")
        self.mover_worker_thread.quit()
        self.mover_worker_thread.wait()
        QMessageBox.information(
            self,
            "Resultado del Movimiento",
            f"Se movieron {len(resultados.get('movidos', []))} archivos y fallaron {len(resultados.get('errores', []))}."
        )

    def proceso_axa_finalizado(self, resultados):
        self.habilitar_botones()
        self.label_progreso.setText("Proceso de AXA Calixto finalizado.")
        self.barra_progreso.setValue(100)
        self.axa_worker_thread.quit()
        self.axa_worker_thread.wait()
        
        dialogo_resultados = ResultadosProcesamientoDialog(resultados, self)
        dialogo_resultados.exec()

    def proceso_axa_error(self, error_msg):
        self.habilitar_botones()
        self.label_progreso.setText("Error en el proceso de AXA Calixto.")
        QMessageBox.critical(self, "Error en Proceso AXA", error_msg)
        if self.axa_worker_thread:
            self.axa_worker_thread.quit()
            self.axa_worker_thread.wait()

    def proceso_previsora_finalizado(self, resultados):
        self.habilitar_botones()
        self.label_progreso.setText("Proceso de Previsora finalizado.")
        self.barra_progreso.setValue(100)
        self.previsora_worker_thread.quit()
        self.previsora_worker_thread.wait()
        
        dialogo_resultados = ResultadosProcesamientoDialog(resultados, self)
        dialogo_resultados.exec()

    def proceso_previsora_error(self, error_msg):
        self.habilitar_botones()
        self.label_progreso.setText("Error en el proceso de Previsora.")
        QMessageBox.critical(self, "Error en Proceso Previsora", error_msg)
        if self.previsora_worker_thread:
            self.previsora_worker_thread.quit()
            self.previsora_worker_thread.wait()

    def iniciar_union_facturacion(self):
        if self.es_proceso_en_ejecucion(): return

        ruta_origen = self.selector_origen.path()
        if not ruta_origen:
            QMessageBox.critical(self, "Error", "Debe seleccionar la carpeta de la cuenta de cobro con las facturas, FURIPS y anexos.")
            return

        texto_filtro = self.text_lista_facturas.toPlainText().strip()
        filtro_facturas = self._parsear_tokens_filtro(texto_filtro) if texto_filtro else []

        self.deshabilitar_botones()
        self.boton_unir_facturacion.setText("Uniendo Facturación...")

        self.facturacion_worker_thread = QThread()
        self.facturacion_worker = UnirFacturacionWorker(ruta_origen, filtro_facturas=filtro_facturas)
        self.facturacion_worker.moveToThread(self.facturacion_worker_thread)
        self.facturacion_worker.progreso_actualizado.connect(self.actualizar_progreso_axa)
        self.facturacion_worker.proceso_finalizado.connect(self.proceso_facturacion_finalizado)
        self.facturacion_worker_thread.started.connect(self.facturacion_worker.ejecutar)
        self.facturacion_worker_thread.start()

    def proceso_facturacion_finalizado(self, resultados):
        self.habilitar_botones()
        self.label_progreso.setText("Proceso de Unir Facturación finalizado.")
        self.barra_progreso.setValue(100)
        if self.facturacion_worker_thread:
            self.facturacion_worker_thread.quit()
            self.facturacion_worker_thread.wait()
        dialogo_resultados = ResultadosDialog(resultados, self)
        dialogo_resultados.setWindowTitle("Resultados de Unir Facturación")
        dialogo_resultados.exec()

    def deshabilitar_botones(self):
        self.boton_unir_axa.setEnabled(False)
        self.boton_renombrar_previsora.setEnabled(False)
        self.boton_mover_respuestas.setEnabled(False)
        self.boton_unir_facturacion.setEnabled(False)
        self.boton_procesar.setEnabled(False)

    def habilitar_botones(self):
        self.boton_unir_axa.setEnabled(True)
        self.boton_renombrar_previsora.setEnabled(True)
        self.boton_mover_respuestas.setEnabled(True)
        self.boton_unir_facturacion.setEnabled(True)
        self.boton_procesar.setEnabled(True)
        self.boton_unir_axa.setText("🔗 Unir AXA Calixto")
        self.boton_renombrar_previsora.setText("📝 Renombrar Previsora")
        self.boton_mover_respuestas.setText("📤 Mover Respuestas a Raíz")
        self.boton_unir_facturacion.setText("🧾 Unir Facturación")
        self.boton_procesar.setText("▶ Iniciar Unión de Soportes")