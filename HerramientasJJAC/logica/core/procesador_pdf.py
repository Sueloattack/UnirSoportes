import pypdf
import os
import re

def normalizar_ruta_pdf(ruta):
    """
    Devuelve la ruta con la extensión .pdf en minúsculas.
    Si la ruta original terminaba en .PDF (o cualquier variante), 
    la nueva ruta tendrá .pdf.
    """
    base, ext = os.path.splitext(ruta)
    if ext.lower() == '.pdf' and ext != '.pdf':
        return base + '.pdf'
    return ruta

def _obtener_texto_de_pagina(pagina):
    """Extrae y limpia el texto de una página PDF."""
    try:
        texto = pagina.extract_text()
        # Normalizamos el texto para una mejor comparación:
        # eliminamos espacios en blanco extra y saltos de línea.
        return " ".join(texto.split())
    except Exception:
        # Si la extracción de texto falla, retornamos una cadena vacía.
        return ""

def verificar_fusion_por_contenido(ruta_pdf_destino, ruta_pdf_fuente, paginas_a_verificar=2, min_caracteres=50):
    """
    Verifica si el contenido del 'fuente' ya está en el 'destino' comparando texto.
    
    Args:
        ruta_pdf_destino (str): Ruta al PDF de respuesta glosa.
        ruta_pdf_fuente (str): Ruta al PDF de carta glosa.
        paginas_a_verificar (int): Cuántas de las primeras páginas del 'fuente' se verificarán.
        min_caracteres (int): Longitud mínima de texto para considerar una coincidencia válida.

    Returns:
        bool: True si el contenido ya parece estar fusionado, False en caso contrario.
    """
    try:
        with open(ruta_pdf_destino, 'rb') as f_destino, open(ruta_pdf_fuente, 'rb') as f_fuente:
            lector_destino = pypdf.PdfReader(f_destino)
            lector_fuente = pypdf.PdfReader(f_fuente)
            
            texto_completo_destino = " ".join([_obtener_texto_de_pagina(pagina) for pagina in lector_destino.pages])

            if not texto_completo_destino.strip():
                return False

            for i in range(min(paginas_a_verificar, len(lector_fuente.pages))):
                texto_pagina_fuente = _obtener_texto_de_pagina(lector_fuente.pages[i])

                if texto_pagina_fuente and len(texto_pagina_fuente) > min_caracteres:
                    if texto_pagina_fuente in texto_completo_destino:
                        return True
            
            return False

    except Exception as e:
        print(f"Advertencia: Ocurrió un error durante la verificación de contenido de PDF: {e}. Se procederá a unir por seguridad.")
        return False

def fusionar_pdfs_en_destino(ruta_pdf_destino, rutas_pdf_fuentes):
    """
    Une una lista de PDFs (fuentes) a un PDF existente (destino) usando PdfWriter.
    El archivo destino es SOBRESCRITO y se asegura la extensión .pdf en minúsculas.
    """
    ruta_normalizada = normalizar_ruta_pdf(ruta_pdf_destino)
    escritor = pypdf.PdfWriter()

    with open(ruta_pdf_destino, 'rb') as f_dest:
        lector_destino = pypdf.PdfReader(f_dest)
        for pagina in lector_destino.pages:
            escritor.add_page(pagina)

    for ruta in rutas_pdf_fuentes:
        with open(ruta, 'rb') as f_src:
            lector_fuente = pypdf.PdfReader(f_src)
            for pagina in lector_fuente.pages:
                escritor.add_page(pagina)

    # Si la ruta es diferente solo en mayúsculas/minúsculas, en Windows
    # debemos tener cuidado. Eliminamos el original si es distinto.
    if ruta_normalizada != ruta_pdf_destino:
        if os.path.exists(ruta_pdf_destino):
            try:
                os.remove(ruta_pdf_destino)
            except Exception as e:
                # Si falla borrar, intentamos renombrar primero 
                # o simplemente intentar escribir (a veces funciona, a veces no)
                print(f"Advertencia: No se pudo eliminar {ruta_pdf_destino}: {e}")

    with open(ruta_normalizada, 'wb') as archivo_salida:
        escritor.write(archivo_salida)

def unir_pdfs(rutas_pdf_fuentes, ruta_pdf_salida):
    """ Une lista de PDFs asegurando extensión .pdf en minúsculas """
    ruta_normalizada = normalizar_ruta_pdf(ruta_pdf_salida)
    escritor = pypdf.PdfWriter()

    for ruta in rutas_pdf_fuentes:
        if os.path.exists(ruta):
            try:
                lector_fuente = pypdf.PdfReader(ruta)
                for pagina in lector_fuente.pages:
                    escritor.add_page(pagina)
            except Exception as e:
                print(f"Error leyendo {ruta}: {e}")
                continue

    with open(ruta_normalizada, 'wb') as archivo_salida:
        escritor.write(archivo_salida)
    
    # Si la ruta de salida original era diferente y existe, la limpiamos (poco probable en esta función pero por consistencia)
    if ruta_normalizada != ruta_pdf_salida and os.path.exists(ruta_pdf_salida):
        try:
            os.remove(ruta_pdf_salida)
        except Exception:
            pass

def extraer_codigo_factura(ruta_pdf_liq):
    """
    Extrae el código de factura (serie + número, ej: FECR373225, COEX48659) desde un PDF.
    Prioriza el valor asociado a etiquetas explícitas como 'No. Factura' o 'FACTURA',
    y usa búsqueda general como respaldo excluyendo prefijos no válidos (MOK, AT, SISE, etc.).
    """
    prefijos_excluidos = {
        'MOK', 'AT', 'SISE', 'SOAT', 'UVT', 'NIT', 'SMLV',
        'NO', 'TEL', 'EXT', 'CRA', 'CARRERA', 'CALLE', 'DIAS', 'ID'
    }

    try:
        with open(ruta_pdf_liq, 'rb') as f:
            lector = pypdf.PdfReader(f)
            if len(lector.pages) > 0:
                texto_pagina = lector.pages[0].extract_text() or ""

                # 1. Búsqueda explícita tras "No. Factura" o "FACTURA"
                match_etiqueta = re.search(
                    r'(?:No\.?\s*)?Factura[\s:\-]+([A-Z]{2,})\s*[-]?\s*(\d{3,})',
                    texto_pagina,
                    re.IGNORECASE,
                )
                if match_etiqueta:
                    serie = match_etiqueta.group(1).upper()
                    numero = match_etiqueta.group(2)
                    if serie not in prefijos_excluidos:
                        return f"{serie}{numero}"

                # 2. Respaldo: Letras pegadas a números (ej: FECR335962, COEX48659)
                for match in re.finditer(r'\b([A-Z]{2,})(\d{3,})\b', texto_pagina):
                    serie, numero = match.group(1), match.group(2)
                    if serie not in prefijos_excluidos:
                        return f"{serie}{numero}"

                # 3. Respaldo: Letras separadas por espacio de números (ej: FECR 335962)
                for match in re.finditer(r'\b([A-Z]{2,})\s+(\d{4,})\b', texto_pagina):
                    serie, numero = match.group(1), match.group(2)
                    if serie not in prefijos_excluidos:
                        return f"{serie}{numero}"

    except Exception as e:
        print(f"Error extrayendo código factura: {e}")

    return None

def obtener_cantidad_paginas_pdf(ruta_pdf):
    """Devuelve el número de páginas de un archivo PDF."""
    try:
        with open(ruta_pdf, 'rb') as f:
            lector = pypdf.PdfReader(f)
            return len(lector.pages)
    except Exception:
        return 0