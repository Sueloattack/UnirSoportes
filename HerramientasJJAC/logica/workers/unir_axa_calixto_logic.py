# logica/workers/unir_axa_calixto_logic.py

import os
import glob
import tempfile
import zipfile
import unicodedata
import re as regex_module
import pyzipper
from collections import defaultdict
from logica.core.procesador_pdf import unir_pdfs, extraer_codigo_factura


def _normalizar_nombre(texto):
    """Convierte a minúsculas y elimina tildes para comparaciones consistentes."""
    texto_norm = unicodedata.normalize('NFKD', texto.lower())
    return ''.join(c for c in texto_norm if not unicodedata.combining(c))


def _es_archivo_liquidacion(filepath):
    fname = _normalizar_nombre(os.path.basename(filepath))
    return fname.startswith('liquidacion_') or fname.startswith('liq__')


def _descomprimir_zip(zip_path, dest_dir, password):
    """
    Descomprime un archivo .zip soportando tanto archivos sin contraseña
    como archivos encriptados con AES/ZipCrypto usando la contraseña de AXA.
    """
    with pyzipper.AESZipFile(zip_path, 'r') as zf:
        esta_encriptado = any(info.flag_bits & 0x1 for info in zf.infolist())
        if esta_encriptado:
            zf.extractall(path=dest_dir, pwd=password)
        else:
            zf.extractall(path=dest_dir)


def unir_axa_calixto_logic(directorio_origen, directorio_destino, progress_callback, completion_callback, error_callback):
    """
    Lógica principal para descomprimir, agrupar, ordenar y unir los PDFs de AXA Calixto.
    Soporta tanto el formato actual (ej: Liquidacion_23238298.pdf, Objeción..._23248769.pdf,
    Certificado..._23250042.pdf, Devolucion..._23302266.pdf) como el formato anterior (__CODIGO).
    """
    password = b'8002098917'  # Contraseña especificada para ZIPs encriptados

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            # Paso 1: Encontrar y descomprimir todos los archivos .zip
            zip_files = glob.glob(os.path.join(directorio_origen, '**', '*.zip'), recursive=True)
            if not zip_files:
                raise ValueError("No se encontraron archivos .zip en el directorio seleccionado.")

            total_zips = len(zip_files)

            for i, zip_path in enumerate(zip_files):
                # Calculamos porcentaje del 0 al 40% para descompresión
                porcentaje = int(((i + 1) / total_zips) * 40)
                progress_callback.emit(f"Descomprimiendo {os.path.basename(zip_path)}...", porcentaje)

                sub_temp = os.path.join(temp_dir, f"zip_{i}")
                os.makedirs(sub_temp, exist_ok=True)

                try:
                    _descomprimir_zip(zip_path, sub_temp, password)
                except RuntimeError:
                    # Fallback con zipfile estándar si falla pyzipper
                    try:
                        with zipfile.ZipFile(zip_path, 'r') as zf_std:
                            zf_std.extractall(path=sub_temp)
                    except Exception as e_std:
                        print(f"Error: Contraseña incorrecta o ZIP inválido para {zip_path}: {e_std}")
                        continue
                except Exception as e:
                    print(f"Error al descomprimir {zip_path}: {e}")
                    continue

            progress_callback.emit("Agrupando archivos...", 45)

            # Paso 2: Agrupar archivos PDF por código de reclamación (_CODIGO o __CODIGO)
            archivos_por_codigo = defaultdict(list)
            todos_los_codigos = set()
            archivos_huerfanos = []

            # Primera pasada: Agrupar por patrón _CODIGO.pdf o __CODIGO.pdf
            for root, _, files in os.walk(temp_dir):
                for file in files:
                    if not file.lower().endswith('.pdf'):
                        continue
                    full_path = os.path.join(root, file)
                    # Busca uno o más guiones bajos seguidos de dígitos al final antes de .pdf
                    match = regex_module.search(r'_+(\d+)(?=\.pdf$)', file, regex_module.IGNORECASE)
                    if not match:
                        # Respaldo para formato anterior con __CODIGO en cualquier posición
                        match = regex_module.search(r'__(\d+)', file)

                    if match:
                        codigo = match.group(1)
                        todos_los_codigos.add(codigo)
                        archivos_por_codigo[codigo].append(full_path)
                    else:
                        archivos_huerfanos.append(full_path)

            # Segunda pasada: Asociar huérfanos si contienen el código en el nombre
            for path_huerfano in archivos_huerfanos:
                nombre_huerfano = os.path.basename(path_huerfano)
                for codigo in todos_los_codigos:
                    if codigo in nombre_huerfano:
                        archivos_por_codigo[codigo].append(path_huerfano)
                        break

            if not archivos_por_codigo:
                raise ValueError("No se pudieron agrupar archivos o la descompresión falló.")

            # Paso 3: Ordenar, extraer nombre factura (serie + número) y unir
            total_grupos = len(archivos_por_codigo)
            archivos_generados_lista = []
            errores_union = []

            for i, (codigo_radicado, lista_archivos) in enumerate(archivos_por_codigo.items()):
                # Actualizar barra progreso del 50 al 100
                porcentaje = 50 + int(((i + 1) / total_grupos) * 50)
                progress_callback.emit(f"Procesando radicado {codigo_radicado}...", porcentaje)

                # Ordenamiento: 0=Liquidación, 1=Objeción/Devolución, 2=Otros soportes (Certificados, etc.), 3=Relación siniestro
                def sort_key(filepath):
                    fname = _normalizar_nombre(os.path.basename(filepath))
                    if fname.startswith('liq__') or fname.startswith('liquidacion'):
                        return (0, fname)
                    if (
                        fname.startswith('obj_doc_inc__')
                        or fname.startswith('objecion')
                        or fname.startswith('devolucion')
                    ):
                        return (1, fname)
                    if fname.startswith('rel_recl_siniestro__'):
                        return (3, fname)
                    return (2, fname)

                lista_archivos.sort(key=sort_key)

                # Extraer serie y número de factura (ej: FECR373225, COEX48659)
                nombre_final_archivo = codigo_radicado  # Fallback: código de reclamación

                # Priorizar el archivo de liquidación, luego el resto del grupo
                candidatos_extraccion = sorted(
                    lista_archivos,
                    key=lambda f: 0 if _es_archivo_liquidacion(f) else 1
                )
                for candidato in candidatos_extraccion:
                    codigo_factura = extraer_codigo_factura(candidato)
                    if codigo_factura:
                        nombre_final_archivo = codigo_factura
                        break

                # Crear la ruta de salida con el nombre obtenido
                nombre_base = f"{nombre_final_archivo}.pdf"
                nombre_salida = os.path.join(directorio_destino, nombre_base)

                # Evitar sobrescritura
                contador = 1
                while os.path.exists(nombre_salida):
                    nombre_base = f"{nombre_final_archivo}_{contador}.pdf"
                    nombre_salida = os.path.join(directorio_destino, nombre_base)
                    contador += 1

                try:
                    unir_pdfs(lista_archivos, nombre_salida)
                    archivos_generados_lista.append({
                        'original': f"Radicado: {codigo_radicado} ({len(lista_archivos)} archivo{'s' if len(lista_archivos) != 1 else ''})",
                        'nuevo': nombre_base,
                        'codigo': nombre_final_archivo
                    })
                except Exception as e:
                    errores_union.append({'archivo': f"Grupo {codigo_radicado}", 'error': str(e)})
                    print(f"Error al unir grupo {codigo_radicado}: {e}")

        completion_callback.emit({
            'total_zips': total_zips,
            'renombrados': archivos_generados_lista,
            'errores': errores_union,
            'tipo_proceso': 'AXA'
        })

    except ValueError as ve:
        error_callback.emit(str(ve))
    except Exception as e:
        error_callback.emit(f"Error inesperado: {str(e)}")