import os
import re
import uuid
import pdfplumber
from werkzeug.utils import secure_filename
from database import get_db_connection

# ==============================================================================
# 1. LÓGICA DE EXTRACCIÓN (REGEX MEJORADO)
# ==============================================================================
def extraer_datos_anexo_traslado(file_path):
    datos = {
        "NombreDestinatario": "", "CargoDestinatario": "",
        "NombreAlumno": "", "NumeroControl": "", "Semestre": "",
        "CarreraOrigen": "", "ClavePlanOrigen": "",
        "InstitutoProcedencia": "", 
        "CarreraSolicitada": "", "ClavePlanSolicitado": ""
    }

    try:
        texto_completo = ""
        texto_lineal = ""
        
        with pdfplumber.open(file_path) as pdf:
            if len(pdf.pages) > 0:
                texto_completo = pdf.pages[0].extract_text()
                # Quitamos saltos de línea para buscar frases completas
                texto_lineal = texto_completo.replace('\n', ' ')

        # --- DEBUG: Ver qué texto leyó el sistema ---
        print("\n--- TEXTO EXTRAÍDO DEL PDF (DEBUG) ---")
        print(texto_completo[:200]) # Imprimir primeros 200 caracteres
        print("--------------------------------------\n")

        # --- A. ENCABEZADO (DESTINATARIO) ---
        lineas = texto_completo.split('\n')
        for i, linea in enumerate(lineas):
            # Limpiamos la línea: quitamos espacios y pasamos a mayúsculas
            # Así "P r e s e n t e" se convierte en "PRESENTE"
            linea_limpia = linea.replace(" ", "").upper()
            
            if "PRESENTE" in linea_limpia:
                # Buscamos hacia atrás las líneas que NO sean el Instituto (TESCo)
                # Asumimos:
                # -1: Instituto (Tecnológico...) -> Lo saltamos a veces
                # -2: Cargo
                # -3: Nombre
                
                # Buscamos índices hacia atrás
                idx_atras = i - 1
                lineas_validas = []
                
                while idx_atras >= 0 and len(lineas_validas) < 3:
                    l = lineas[idx_atras].strip()
                    if l: # Si no está vacía
                        lineas_validas.append(l)
                    idx_atras -= 1
                
                # Asignamos inteligentemente
                # lineas_validas[0] suele ser la Institución o el Cargo
                # lineas_validas[1] Cargo o Nombre
                
                if len(lineas_validas) >= 2:
                    # Si la linea 0 dice "Tecnológico", probablemente sea la institución y la ignoramos para el cargo
                    if "Tecnológico" in lineas_validas[0] or "Instituto" in lineas_validas[0]:
                         if len(lineas_validas) >= 3:
                             datos["CargoDestinatario"] = lineas_validas[1]
                             datos["NombreDestinatario"] = lineas_validas[2]
                         else:
                             datos["CargoDestinatario"] = lineas_validas[1] # Fallback
                    else:
                        datos["CargoDestinatario"] = lineas_validas[0]
                        datos["NombreDestinatario"] = lineas_validas[1]
                break

        # --- B. CUERPO (DATOS ALUMNO) ---
        
        # 1. Nombre: busca entre "suscribe" y "estudiante"
        match_nombre = re.search(r"suscribe\s+(.*?)\s+estudiante", texto_lineal, re.IGNORECASE)
        if match_nombre: datos["NombreAlumno"] = match_nombre.group(1).strip()

        # 2. Semestre: busca número antes de "semestre"
        match_semestre = re.search(r"estudiante.*?(\d+).*?semestre", texto_lineal, re.IGNORECASE)
        if match_semestre: datos["Semestre"] = match_semestre.group(1).strip()

        # 3. Numero Control: busca después de "número de control"
        match_control = re.search(r"número de control\s+(\w+)", texto_lineal, re.IGNORECASE)
        if match_control: datos["NumeroControl"] = match_control.group(1).strip()

        # 4. Carrera Origen: busca entre "carrera de" y "del plan"
        match_carrera = re.search(r"carrera de\s+(.*?)\s+del plan", texto_lineal, re.IGNORECASE)
        if match_carrera: datos["CarreraOrigen"] = match_carrera.group(1).strip()

        # 5. Plan Origen: busca código tipo XXX-XXXX-XXX después de "plan de estudios"
        # (Mejorado para capturar IAI-2020-1)
        match_plan = re.search(r"plan de estudios\s+([A-Z0-9\-]+)", texto_lineal, re.IGNORECASE)
        if match_plan: datos["ClavePlanOrigen"] = match_plan.group(1).strip()

    
        # 7. Carrera Destino: despues de "traslado a la carrera de"
        match_carrera_dest = re.search(r"traslado a la carrera de\s+(.*?)\s+con plan", texto_lineal, re.IGNORECASE)
        if match_carrera_dest: datos["CarreraSolicitada"] = match_carrera_dest.group(1).strip()

        # 8. Plan Destino: Buscamos el SEGUNDO "plan de estudios" que aparece en el texto
        planes = re.findall(r"plan de estudios\s+([A-Z0-9\-]+)", texto_lineal, re.IGNORECASE)
        if len(planes) > 1:
            datos["ClavePlanSolicitado"] = planes[-1].strip() # El último encontrado

        print(f"--- DATOS DETECTADOS: {datos} ---") # Debug en consola
        return {"success": True, "data": datos}

    except Exception as e:
        print(f"Error extrayendo datos Anexo II: {e}")
        return {"success": False, "error": str(e), "data": datos}

# ... (Imports anteriores: os, re, uuid, pdfplumber, secure_filename, get_db_connection) ...
# ... (La función 'extraer_datos_anexo_traslado' se queda IGUAL, no la toques) ...

# ==============================================================================
# 2. PREVISUALIZAR (SOLO DISCO Y EXTRACCIÓN - SIN BD)
# ==============================================================================
def previsualizar_archivo_paso1(file, upload_folder):
    """
    Guarda el archivo físicamente y extrae datos, pero NO guarda en BD.
    Retorna los datos y el nombre del archivo temporal.
    """
    if not file: return False, "No file", {}, None

    try:
        # 1. Guardar físico (necesario para pdfplumber)
        filename_original = secure_filename(file.filename)
        # Usamos un prefijo temp para identificar que aun no es definitivo (opcional)
        filename_server = f"{uuid.uuid4().hex}_{filename_original}"
        path_server = os.path.join(upload_folder, filename_server)
        file.save(path_server)

        # 2. Extraer datos
        res_extraccion = extraer_datos_anexo_traslado(path_server)
        datos = res_extraccion["data"]

        # Retornamos datos Y el nombre del archivo generado para que el frontend lo guarde
        return True, "Previsualización lista", datos, filename_server, filename_original

    except Exception as e:
        print(f"Error previsualizar: {e}")
        return False, str(e), {}, None, None

# ==============================================================================
# 3. GUARDAR DEFINITIVO (AHORA SÍ TOCA LA BD)
# ==============================================================================
def guardar_datos_paso1(equivalencia_id, data, nuevo_archivo_server=None, nuevo_archivo_original=None):
    """
    Recibe los datos del formulario y (opcionalmente) un nuevo archivo.
    Actualiza la BD.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # A. Si hay un archivo NUEVO (el usuario subió uno en este paso), lo registramos
        if nuevo_archivo_server and nuevo_archivo_original:
            ruta_relativa = f"uploads_equivalencias/{nuevo_archivo_server}"
            
            # Borrar anterior si existe
            cursor.execute("DELETE FROM EquivalenciaDocumentos WHERE EquivalenciaID = ? AND TipoDocumento = 'AnexoSolicitud'", (equivalencia_id,))
            
            # Insertar nuevo
            cursor.execute("""
                INSERT INTO EquivalenciaDocumentos (EquivalenciaID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo)
                VALUES (?, 'AnexoSolicitud', ?, ?, ?)
            """, (equivalencia_id, nuevo_archivo_original, nuevo_archivo_server, ruta_relativa))

        # B. Actualizar Datos del Proceso (Siempre)
        # Convertir semestre a entero si viene como string
        semestre = data.get('Semestre')
        if semestre and str(semestre).isdigit(): semestre = int(semestre)
        else: semestre = None

        cursor.execute("""
            UPDATE EquivalenciaProcesos SET
                NombreDestinatario = ?, CargoDestinatario = ?,
                NombreAlumno = ?, NumeroControl = ?, Semestre = ?,
                InstitutoProcedencia = ?, CarreraOrigen = ?, ClavePlanOrigen = ?,
                CarreraSolicitada = ?, ClavePlanSolicitado = ?,
                PasoCompletado = 'DatosGuardados'
            WHERE EquivalenciaID = ?
        """, (
            data.get("NombreDestinatario"), data.get("CargoDestinatario"),
            data.get("NombreAlumno"), data.get("NumeroControl"), semestre,
            data.get("InstitutoProcedencia"), data.get("CarreraOrigen"), data.get("ClavePlanOrigen"),
            data.get("CarreraSolicitada"), data.get("ClavePlanSolicitado"),
            equivalencia_id
        ))

        conn.commit()
        return True, "Datos guardados correctamente."

    except Exception as e:
        conn.rollback()
        print(f"Error guardar_datos_paso1: {e}")
        return False, str(e)
    finally:
        conn.close()