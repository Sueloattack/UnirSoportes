# gui/componentes_comunes.py
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QLineEdit, QPushButton, QFileDialog, QTextBrowser, QVBoxLayout, QGroupBox

from PySide6.QtCore import Qt

class SelectorCarpeta(QWidget):
    def __init__(self, etiqueta_texto: str, placeholder: str = "Ninguna carpeta seleccionada..."):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.label = QLabel(etiqueta_texto)
        self.label.setStyleSheet("font-weight: bold; color: #ecf0f1; font-size: 11px;")
        
        self.entry = QLineEdit()
        self.entry.setPlaceholderText(placeholder)
        self.entry.setReadOnly(True)
        self.entry.setStyleSheet("""
            QLineEdit {
                background-color: #1a252f;
                color: #ecf0f1;
                border: 1px solid #34495e;
                border-radius: 5px;
                padding: 6px 10px;
                font-size: 11px;
            }
        """)
        
        self.button = QPushButton("📂 Seleccionar...")
        self.button.setObjectName("BotonSeleccionar")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setStyleSheet("""
            QPushButton#BotonSeleccionar {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3498db, stop:1 #2980b9);
                color: #ffffff;
                border: 1px solid #1f618d;
                border-radius: 5px;
                padding: 6px 16px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton#BotonSeleccionar:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5dade2, stop:1 #3498db);
                border-color: #2980b9;
            }
            QPushButton#BotonSeleccionar:pressed {
                background: #1b4f72;
            }
        """)
        self.button.clicked.connect(self.seleccionar_carpeta)

        layout.addWidget(self.label)
        layout.addWidget(self.entry)
        layout.addWidget(self.button)

    def seleccionar_carpeta(self):
        ruta = QFileDialog.getExistingDirectory(self)
        if ruta:
            self.entry.setText(ruta)
    
    def path(self) -> str:
        return self.entry.text()

def crear_selector_carpeta(label_text, dialog_title, on_path_selected=None):
    """
    Crea un layout con un label, un QLineEdit para la ruta y un botón para seleccionar carpeta.
    """
    layout = QHBoxLayout()
    layout.setSpacing(8)
    label = QLabel(label_text)
    label.setStyleSheet("font-weight: bold; color: #ecf0f1; font-size: 11px;")
    
    line_edit = QLineEdit()
    line_edit.setReadOnly(True)
    line_edit.setStyleSheet("""
        QLineEdit {
            background-color: #1a252f;
            color: #ecf0f1;
            border: 1px solid #34495e;
            border-radius: 5px;
            padding: 6px 10px;
            font-size: 11px;
        }
    """)
    
    def select_folder():
        ruta = QFileDialog.getExistingDirectory(None, dialog_title)
        if ruta:
            line_edit.setText(ruta)
            if on_path_selected:
                on_path_selected()

    button = QPushButton("📂 Seleccionar...")
    button.setObjectName("BotonSeleccionar")
    button.setCursor(Qt.PointingHandCursor)
    button.setStyleSheet("""
        QPushButton#BotonSeleccionar {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3498db, stop:1 #2980b9);
            color: #ffffff;
            border: 1px solid #1f618d;
            border-radius: 5px;
            padding: 6px 16px;
            font-weight: bold;
            font-size: 11px;
        }
        QPushButton#BotonSeleccionar:hover {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5dade2, stop:1 #3498db);
            border-color: #2980b9;
        }
        QPushButton#BotonSeleccionar:pressed {
            background: #1b4f72;
        }
    """)
    button.clicked.connect(select_folder)

    layout.addWidget(label)
    layout.addWidget(line_edit)
    layout.addWidget(button)
    
    return line_edit, layout

def setup_logging_browser(group_box_title):
    """
    Crea un GroupBox con un QTextBrowser para mostrar logs.
    """
    group_box = QGroupBox(group_box_title)
    log_browser = QTextBrowser()
    log_browser.setReadOnly(True)
    log_browser.setOpenExternalLinks(True)
    
    layout = QVBoxLayout(group_box)
    layout.addWidget(log_browser)
    
    return log_browser, group_box


def crear_selector_archivo(label_text, dialog_title, filtro="Todos los archivos (*.*)"):
    """
    Crea un layout con un label, un QLineEdit para la ruta y un botón para seleccionar un archivo.
    Devuelve (line_edit, layout), igual que crear_selector_carpeta.
    """
    from PySide6.QtWidgets import QFileDialog

    layout = QHBoxLayout()
    layout.setSpacing(8)
    label = QLabel(label_text)
    label.setStyleSheet("font-weight: bold; color: #ecf0f1; font-size: 11px;")

    line_edit = QLineEdit()
    line_edit.setReadOnly(True)
    line_edit.setStyleSheet("""
        QLineEdit {
            background-color: #1a252f;
            color: #ecf0f1;
            border: 1px solid #34495e;
            border-radius: 5px;
            padding: 6px 10px;
            font-size: 11px;
        }
    """)

    def select_file():
        ruta, _ = QFileDialog.getOpenFileName(None, dialog_title, "", filtro)
        if ruta:
            line_edit.setText(ruta)

    button = QPushButton("📄 Seleccionar...")
    button.setObjectName("BotonSeleccionar")
    button.setCursor(Qt.PointingHandCursor)
    button.setStyleSheet("""
        QPushButton#BotonSeleccionar {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3498db, stop:1 #2980b9);
            color: #ffffff;
            border: 1px solid #1f618d;
            border-radius: 5px;
            padding: 6px 16px;
            font-weight: bold;
            font-size: 11px;
        }
        QPushButton#BotonSeleccionar:hover {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5dade2, stop:1 #3498db);
            border-color: #2980b9;
        }
        QPushButton#BotonSeleccionar:pressed {
            background: #1b4f72;
        }
    """)
    button.clicked.connect(select_file)

    layout.addWidget(label)
    layout.addWidget(line_edit)
    layout.addWidget(button)

    return line_edit, layout
