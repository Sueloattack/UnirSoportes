import os
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QPushButton, QStackedWidget, QLabel, 
                               QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator, QAbstractItemView)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap

from recursos.utils import resource_path

# --- Imports estáticos para PyInstaller ---
from gui.widgets.unir_soportes import UnirSoportesWidget
from gui.widgets.auditor_cuentas_cobro import AuditorCuentasCobroWidget
from gui.widgets.renombrador import RenombradorWidget
from gui.widgets.movedor_carpetas import MovedorCarpetasWidget
from gui.widgets.mover_archivos import MoverArchivosWidget
from gui.widgets.organizador_respuestas import OrganizadorRespuestasWidget
from gui.widgets.organizador_respuestas_adres import OrganizadorRespuestasAdresWidget
from gui.widgets.organizador_xml import OrganizadorXMLWidget
from gui.widgets.reorganizador_sedes import ReorganizadorSedesWidget
from gui.widgets.traer_soportes_adres import TraerSoportesAdresWidget
from gui.widgets.buscador_soportes_nuevos import BuscadorSoportesNuevosWidget
from gui.widgets.buscador_soportes_ratificados import BuscadorSoportesRatificadosWidget
from gui.widgets.buscador_carpetas_ratificadas import BuscadorCarpetasRatificadasWidget
from gui.widgets.buscador_soportes_conci import BuscadorSoportesConciWidget
from gui.widgets.panel_ayuda import PanelAyudaWidget
from gui.widgets.automatizador_radicacion import AutomatizadorRadicacionWidget
from gui.widgets.furips_adres import FuripsAdresWidget
from gui.widgets.epicrisis_adres import EpicrisisAdresWidget
from gui.widgets.respuesta_glosas_salud_total import RespuestaGlosasSaludTotalWidget
from gui.widgets.funcionalidades_previ import FuncionalidadesPreviWidget
from gui.widgets.duplicador_archivos import DuplicadorArchivosWidget
from gui.widgets.proformas_dp import ProformasDPWidget


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Comandos para carpetiar glosas - Herramientas JJAC")
        self.setGeometry(80, 80, 1260, 750)
        
        # Ícono oficial de la ventana principal
        icon_path = resource_path("licencias.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.sidebar_collapsed = False  # Iniciar expandido por defecto para mejor experiencia
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Contenedor del Sidebar
        self.sidebar_container = QWidget()
        self.sidebar_container.setObjectName("Sidebar")
        sidebar_layout = QVBoxLayout(self.sidebar_container)
        sidebar_layout.setContentsMargins(3, 8, 3, 8)
        sidebar_layout.setSpacing(6)
        main_layout.addWidget(self.sidebar_container)
        
        self.SIDEBAR_WIDTH_COLLAPSED = 74
        self.SIDEBAR_WIDTH_EXPANDED = 265
        
        # --- ENCABEZADOS DEL SIDEBAR (EXPANDIDO Y COLAPSADO) ---
        logo_png = resource_path("licencias.png")
        pix_logo = QPixmap(logo_png).scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation) if os.path.exists(logo_png) else None
        icon_justify = resource_path("align-justify.svg")
        icon_chevron = resource_path("chevrons-right.svg")

        # 1. Encabezado Expandido
        self.header_expanded = QWidget()
        layout_exp = QHBoxLayout(self.header_expanded)
        layout_exp.setContentsMargins(2, 2, 2, 4)
        layout_exp.setSpacing(8)

        self.label_logo_exp = QLabel()
        self.label_logo_exp.setFixedSize(36, 36)
        self.label_logo_exp.setAlignment(Qt.AlignCenter)
        if pix_logo:
            self.label_logo_exp.setPixmap(pix_logo)
        else:
            self.label_logo_exp.setText("⚡")
            self.label_logo_exp.setStyleSheet("font-size: 14pt;")
        layout_exp.addWidget(self.label_logo_exp)

        self.widget_titulos = QWidget()
        layout_titulos = QVBoxLayout(self.widget_titulos)
        layout_titulos.setContentsMargins(0, 0, 0, 0)
        layout_titulos.setSpacing(1)

        self.label_app_titulo = QLabel("JJAC Glosas")
        self.label_app_titulo.setStyleSheet("font-weight: bold; font-size: 11pt; color: #ffffff;")
        self.label_app_subtitulo = QLabel("Herramientas Radicación")
        self.label_app_subtitulo.setStyleSheet("font-size: 8pt; color: #85929e;")
        layout_titulos.addWidget(self.label_app_titulo)
        layout_titulos.addWidget(self.label_app_subtitulo)
        layout_exp.addWidget(self.widget_titulos)
        layout_exp.addStretch()

        self.toggle_button_exp = QPushButton()
        self.toggle_button_exp.setObjectName("ToggleButton")
        self.toggle_button_exp.setFixedSize(QSize(34, 34))
        self.toggle_button_exp.setCursor(Qt.PointingHandCursor)
        self.toggle_button_exp.setToolTip("Contraer menú lateral")
        if os.path.exists(icon_justify):
            self.toggle_button_exp.setIcon(QIcon(icon_justify))
            self.toggle_button_exp.setIconSize(QSize(18, 18))
        else:
            self.toggle_button_exp.setText("☰")
        self.toggle_button_exp.clicked.connect(self.toggle_sidebar)
        layout_exp.addWidget(self.toggle_button_exp)

        # 2. Encabezado Colapsado
        self.header_collapsed = QWidget()
        layout_col = QVBoxLayout(self.header_collapsed)
        layout_col.setContentsMargins(0, 2, 0, 4)
        layout_col.setSpacing(6)
        layout_col.setAlignment(Qt.AlignCenter)

        self.label_logo_col = QLabel()
        self.label_logo_col.setFixedSize(36, 36)
        self.label_logo_col.setAlignment(Qt.AlignCenter)
        self.label_logo_col.setToolTip("JJAC Glosas - Expandir menú")
        self.label_logo_col.setCursor(Qt.PointingHandCursor)
        if pix_logo:
            self.label_logo_col.setPixmap(pix_logo)
        else:
            self.label_logo_col.setText("⚡")
            self.label_logo_col.setStyleSheet("font-size: 14pt;")
        layout_col.addWidget(self.label_logo_col, 0, Qt.AlignCenter)

        self.toggle_button_col = QPushButton()
        self.toggle_button_col.setObjectName("ToggleButton")
        self.toggle_button_col.setFixedSize(QSize(36, 28))
        self.toggle_button_col.setCursor(Qt.PointingHandCursor)
        self.toggle_button_col.setToolTip("Expandir menú lateral")
        if os.path.exists(icon_chevron):
            self.toggle_button_col.setIcon(QIcon(icon_chevron))
            self.toggle_button_col.setIconSize(QSize(16, 16))
        else:
            self.toggle_button_col.setText("❯")
        self.toggle_button_col.clicked.connect(self.toggle_sidebar)
        layout_col.addWidget(self.toggle_button_col, 0, Qt.AlignCenter)
        self.header_collapsed.setVisible(False)

        sidebar_layout.addWidget(self.header_expanded)
        sidebar_layout.addWidget(self.header_collapsed)

        # Árbol lateral de navegación
        self.sidebar_tree = QTreeWidget()
        self.sidebar_tree.setObjectName("SidebarTree")
        self.sidebar_tree.setIndentation(0)
        self.sidebar_tree.setRootIsDecorated(False)
        self.sidebar_tree.setHeaderHidden(True)
        self.sidebar_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sidebar_tree.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.sidebar_tree.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.sidebar_tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.sidebar_tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        sidebar_layout.addWidget(self.sidebar_tree)

        # Contenido principal
        self.stacked_widget = QStackedWidget()
        main_layout.addWidget(self.stacked_widget)
        
        self.item_to_widget_map = {}
        self.full_text_map = {}

        self.poblar_menu()

        self.sidebar_tree.currentItemChanged.connect(self.on_menu_item_changed)
        self.sidebar_tree.expandAll()
        
        # Seleccionar el primer ítem por defecto
        for i in range(self.sidebar_tree.topLevelItemCount()):
            top = self.sidebar_tree.topLevelItem(i)
            if top.childCount() > 0:
                self.sidebar_tree.setCurrentItem(top.child(0))
                break
        
        self.update_sidebar_state()

    def poblar_menu(self):
        # 1. Categoría Procesamiento
        cat_procesamiento = self._add_category("PROCESAMIENTO")
        self._add_widget(cat_procesamiento, "Unir soportes", "US", "widgets.unir_soportes", "UnirSoportesWidget", "📑")
        self._add_widget(cat_procesamiento, "Revisor de facturas", "AUD", "widgets.auditor_cuentas_cobro", "AuditorCuentasCobroWidget", "🔍")
        self._add_widget(cat_procesamiento, "Renombrar archivos", "REN", "widgets.renombrador", "RenombradorWidget", "🏷️")
        self._add_widget(cat_procesamiento, "Automatizador Radicación", "AUT", "widgets.automatizador_radicacion", "AutomatizadorRadicacionWidget", "⚡")
        self._add_widget(cat_procesamiento, "Furips ADRES", "FA", "widgets.furips_adres", "FuripsAdresWidget", "📄")
        self._add_widget(cat_procesamiento, "Epicrisis ADRES", "EA", "widgets.epicrisis_adres", "EpicrisisAdresWidget", "🏥")
        self._add_widget(cat_procesamiento, "Glosas Salud Total", "GST", "widgets.respuesta_glosas_salud_total", "RespuestaGlosasSaludTotalWidget", "📊")
        self._add_widget(cat_procesamiento, "Proformas y DP", "PDP", "widgets.proformas_dp", "ProformasDPWidget", "📝")

        # 2. Categoría Organización
        cat_organizacion = self._add_category("ORGANIZACIÓN")
        self._add_widget(cat_organizacion, "Mover Carpetas", "MC", "widgets.movedor_carpetas", "MovedorCarpetasWidget", "📁")
        self._add_widget(cat_organizacion, "Mover archivos", "MA", "widgets.mover_archivos", "MoverArchivosWidget", "📄")
        self._add_widget(cat_organizacion, "Duplicar archivo", "DUP", "widgets.duplicador_archivos", "DuplicadorArchivosWidget", "📑")
        self._add_widget(cat_organizacion, "Mover respuestas", "ORG", "widgets.organizador_respuestas", "OrganizadorRespuestasWidget", "📬")
        self._add_widget(cat_organizacion, "Mover respuestas ADRES", "PA", "widgets.organizador_respuestas_adres", "OrganizadorRespuestasAdresWidget", "🏛️")
        self._add_widget(cat_organizacion, "Mover XMLs", "XML", "widgets.organizador_xml", "OrganizadorXMLWidget", "📋")
        self._add_widget(cat_organizacion, "Reorganizar Sedes", "ENV", "widgets.reorganizador_sedes", "ReorganizadorSedesWidget", "🏢")

        # 3. Categoría Búsqueda
        cat_busqueda = self._add_category("BÚSQUEDA")
        self._add_widget(cat_busqueda, "Traer Soportes ADRES", "TSA", "widgets.traer_soportes_adres", "TraerSoportesAdresWidget", "📥")
        self._add_widget(cat_busqueda, "Buscar Soportes NU", "BSN", "widgets.buscador_soportes_nuevos", "BuscadorSoportesNuevosWidget", "🔎")
        self._add_widget(cat_busqueda, "Buscar Soportes R2", "BSR", "widgets.buscador_soportes_ratificados", "BuscadorSoportesRatificadosWidget", "🎯")
        self._add_widget(cat_busqueda, "Buscar Soportes CONCI", "BSC", "widgets.buscador_soportes_conci", "BuscadorSoportesConciWidget", "⚖️")
        self._add_widget(cat_busqueda, "Buscar carpetas ADRES", "BC", "widgets.buscador_carpetas_ratificadas", "BuscadorCarpetasRatificadasWidget", "📂")

        # 4. Categoría Previ
        cat_previ = self._add_category("PREVI")
        self._add_widget(cat_previ, "Funcionalidades Previ", "PRE", "widgets.funcionalidades_previ", "FuncionalidadesPreviWidget", "🛡️")
        
        # 5. Categoría Sistema
        cat_sistema = self._add_category("SISTEMA")
        self._add_widget(cat_sistema, "Ayuda y Recomendaciones", "AYU", "widgets.panel_ayuda", "PanelAyudaWidget", "💡")

    def _add_category(self, name: str) -> QTreeWidgetItem:
        category_item = QTreeWidgetItem(self.sidebar_tree, [name.upper()])
        category_item.setFlags(category_item.flags() & ~Qt.ItemIsSelectable)
        category_item.setData(0, Qt.UserRole, "category")
        category_item.setTextAlignment(0, Qt.AlignVCenter | Qt.AlignLeft)
        self.full_text_map[id(category_item)] = {"name": name.upper(), "abbr": "", "emoji": ""}
        return category_item

    def _add_widget(self, parent_item: QTreeWidgetItem, name, abbr, module_name, class_name, emoji="⚙️"):
        try:
            module = __import__(f"gui.{module_name}", fromlist=[class_name])
            widget_class = getattr(module, class_name)
            widget_instance = widget_class()
            widget_index = self.stacked_widget.addWidget(widget_instance)
            
            item = QTreeWidgetItem(parent_item)
            item.setText(0, f"{emoji}  {name}")
            item.setToolTip(0, name)
            item.setTextAlignment(0, Qt.AlignVCenter | Qt.AlignLeft)
            item.setSizeHint(0, QSize(30, 36))
            
            self.item_to_widget_map[id(item)] = widget_index
            self.full_text_map[id(item)] = {"name": name, "abbr": abbr, "emoji": emoji}

        except (ImportError, AttributeError, ModuleNotFoundError) as e:
            print(f"Error al cargar el widget '{name}': {e}")
            error_label = QLabel(f"Error al cargar:\n{name}\n\n({e})")
            error_label.setAlignment(Qt.AlignCenter)
            error_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
            self.stacked_widget.addWidget(error_label)
            item = QTreeWidgetItem(parent_item, [f"⚠️ {abbr}"])
            item.setFlags(item.flags() & ~Qt.ItemIsSelectable)
            item.setTextAlignment(0, Qt.AlignVCenter | Qt.AlignLeft)

    def on_menu_item_changed(self, current_item: QTreeWidgetItem, previous_item: QTreeWidgetItem):
        if current_item and current_item.flags() & Qt.ItemIsSelectable:
            widget_index = self.item_to_widget_map.get(id(current_item))
            if widget_index is not None:
                self.stacked_widget.setCurrentIndex(widget_index)

    def toggle_sidebar(self):
        self.sidebar_collapsed = not self.sidebar_collapsed
        self.update_sidebar_state()

    def update_sidebar_state(self):
        if self.sidebar_collapsed:
            # --- MODO COLAPSADO (Rail limpio de íconos) ---
            self.sidebar_container.setFixedWidth(self.SIDEBAR_WIDTH_COLLAPSED)
            self.header_expanded.setVisible(False)
            self.header_collapsed.setVisible(True)
            self.sidebar_tree.setIndentation(0)
            self.sidebar_tree.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            
            iterator = QTreeWidgetItemIterator(self.sidebar_tree)
            while iterator.value():
                item = iterator.value()
                if item.data(0, Qt.UserRole) == "category":
                    item.setHidden(False)
                    item.setText(0, "")
                    item.setSizeHint(0, QSize(44, 4))
                else:
                    item.setHidden(False)
                    info = self.full_text_map.get(id(item), {})
                    emoji = info.get("emoji", "•")
                    item.setText(0, emoji)
                    item.setTextAlignment(0, Qt.AlignCenter)
                    item.setSizeHint(0, QSize(58, 38))
                    item.setToolTip(0, info.get("name", ""))
                iterator += 1

        else:
            # --- MODO EXPANDIDO (Navegación completa) ---
            self.sidebar_container.setFixedWidth(self.SIDEBAR_WIDTH_EXPANDED)
            self.header_expanded.setVisible(True)
            self.header_collapsed.setVisible(False)
            self.sidebar_tree.setIndentation(10)
            self.sidebar_tree.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            
            iterator = QTreeWidgetItemIterator(self.sidebar_tree)
            while iterator.value():
                item = iterator.value()
                if item.data(0, Qt.UserRole) == "category":
                    item.setHidden(False)
                    nombre = self.full_text_map.get(id(item), {}).get("name", "")
                    item.setText(0, nombre)
                    item.setTextAlignment(0, Qt.AlignVCenter | Qt.AlignLeft)
                    item.setSizeHint(0, QSize(200, 26))
                else:
                    item.setHidden(False)
                    info = self.full_text_map.get(id(item), {})
                    emoji = info.get("emoji", "")
                    name = info.get("name", "")
                    item.setText(0, f"{emoji}  {name}" if emoji else name)
                    item.setTextAlignment(0, Qt.AlignVCenter | Qt.AlignLeft)
                    item.setSizeHint(0, QSize(200, 36))
                    item.setToolTip(0, name)
                iterator += 1
