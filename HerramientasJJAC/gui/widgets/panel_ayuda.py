# gui/widgets/panel_ayuda.py
"""
Panel de Ayuda y Tutorial Completo del Sistema JJAC Glosas.
Proporciona una guía interactiva, tutorial paso a paso y referencia detallada
de cada botón y funcionalidad de todas las secciones del sistema.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QFrame,
    QLineEdit, QPushButton, QSizePolicy
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QIcon
import os
from recursos.utils import resource_path


class TutorialCard(QFrame):
    """Tarjeta individual de ayuda/tutorial para una herramienta."""
    def __init__(self, titulo: str, categoria: str, categoria_label: str, emoji: str, 
                 descripcion: str, controles: list, pasos: list, tips: list = None):
        super().__init__()
        self.categoria = categoria.lower()
        self.setObjectName("AyudaCard")
        
        # Construir texto para búsqueda rápida
        textos_controles = " ".join([f"{c[0]} {c[1]}" for c in controles])
        textos_pasos = " ".join(pasos)
        textos_tips = " ".join(tips) if tips else ""
        self.texto_busqueda = f"{titulo} {categoria_label} {descripcion} {textos_controles} {textos_pasos} {textos_tips}".lower()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)

        # 1. Cabecera de la tarjeta
        header_layout = QHBoxLayout()
        header_layout.setSpacing(10)

        label_titulo = QLabel(f"{emoji}  {titulo}")
        label_titulo.setStyleSheet("font-size: 13pt; font-weight: bold; color: #ffffff;")
        header_layout.addWidget(label_titulo)

        header_layout.addStretch()

        # Badge de categoría
        badge_colors = {
            "procesamiento": ("#1b4f72", "#5dade2"),
            "organizacion": ("#196f3d", "#58d68d"),
            "busqueda": ("#5b2c6f", "#bb8fce"),
            "previ": ("#784212", "#f5b041"),
            "consejos": ("#117864", "#48c9b0"),
        }
        bg_col, txt_col = badge_colors.get(self.categoria, ("#2c3e50", "#ecf0f1"))
        label_badge = QLabel(categoria_label.upper())
        label_badge.setStyleSheet(
            f"background-color: {bg_col}; color: {txt_col}; font-size: 8pt; "
            f"font-weight: bold; padding: 4px 10px; border-radius: 10px; border: 1px solid {txt_col}44;"
        )
        header_layout.addWidget(label_badge)
        layout.addLayout(header_layout)

        # Separador fino
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("background-color: #2c3e50; min-height: 1px; max-height: 1px; border: none;")
        layout.addWidget(sep)

        # 2. Descripción general
        label_desc = QLabel(descripcion)
        label_desc.setWordWrap(True)
        label_desc.setStyleSheet("color: #bdc3c7; font-size: 10pt; line-height: 140%;")
        layout.addWidget(label_desc)

        # 3. Botones y Controles clave
        if controles:
            sec_controles = QFrame()
            sec_controles.setStyleSheet("background-color: #17202a; border-radius: 6px; padding: 10px;")
            layout_c = QVBoxLayout(sec_controles)
            layout_c.setContentsMargins(10, 8, 10, 8)
            layout_c.setSpacing(6)

            lbl_c_title = QLabel("🕹️  Botones y Funciones Clave")
            lbl_c_title.setStyleSheet("font-weight: bold; color: #5dade2; font-size: 10pt; background: transparent;")
            layout_c.addWidget(lbl_c_title)

            for nombre_boton, accion in controles:
                item_layout = QHBoxLayout()
                item_layout.setSpacing(8)
                lbl_nombre = QLabel(f"• <b>{nombre_boton}</b>:")
                lbl_nombre.setStyleSheet("color: #ecf0f1; font-size: 9.5pt; background: transparent;")
                lbl_nombre.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
                
                lbl_accion = QLabel(accion)
                lbl_accion.setWordWrap(True)
                lbl_accion.setStyleSheet("color: #d5dbdb; font-size: 9.5pt; background: transparent;")
                
                item_layout.addWidget(lbl_nombre)
                item_layout.addWidget(lbl_accion, 1)
                layout_c.addLayout(item_layout)

            layout.addWidget(sec_controles)

        # 4. Tutorial Paso a Paso
        if pasos:
            sec_pasos = QFrame()
            sec_pasos.setStyleSheet("background-color: #1a252f; border-left: 3px solid #27ae60; border-radius: 4px; padding: 10px;")
            layout_p = QVBoxLayout(sec_pasos)
            layout_p.setContentsMargins(10, 8, 10, 8)
            layout_p.setSpacing(5)

            lbl_p_title = QLabel("🚀  Tutorial Paso a Paso")
            lbl_p_title.setStyleSheet("font-weight: bold; color: #2ecc71; font-size: 10pt; background: transparent;")
            layout_p.addWidget(lbl_p_title)

            for i, paso in enumerate(pasos, 1):
                lbl_paso = QLabel(f"<b>Paso {i}:</b> {paso}")
                lbl_paso.setWordWrap(True)
                lbl_paso.setStyleSheet("color: #ecf0f1; font-size: 9.5pt; background: transparent;")
                layout_p.addWidget(lbl_paso)

            layout.addWidget(sec_pasos)

        # 5. Consejos y Recomendaciones (si aplica)
        if tips:
            sec_tips = QFrame()
            sec_tips.setStyleSheet("background-color: #212f3d; border-left: 3px solid #f39c12; border-radius: 4px; padding: 10px;")
            layout_t = QVBoxLayout(sec_tips)
            layout_t.setContentsMargins(10, 8, 10, 8)
            layout_t.setSpacing(5)

            lbl_t_title = QLabel("💡  Recomendaciones y Casos Especiales")
            lbl_t_title.setStyleSheet("font-weight: bold; color: #f39c12; font-size: 10pt; background: transparent;")
            layout_t.addWidget(lbl_t_title)

            for tip in tips:
                lbl_tip = QLabel(f"⚠️ {tip}")
                lbl_tip.setWordWrap(True)
                lbl_tip.setStyleSheet("color: #f7dc6f; font-size: 9.5pt; background: transparent;")
                layout_t.addWidget(lbl_tip)

            layout.addWidget(sec_tips)

        self.setStyleSheet("""
            QFrame#AyudaCard {
                background-color: #1f2c39;
                border: 1px solid #34495e;
                border-radius: 8px;
            }
        """)


class PanelAyudaWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(14, 12, 14, 12)
        layout_principal.setSpacing(12)

        # --- 1. ENCABEZADO PRINCIPAL ---
        header_frame = QFrame()
        header_frame.setObjectName("AyudaHeaderFrame")
        header_frame.setStyleSheet("""
            QFrame#AyudaHeaderFrame {
                background-color: #1a252f;
                border: 1px solid #2c3e50;
                border-radius: 8px;
                padding: 12px;
            }
        """)
        layout_header = QHBoxLayout(header_frame)
        layout_header.setSpacing(16)

        # Logo
        png_path = resource_path("licencias.png")
        if os.path.exists(png_path):
            pixmap = QPixmap(png_path)
            if not pixmap.isNull():
                lbl_logo = QLabel()
                lbl_logo.setPixmap(pixmap.scaled(52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                lbl_logo.setAlignment(Qt.AlignCenter)
                layout_header.addWidget(lbl_logo)

        # Títulos
        info_header = QVBoxLayout()
        info_header.setSpacing(2)

        lbl_titulo = QLabel("Manual y Tutorial Completo - Herramientas JJAC Glosas")
        lbl_titulo.setStyleSheet("font-size: 15pt; font-weight: bold; color: #ffffff;")
        info_header.addWidget(lbl_titulo)

        lbl_subtitulo = QLabel("Guía interactiva de usuario: tutorial paso a paso, referencia de cada botón y recomendaciones para todos los módulos del sistema.")
        lbl_subtitulo.setStyleSheet("font-size: 9.5pt; color: #aeb6bf;")
        info_header.addWidget(lbl_subtitulo)
        layout_header.addLayout(info_header, 1)

        layout_principal.addWidget(header_frame)

        # --- 2. BARRA DE BÚSQUEDA Y FILTRO DE CATEGORÍAS ---
        filtro_container = QFrame()
        filtro_container.setStyleSheet("background-color: #17202a; border-radius: 8px; padding: 6px;")
        layout_filtros = QVBoxLayout(filtro_container)
        layout_filtros.setSpacing(8)

        # Buscador en tiempo real
        layout_busqueda = QHBoxLayout()
        self.input_busqueda = QLineEdit()
        self.input_busqueda.setPlaceholderText("🔍 Escribe para buscar cualquier herramienta, botón o término (ej: Modo Proforma, 19 reglas, R2, Mundial, CUV, Poder)...")
        self.input_busqueda.setFixedHeight(36)
        self.input_busqueda.setStyleSheet("""
            QLineEdit {
                background-color: #243342;
                border: 1px solid #34495e;
                border-radius: 6px;
                color: #ffffff;
                padding: 0 12px;
                font-size: 10pt;
            }
            QLineEdit:focus {
                border: 1px solid #3498db;
            }
        """)
        self.input_busqueda.textChanged.connect(self._filtrar_tarjetas)
        layout_busqueda.addWidget(self.input_busqueda)

        self.btn_limpiar = QPushButton("Limpiar")
        self.btn_limpiar.setFixedHeight(36)
        self.btn_limpiar.setStyleSheet("""
            QPushButton {
                background-color: #2c3e50;
                color: #ecf0f1;
                border-radius: 6px;
                padding: 0 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #34495e;
            }
        """)
        self.btn_limpiar.clicked.connect(self._limpiar_busqueda)
        layout_busqueda.addWidget(self.btn_limpiar)
        layout_filtros.addLayout(layout_busqueda)

        # Botones de categoría (Chips)
        self.categoria_activa = "todos"
        self.botones_categorias = {}
        layout_chips = QHBoxLayout()
        layout_chips.setSpacing(6)

        categorias = [
            ("todos", "📌 Todos"),
            ("procesamiento", "📑 Procesamiento"),
            ("organizacion", "📁 Organización"),
            ("busqueda", "🔎 Búsqueda"),
            ("previ", "🛡️ Previsora"),
            ("consejos", "💡 Consejos Clave"),
        ]

        for cat_id, cat_texto in categorias:
            btn = QPushButton(cat_texto)
            btn.setCheckable(True)
            btn.setFixedHeight(30)
            btn.setCursor(Qt.PointingHandCursor)
            if cat_id == "todos":
                btn.setChecked(True)
            btn.clicked.connect(lambda checked, c=cat_id: self._seleccionar_categoria(c))
            self.botones_categorias[cat_id] = btn
            layout_chips.addWidget(btn)

        layout_chips.addStretch()
        layout_filtros.addLayout(layout_chips)
        self._actualizar_estilo_chips()

        layout_principal.addWidget(filtro_container)

        # Contador de resultados
        self.label_contador = QLabel("Mostrando todas las herramientas")
        self.label_contador.setStyleSheet("color: #7f8c8d; font-size: 9pt; padding-left: 4px;")
        layout_principal.addWidget(self.label_contador)

        # --- 3. ÁREA DE SCROLL CON TODAS LAS TARJETAS ---
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setObjectName("AyudaScrollArea")
        scroll_area.setStyleSheet("QScrollArea#AyudaScrollArea { border: none; background: transparent; }")
        layout_principal.addWidget(scroll_area, 1)

        self.container_cards = QWidget()
        self.container_cards.setObjectName("TabContentWidget")
        scroll_area.setWidget(self.container_cards)

        self.layout_cards = QVBoxLayout(self.container_cards)
        self.layout_cards.setSpacing(14)
        self.layout_cards.setContentsMargins(0, 4, 6, 12)

        self.tarjetas = []
        self._cargar_todas_las_tarjetas()

    def _cargar_todas_las_tarjetas(self):
        """Genera e inserta todas las tarjetas de tutorial y referencia."""

        # =========================================================================
        # CATEGORÍA: PROCESAMIENTO
        # =========================================================================

        # 1. Unir Soportes
        self.tarjetas.append(TutorialCard(
            titulo="Unir Soportes",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="📑",
            descripcion="Herramienta central de fusión de documentos. Permite consolidar la factura electrónica, sus soportes clínicos y administrativos en un solo archivo PDF unificado listo para radicar.",
            controles=[
                ("Seleccionar Carpeta", "Abre el explorador para elegir la carpeta raíz de la cuenta de cobro que contiene las subcarpetas con las facturas."),
                ("Modo Aseguradoras", "Fusión estándar para EPS y aseguradoras privadas. Integra todos los PDFs de soportes y la factura."),
                ("Modo ADRES", "Estructuración especializada que cumple con la secuencia de folios y requisitos obligatorios de ADRES."),
                ("Modo Proforma (Recurso)", "Activa la unión para trámites de recurso de reposición ADRES. Solicita un archivo 'Poder.pdf' (general para toda la cuenta) y genera el paquete en estricto orden: 1. Proforma/Recurso, 2. Poder general, 3. Respuesta de la glosa, 4. Soportes clínicos/Epicrisis."),
                ("Filtro de Facturas", "Cuadro de texto donde puedes escribir o pegar una lista de facturas específicas (una por línea). Al usarlo, sólo se procesarán las facturas listadas, evitando tener que unir toda la cuenta si solo requieres unas cuantas."),
                ("Botón 'Unir AXA Calixto'", "Automatización con algoritmo especializado de unión y renombrado adaptado a la plataforma de AXA Colpatria / Calixto."),
                ("Botón 'Renombrar Previsora'", "Estandariza los nombres de archivos de la carpeta según el formato requerido por Seguros La Previsora."),
                ("Iniciar Proceso", "Comienza la ejecución de la unión en segundo plano sin congelar la aplicación."),
                ("Detener", "Cancela de forma limpia y segura el proceso en curso sin dañar archivos ya generados.")
            ],
            pasos=[
                "Haz clic en 'Seleccionar Carpeta' y elige la carpeta de la cuenta de cobro.",
                "Selecciona la pestaña correspondiente ('Aseguradoras' o 'ADRES').",
                "Si estás radicando un recurso ADRES, activa la casilla 'Modo Proforma' y haz clic en 'Seleccionar Poder' para cargar el archivo 'Poder.pdf'.",
                "Si deseas unir únicamente un subconjunto de facturas, pégalas en el cuadro 'Filtro de facturas'.",
                "Pulsa 'Iniciar Proceso' y supervisa el registro de eventos en el panel de resultados."
            ],
            tips=[
                "Cierra cualquier archivo PDF o lector (Acrobat, Chrome) antes de iniciar, de lo contrario Windows bloqueará los archivos y generará error de acceso denegado.",
                "En el Modo Proforma, asegúrate de que el archivo Poder esté en formato PDF válido y sea legible."
            ]
        ))

        # 2. Revisor de Facturas
        self.tarjetas.append(TutorialCard(
            titulo="Revisor de Facturas (Auditor)",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="🔍",
            descripcion="Auditoría automática de cuentas de cobro previa a la radicación. Valida correspondencia entre factura electrónica XML, representación gráfica PDF, montos y existencia de soportes obligatorios.",
            controles=[
                ("Seleccionar Carpeta", "Carga el directorio de la cuenta de cobro a inspeccionar."),
                ("Auditar Cuentas", "Examina recursivamente todas las subcarpetas, validando que cada factura tenga su XML legal y soportes."),
                ("Exportar a Excel", "Descarga una hoja de cálculo con el consolidado financiero y el semáforo de inconsistencias detectadas."),
                ("Filtros de Estado", "Permite visualizar solo facturas con error (incompletas) o facturas conformes.")
            ],
            pasos=[
                "Selecciona la carpeta de la cuenta de cobro que vas a auditar.",
                "Haz clic en 'Auditar Cuentas' y espera a que la tabla se complete.",
                "Revisa las filas marcadas en color de advertencia para identificar facturas sin XML o sin soportes.",
                "Corrige los archivos faltantes antes de radicar ante la entidad para garantizar tasa cero de devoluciones."
            ],
            tips=[
                "Revisa que los archivos XML correspondan efectivamente al estatus AttachedDocument emitido por la DIAN."
            ]
        ))

        # 3. Renombrar Archivos
        self.tarjetas.append(TutorialCard(
            titulo="Renombrar Archivos",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="🏷️",
            descripcion="Suite completa para normalización y renombrado masivo de archivos de facturación, respuestas a glosas, formatos escolares, integración interoperable y clasificación de cartas glosa.",
            controles=[
                ("Botón 'ACTIVA'", "Renombra archivos aplicando la nomenclatura estándar para la entidad Activa / Escolar."),
                ("Botón 'Devolución'", "Aplica el prefijo y formato reglamentario a cartas y documentos de devolución."),
                ("Botón 'Glosa'", "Renombra documentos de respuesta u objeción de glosa de forma uniforme."),
                ("Botón 'SURA-ARL'", "Estandariza los nombres de archivo según los requerimientos de la plataforma SURA ARL."),
                ("Botones 'JSON' y 'JSON Cascada'", "Renombra lotes de archivos JSON de interoperabilidad y organiza en subcarpetas."),
                ("Botón 'Solo Cascada JSON'", "Formatea en cascada (indent=4) todos los archivos JSON de la carpeta seleccionada y sus subcarpetas, sin cambiarles el nombre ni moverlos a otras carpetas."),
                ("Botón 'Validar Modo Mundial'", "Inspección inteligente de cartas glosa de Seguros Mundial: distingue método nuevo (radicación 037 ej: CMVIQ037...) vs método antiguo (034 ej: RIQ034...), clasifica automáticamente si la glosa es Parcial, Total o Devolución, separa las cartas en carpetas independientes y genera un reporte Excel detallado."),
                ("Botón 'CUV NotaAjuste'", "Abre y edita archivos de interoperabilidad '-cuv.json', localizando la etiqueta 'modulo' y cambiando su contenido a 'NotaAjuste'.")
            ],
            pasos=[
                "Selecciona la carpeta que contiene los archivos o cartas a procesar.",
                "Elige la opción requerida según la entidad o tipo de archivo (ej: 'Validar Modo Mundial' o 'CUV NotaAjuste').",
                "Espera el mensaje de confirmación que indicará la cantidad de archivos modificados o clasificados.",
                "En el caso de 'Modo Mundial', revisa las carpetas creadas ('NUEVO_METODO_037', 'ANTIGUO_METODO_034') y abre el archivo Excel generado."
            ],
            tips=[
                "En 'Validar Modo Mundial', el sistema analiza las tablas de valores de la carta glosa para diferenciar exactamente glosas parciales de totales y causales de devolución.",
                "La opción 'CUV NotaAjuste' solo modifica los archivos terminados en '-cuv.json' preservando intacta la sintaxis JSON."
            ]
        ))

        # 4. Automatizador Radicación
        self.tarjetas.append(TutorialCard(
            titulo="Automatizador Radicación",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="⚡",
            descripcion="Módulo de automatización de tareas secuenciales repetitivas para la preparación integral de lotes masivos de radicación digital.",
            controles=[
                ("Cargar Lote", "Importa el listado o directorio de cuentas preparadas para procesar."),
                ("Iniciar Automatización", "Ejecuta secuencialmente la validación, renombrado y ordenamiento de paquetes de radicación.")
            ],
            pasos=[
                "Verifica que la cuenta de cobro haya sido previamente auditada.",
                "Selecciona la carpeta y ejecuta el proceso para generar la estructura lista para carga web."
            ]
        ))

        # 5. Furips ADRES
        self.tarjetas.append(TutorialCard(
            titulo="Furips ADRES",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="📄",
            descripcion="Validación, extracción y estandarización de formularios FURIPS 1 y FURIPS 2 para reclamaciones de accidentes de tránsito (SOAT / Eventos Catastróficos) ante ADRES.",
            controles=[
                ("Seleccionar Carpeta", "Directorio donde residen los formularios FURIPS en PDF."),
                ("Procesar Formularios", "Valida que los campos obligatorios (datos de la víctima, vehículo, aseguradora, código de habilitación y firma médica) cumplan la normativa.")
            ],
            pasos=[
                "Carga la carpeta de la cuenta de cobro SOAT / ADRES.",
                "Ejecuta el procesamiento para validar que cada reclamación cuente con su formulario debidamente diligenciado."
            ]
        ))

        # 6. Epicrisis ADRES
        self.tarjetas.append(TutorialCard(
            titulo="Epicrisis ADRES",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="🏥",
            descripcion="Organización, validación y verificación de folios de epicrisis médicas para sustentar facturas radicadas ante ADRES.",
            controles=[
                ("Procesar Epicrisis", "Identifica folios clínicos, diagnósticos de ingreso y egreso, y asegura la legibilidad de la firma médica.")
            ],
            pasos=[
                "Selecciona el directorio con las historias clínicas o epicrisis.",
                "Inicia el proceso para normalizar y estructurar los folios en el orden exigido por ADRES."
            ]
        ))

        # 7. Glosas Salud Total
        self.tarjetas.append(TutorialCard(
            titulo="Glosas Salud Total (Generación RTAGLOSA 19 Reglas)",
            categoria="procesamiento",
            categoria_label="Procesamiento",
            emoji="📊",
            descripcion="Módulo integral para respuesta técnica de glosas ante Salud Total EPS. Ofrece tres modalidades de trabajo: corrección de archivos existentes, conversión desde hojas de cálculo y la generación inteligente basada en las 19 reglas oficiales.",
            controles=[
                ("Pestaña 1: Ajustar TXT", "Corrige archivos planos TXT existentes: normaliza separadores de tubería '|', remueve saltos de línea dentro de observaciones y limpia caracteres ilegales."),
                ("Pestaña 2: CSV -> TXT", "Convierte tablas de conciliación en formato CSV al formato plano de longitud y campos estructurados requerido por Salud Total."),
                ("Pestaña 3: Generación Inteligente (19 Reglas)", "Procesador maestro que aplica estrictamente el manual técnico de Salud Total:\n"
                 "• Regla 1: Nombre de archivo oficial 'RTAGLOSA_[NIT]_[FECHA].txt'.\n"
                 "• Regla 2: Delimitador tubería '|' estricto sin espacios residuales.\n"
                 "• Reglas 3-5: NIT con dígito de verificación, código de radicación único y factura normalizada.\n"
                 "• Reglas 6-10: Validación de códigos de glosa según catálogo oficial del Ministerio de Salud.\n"
                 "• Reglas 11-14: Ecuación matemática exacta: Valor Aceptado + Valor Objetado = Valor Glosado.\n"
                 "• Reglas 15-19: Sanitización de argumentos técnicos (sin saltos de línea, comillas ni caracteres prohibidos)."),
                ("Generar RTAGLOSA", "Ejecuta las validaciones de las 19 reglas y exporta el archivo plano listo para cargar a la plataforma de Salud Total.")
            ],
            pasos=[
                "Selecciona la pestaña según la tarea ('Ajustar TXT', 'CSV -> TXT' o 'Generación Inteligente').",
                "Carga el archivo origen (hoja de cálculo de respuestas o TXT previo).",
                "Haz clic en 'Generar RTAGLOSA' (o 'Ajustar').",
                "Revisa el visor de resultados: si hay errores matemáticos o códigos de glosa no reconocidos, el sistema te indicará la línea exacta para corregir."
            ],
            tips=[
                "En la Pestaña 3, si la suma de Valor Aceptado y Valor Objetado no coincide con el total de la glosa, el sistema alerta de inmediato para prevenir rechazo en el portal de la EPS."
            ]
        ))

        # =========================================================================
        # CATEGORÍA: ORGANIZACIÓN
        # =========================================================================

        # 8. Mover Carpetas
        self.tarjetas.append(TutorialCard(
            titulo="Mover Carpetas",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="📁",
            descripcion="Reubicación y distribución masiva de subcarpetas completas de facturas hacia directorios destino organizados por cuenta o período.",
            controles=[
                ("Carpeta Origen", "Directorio donde se encuentran las subcarpetas a reubicar."),
                ("Carpeta Destino", "Directorio donde se consolidarán las subcarpetas."),
                ("Iniciar Traslado", "Mueve de forma segura las subcarpetas verificando que no existan colisiones de nombres.")
            ],
            pasos=[
                "Selecciona origen y destino.",
                "Presiona 'Iniciar Traslado' y espera la confirmación."
            ]
        ))

        # 9. Mover Archivos
        self.tarjetas.append(TutorialCard(
            titulo="Mover Archivos",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="📄",
            descripcion="Distribución automática de archivos individuales (PDFs, XMLs, imágenes) hacia sus carpetas correspondientes según el número de factura presente en su nombre.",
            controles=[
                ("Carpeta con Archivos Sueltos", "Ruta donde están los documentos pendientes de archivar."),
                ("Carpeta Raíz de Facturas", "Ruta donde residen las subcarpetas de cada factura."),
                ("Distribuir Archivos", "Asocia cada archivo a su carpeta por prefijo numérico y lo traslada.")
            ],
            pasos=[
                "Indica la carpeta de archivos sueltos y la carpeta destino con subcarpetas.",
                "Haz clic en 'Distribuir Archivos'."
            ]
        ))

        # 10. Duplicar Archivo
        self.tarjetas.append(TutorialCard(
            titulo="Duplicar Archivo",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="📑",
            descripcion="Replica un documento maestro (como poder general, personería jurídica, certificación bancaria o carta de presentación) dentro de todas las subcarpetas de una cuenta en un solo paso.",
            controles=[
                ("Archivo Maestro", "Selecciona el archivo que deseas duplicar (ej: Poder.pdf)."),
                ("Carpeta Contenedora", "Selecciona la cuenta de cobro donde están todas las subcarpetas de facturas."),
                ("Duplicar en Todas", "Copia el archivo en cada una de las subcarpetas.")
            ],
            pasos=[
                "Selecciona el archivo maestro a replicar.",
                "Selecciona la carpeta raíz de las facturas.",
                "Haz clic en 'Duplicar en Todas'."
            ]
        ))

        # 11. Mover Respuestas
        self.tarjetas.append(TutorialCard(
            titulo="Mover Respuestas",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="📬",
            descripcion="Identifica cartas y soportes de respuesta a glosas y los ubica directamente dentro de la carpeta correspondiente a cada factura auditada.",
            controles=[
                ("Ruta de Respuestas", "Carpeta donde se almacenaron las respuestas generadas."),
                ("Ruta de Cuentas", "Carpeta que contiene las subcarpetas de facturas."),
                ("Mover Respuestas", "Empareja por número de factura y traslada los archivos.")
            ],
            pasos=[
                "Indica ambas rutas y pulsa 'Mover Respuestas'."
            ]
        ))

        # 12. Mover Respuestas ADRES
        self.tarjetas.append(TutorialCard(
            titulo="Mover Respuestas ADRES",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="🏛️",
            descripcion="Clasificación especializada de respuestas y objeciones de glosa de reclamaciones radicadas ante ADRES, respetando su formato de código de radicación de 24 caracteres.",
            controles=[
                ("Mover Respuestas ADRES", "Procesa la jerarquía de subcarpetas emparejando por radicado único ADRES.")
            ],
            pasos=[
                "Selecciona las rutas de respuestas y carpetas ADRES y ejecuta el clasificador."
            ]
        ))

        # 13. Mover XMLs
        self.tarjetas.append(TutorialCard(
            titulo="Mover XMLs",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="📋",
            descripcion="Localiza y distribuye masivamente los archivos de Factura Electrónica XML (AttachedDocument e Invoice) hacia sus carpetas correspondientes.",
            controles=[
                ("Mover XMLs", "Lee los identificadores internos de cada archivo XML y lo coloca en la carpeta de la factura correspondiente.")
            ],
            pasos=[
                "Selecciona la carpeta con los XMLs y la carpeta de facturas, luego inicia el movimiento."
            ]
        ))

        # 14. Reorganizar Sedes
        self.tarjetas.append(TutorialCard(
            titulo="Reorganizar Sedes",
            categoria="organizacion",
            categoria_label="Organización",
            emoji="🏢",
            descripcion="Divide una cuenta de cobro global en carpetas independientes clasificadas por cada sede hospitalaria de la institución (Sede Principal, Norte, etc.).",
            controles=[
                ("Reorganizar por Sede", "Clasifica según el prefijo de factura o código de habilitación de sede.")
            ],
            pasos=[
                "Carga la cuenta de cobro y selecciona la regla de división por sede."
            ]
        ))

        # =========================================================================
        # CATEGORÍA: BÚSQUEDA
        # =========================================================================

        # 15. Traer Soportes ADRES
        self.tarjetas.append(TutorialCard(
            titulo="Traer Soportes ADRES",
            categoria="busqueda",
            categoria_label="Búsqueda",
            emoji="📥",
            descripcion="Recupera de manera automatizada soportes históricos de reclamaciones radicadas ante ADRES a partir de un listado de radicados o facturas.",
            controles=[
                ("Iniciar Búsqueda", "Rastrea en los repositorios históricos de ADRES y copia los soportes al directorio local.")
            ],
            pasos=[
                "Pega los números de radicación o facturas, elige destino y pulsa 'Iniciar Búsqueda'."
            ]
        ))

        # 16. Buscar Soportes NU (Facturas Nuevas)
        self.tarjetas.append(TutorialCard(
            titulo="Buscar Soportes NU (Facturas Nuevas)",
            categoria="busqueda",
            categoria_label="Búsqueda",
            emoji="🔎",
            descripcion="Búsqueda avanzada de soportes para facturas nuevas en repositorios de red (CUENTAS DE COBRO). Cuenta con integración a base de datos GEMA para inferir automáticamente año, mes y cuenta.",
            controles=[
                ("Editor de Facturas", "Pega las facturas con prefijo (ej: fecr361182, coex12345)."),
                ("Casilla 'Solo Factura'", "Busca exclusivamente por el código de la factura sin inferir cuenta."),
                ("Casilla 'Buscar por Cuenta'", "Permite ingresar pares de fecha y número de cuenta de cobro."),
                ("Casilla 'Unir Cuentas'", "Permite ingresar factura y cuenta de cobro tabuladas."),
                ("Barra de Progreso", "Indica el avance porcentual y el estado exacto de la búsqueda."),
                ("Iniciar Búsqueda y Copia", "Comienza a escanear los directorios y copia los soportes encontrados a la carpeta destino."),
                ("Detener", "Cancela la búsqueda en curso en cualquier momento.")
            ],
            pasos=[
                "Pega la lista de facturas en el editor de texto.",
                "Selecciona la carpeta raíz de búsqueda (ej: W:\\CUENTAS DE COBRO) y la carpeta de destino.",
                "Activa las opciones opcionales si aplica ('Solo Factura', 'Buscar Cuenta' o 'Unir Cuentas').",
                "Haz clic en 'Iniciar Búsqueda y Copia' y sigue la barra de progreso."
            ],
            tips=[
                "Si la ruta de red responde lento, la barra de progreso te mantendrá informado sobre qué factura se está procesando actualmente."
            ]
        ))

        # 17. Buscar Soportes R2 (Facturas Ratificadas)
        self.tarjetas.append(TutorialCard(
            titulo="Buscar Soportes R2 (Facturas Ratificadas - Multihilo)",
            categoria="busqueda",
            categoria_label="Búsqueda",
            emoji="🎯",
            descripcion="Motor de búsqueda de ultra-alta velocidad para facturas ratificadas o de segunda vuelta. Equipado con arquitectura multihilo (hasta 16 hilos simultáneos) y detección inteligente de carpetas previas y carpetas con sufijos (ej: '234567 NA').",
            controles=[
                ("Editor de Facturas", "Permite ingresar o pegar facturas separadas por saltos de línea, comas o tabuladores."),
                ("Barra de Progreso", "Muestra el porcentaje en tiempo real y la fase del escaneo concurrente."),
                ("Iniciar Búsqueda y Copia", "Inicia los 16 trabajadores en paralelo para escanear y transferir soportes a máxima velocidad."),
                ("Detener", "Detiene los hilos de búsqueda de forma controlada.")
            ],
            pasos=[
                "Pega la lista de facturas ratificadas en el cuadro de texto.",
                "Selecciona el directorio histórico de búsqueda y el directorio de destino.",
                "Pulsa 'Iniciar Búsqueda y Copia'.",
                "El sistema reportará en verde las facturas encontradas y en amarillo/rojo las pendientes."
            ],
            tips=[
                "Gracias a su algoritmo inteligente, detecta automáticamente carpetas renombradas como 'XXXXXX NA' y carpetas de radicaciones anteriores."
            ]
        ))

        # 18. Buscar Soportes CONCI
        self.tarjetas.append(TutorialCard(
            titulo="Buscar Soportes CONCI",
            categoria="busqueda",
            categoria_label="Búsqueda",
            emoji="⚖️",
            descripcion="Búsqueda especializada de expedientes y soportes clínicos y jurídicos para mesas de conciliación de cartera y glosas con aseguradoras.",
            controles=[
                ("Iniciar Búsqueda CONCI", "Localiza actas, respuestas previas y soportes clínicos para conciliación.")
            ],
            pasos=[
                "Ingresa el listado de facturas en conciliación, selecciona destino y ejecuta la búsqueda."
            ]
        ))

        # 19. Buscar Carpetas ADRES
        self.tarjetas.append(TutorialCard(
            titulo="Buscar Carpetas ADRES",
            categoria="busqueda",
            categoria_label="Búsqueda",
            emoji="📂",
            descripcion="Localiza rápidamente carpetas de radicación previas ante ADRES para cotejar estados de cuenta y respuestas de glosa emitidas por la entidad.",
            controles=[
                ("Buscar Carpetas", "Rastrea coincidencias exactas y parciales de números de radicación.")
            ],
            pasos=[
                "Escribe el radicado o número de cuenta y presiona 'Buscar Carpetas'."
            ]
        ))

        # =========================================================================
        # CATEGORÍA: PREVISORA
        # =========================================================================

        # 20. Funcionalidades Previ
        self.tarjetas.append(TutorialCard(
            titulo="Funcionalidades Previ",
            categoria="previ",
            categoria_label="Previsora",
            emoji="🛡️",
            descripcion="Módulo especializado con herramientas a la medida para la gestión operativa, radicación y conciliación de glosas ante Seguros La Previsora.",
            controles=[
                ("Cuentas Aceptadas", "Clasifica y procesa las cuentas con objeción aceptada según el formato de la aseguradora."),
                ("Unificación Previ", "Genera el consolidado de soportes y cartas con la estructura y nomenclatura requerida por La Previsora."),
                ("Reportes de Conciliación", "Genera informes tabulares listos para reuniones de cartera.")
            ],
            pasos=[
                "Selecciona la operación requerida dentro del panel de Previsora.",
                "Carga la cuenta de cobro correspondiente y ejecuta el procesamiento."
            ]
        ))

        # =========================================================================
        # CATEGORÍA: CONSEJOS CLAVE
        # =========================================================================

        # 21. Recomendaciones y Buenas Prácticas
        self.tarjetas.append(TutorialCard(
            titulo="Buenas Prácticas y Prevención de Errores",
            categoria="consejos",
            categoria_label="Consejos Clave",
            emoji="💡",
            descripcion="Guía esencial para garantizar el óptimo rendimiento del sistema, evitar bloqueos de archivos en red y prevenir rechazos en la radicación ante aseguradoras y ADRES.",
            controles=[
                ("Archivos Bloqueados", "Windows impide mover, unir o renombrar archivos que estén abiertos en Adobe Acrobat, Foxit Reader, Excel o navegadores web. Ciérralos siempre antes de iniciar cualquier proceso."),
                ("Unidades de Red (W:\\ y X:\\)", "Al trabajar sobre unidades de red compartidas, asegúrate de tener una conexión estable por cable de red o VPN activa para evitar desconexiones a mitad de un proceso."),
                ("Caracteres Prohibidos", "Evita el uso de símbolos como '#', '%', '&', tildes o comillas dobles en nombres de carpetas y archivos, ya que provocan fallos de sintaxis en los portales de radicación."),
                ("Cancelación Segura", "Si necesitas parar un proceso, utiliza siempre el botón 'Detener' y espera unos segundos a que la aplicación confirme la detención en lugar de forzar el cierre del programa."),
                ("Respaldos Preventivos", "Antes de operaciones masivas de renombrado o reorganización, mantén una copia de seguridad o verifica que la carpeta de origen no sobreescriba información crítica.")
            ],
            pasos=[
                "Verifica tu conexión a las unidades de red institucionales.",
                "Comprueba que no tengas documentos abiertos en visor de PDF.",
                "Selecciona la herramienta adecuada y verifica siempre los mensajes en el registro de resultados al finalizar."
            ]
        ))

        # Insertar todas las tarjetas al layout
        for tarjeta in self.tarjetas:
            self.layout_cards.addWidget(tarjeta)

    def _seleccionar_categoria(self, categoria_id: str):
        """Maneja la selección de una categoría desde los botones tipo chip."""
        self.categoria_activa = categoria_id
        for cat_id, btn in self.botones_categorias.items():
            btn.setChecked(cat_id == categoria_id)
        self._actualizar_estilo_chips()
        self._filtrar_tarjetas()

    def _actualizar_estilo_chips(self):
        """Aplica estilos visuales a los chips según si están seleccionados o no."""
        for cat_id, btn in self.botones_categorias.items():
            if btn.isChecked():
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: #2980b9;
                        color: #ffffff;
                        font-weight: bold;
                        border-radius: 15px;
                        padding: 0 14px;
                        border: 1px solid #3498db;
                    }
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: #1f2c39;
                        color: #aeb6bf;
                        font-weight: normal;
                        border-radius: 15px;
                        padding: 0 14px;
                        border: 1px solid #34495e;
                    }
                    QPushButton:hover {
                        background-color: #2c3e50;
                        color: #ecf0f1;
                    }
                """)

    def _limpiar_busqueda(self):
        """Limpia el campo de búsqueda de texto."""
        self.input_busqueda.clear()
        self._seleccionar_categoria("todos")

    def _filtrar_tarjetas(self):
        """Filtra las tarjetas en pantalla según la categoría y el texto buscado."""
        texto = self.input_busqueda.text().strip().lower()
        visibles = 0

        for tarjeta in self.tarjetas:
            coincide_cat = (self.categoria_activa == "todos" or tarjeta.categoria == self.categoria_activa)
            coincide_txt = (not texto or texto in tarjeta.texto_busqueda)
            es_visible = coincide_cat and coincide_txt
            tarjeta.setVisible(es_visible)
            if es_visible:
                visibles += 1

        if texto:
            self.label_contador.setText(f"Encontradas {visibles} herramientas para la búsqueda '{texto}'")
        elif self.categoria_activa != "todos":
            self.label_contador.setText(f"Mostrando {visibles} herramientas en la categoría seleccionada")
        else:
            self.label_contador.setText(f"Mostrando todas las {visibles} herramientas del sistema")
