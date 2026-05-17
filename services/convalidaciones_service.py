# services/convalidaciones_service.py

import pyodbc
from database import get_db_connection
import pdfplumber
import io
import re
from werkzeug.utils import secure_filename
import os
import uuid

def get_all_processes(presidente_id, page=1, per_page=8, status='all', search='', month=None, year=None):
    """
    Obtiene una lista paginada de todos los procesos de convalidación con filtros de fecha.
    """
    conn = get_db_connection()
    if conn is None:
        return {'procesos': [], 'total': 0}

    # Calcula el OFFSET para la paginación de la base de datos
    offset = (page - 1) * per_page

    try:
        cursor = conn.cursor()
        
        # Construcción dinámica de la consulta
        base_where = " WHERE UsuarioID_Presidente = ?"
        params = [presidente_id]
        
        # 1. Filtro de Fecha (Mes y Año)
        if month and str(month).isdigit() and int(month) > 0:
            base_where += " AND MONTH(FechaCreacion) = ?"
            params.append(int(month))
            
        if year and str(year).isdigit() and int(year) > 0:
            base_where += " AND YEAR(FechaCreacion) = ?"
            params.append(int(year))
            
        # Nota: Aquí podríamos añadir búsqueda por nombre/matricula si fuera necesario, 
        # pero la función original no lo tenía como parámetro explícito salvo quizás internamente.
        # Si 'search' se usaba, debió estar implementado. Asumiremos que si se pasa, se usa.
        if search:
            base_where += " AND (NombreAlumno LIKE ? OR NumeroControl LIKE ?)"
            search_term = f"%{search}%"
            params.extend([search_term, search_term])
        
        # Primero, contamos el número total de procesos para este usuario.
        count_query = f"SELECT COUNT(*) FROM ConvalidacionProcesos {base_where};"
        cursor.execute(count_query, params)
        total_procesos = cursor.fetchone()[0]

        # Ahora, obtenemos solo la página de resultados que necesitamos.
        sql_query = f"""
            SELECT 
                ConvalidacionID, 
                NombreAlumno, 
                FechaCreacion, 
                EstadoGeneral, 
                PasoCompletado
            FROM ConvalidacionProcesos
            {base_where}
            ORDER BY FechaCreacion DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """
        # Añadimos los parametros de paginación AL FINAL de la lista de parámetros
        params.extend([offset, per_page])
        
        cursor.execute(sql_query, params)
        
        procesos = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        
        # Devolvemos tanto los procesos de la página actual como el total.
        return {'procesos': procesos, 'total': total_procesos}

    except pyodbc.Error as ex:
        print(f"Error al obtener procesos de convalidación: {ex}")
        return {'procesos': [], 'total': 0}
    finally:
        if conn:
            conn.close()

def create_new_process(presidente_id):
    """
    Crea un nuevo registro de proceso de convalidación en la base de datos
    y devuelve el ID del nuevo proceso creado.
    """
    conn = get_db_connection()
    if conn is None:
        return None, "Error de conexión a la base de datos."

    try:
        cursor = conn.cursor()
        # Insertamos un nuevo registro solo con el ID del presidente.
        # Usamos OUTPUT para que la base de datos nos devuelva inmediatamente el ID que acaba de crear.
        sql_query = """
            INSERT INTO ConvalidacionProcesos (UsuarioID_Presidente)
            OUTPUT Inserted.ConvalidacionID
            VALUES (?);
        """
        # El cursor.execute().fetchone()[0] captura ese ID devuelto.
        new_process_id = cursor.execute(sql_query, presidente_id).fetchone()[0]
        conn.commit()
        
        return new_process_id, "Proceso creado exitosamente."

    except pyodbc.Error as ex:
        conn.rollback()
        print(f"Error al crear nuevo proceso de convalidación: {ex}")
        return None, f"Error en la base de datos: {ex}"
    finally:
        if conn:
            conn.close()


# En services/convalidaciones_service.py

def extract_data_from_anexo_v(file_stream):
    """
    Procesa un PDF (Anexo V) para extraer datos.
    Versión 10.0 - Estrategia simple por búsqueda y reemplazo de línea.
    """
    try:
        data = {
            "NombreDestinatario": None, "CargoDestinatario": None, "NombreAlumno": None,
            "NumeroControl": None, "Semestre": None, "InstitutoProcedencia": None,
            "CarreraOrigen": None, "ClavePlanOrigen": None, "CarreraSolicitada": None,
            "ClavePlanSolicitado": None
        }
        
        file_stream.seek(0)
        with pdfplumber.open(io.BytesIO(file_stream.read())) as pdf:
            text_lines = pdf.pages[0].extract_text().split('\n')

            # --- Lógica de Extracción Simple ---
            
            # 1. Extraer Destinatario y Cargo (esto siempre funcionó)
            for i, line in enumerate(text_lines):
                if "P R E S E N T E" in line:
                    if i > 0: data["CargoDestinatario"] = text_lines[i-1].strip()
                    if i > 1: data["NombreDestinatario"] = text_lines[i-2].strip()
                    break

            # 2. Extraer el resto de los campos buscando en cada línea
            for line in text_lines:
                if line.startswith("Nombre:"):
                    # Tomar la línea, quitar la palabra clave y el texto de la derecha
                    temp_line = line.replace("Nombre:", "").strip()
                    data["NombreAlumno"] = re.split(r'No\. de Control:', temp_line, flags=re.IGNORECASE)[0].strip()

                if "No. de Control:" in line:
                    temp_line = re.search(r"No\.\s+de Control:\s*(\S+)", line, re.IGNORECASE)
                    if temp_line:
                        data["NumeroControl"] = temp_line.group(1).strip()
                
                if "Semestre:" in line:
                    temp_line = re.search(r"Semestre:\s*(\d+)", line, re.IGNORECASE)
                    if temp_line:
                        data["Semestre"] = temp_line.group(1).strip()
                
                if line.startswith("Instituto de procedencia:"):
                    data["InstitutoProcedencia"] = line.replace("Instituto de procedencia:", "").strip()

                if line.startswith("Carrera que curso:"):
                    temp_line = line.replace("Carrera que curso:", "").strip()
                    data["CarreraOrigen"] = re.split(r'Clave del plan', temp_line, flags=re.IGNORECASE)[0].strip()

                if "Clave del plan de estudios:" in line and "Carrera que curso:" in line:
                    temp_line = re.search(r"Clave del plan de estudios:\s*(\S+)", line, re.IGNORECASE)
                    if temp_line:
                        data["ClavePlanOrigen"] = temp_line.group(1).strip()

                if line.startswith("Carrera que solicito:"):
                    temp_line = line.replace("Carrera que solicito:", "").strip()
                    data["CarreraSolicitada"] = re.split(r'Clave del plan', temp_line, flags=re.IGNORECASE)[0].strip()

                if "Clave del plan de estudios:" in line and "Carrera que solicito:" in line:
                    temp_line = re.search(r"Clave del plan de estudios:\s*(\S+)", line, re.IGNORECASE)
                    if temp_line:
                        data["ClavePlanSolicitado"] = temp_line.group(1).strip()
                        
        # Limpieza final de datos por si algún ':' se coló
        for key, value in data.items():
            if isinstance(value, str):
                data[key] = value.strip().rstrip(':').strip()

        return {"success": True, "data": data}

    except Exception as e:
        print(f"Error en extract_data_from_anexo_v: {e}")
        return {"success": False, "error": "No se pudo procesar el PDF."}
    # === FUNCIÓN NUEVA PARA GUARDAR Y PROCESAR EL ANEXO V ===
def save_anexo_v_and_update_process(convalidacion_id, file, upload_folder):
    """
    Guarda el archivo Anexo V, extrae sus datos, y actualiza el proceso en la BD.
    Maneja el reemplazo de archivos si ya existe uno.
    """
    if not file or file.filename == '':
        return False, "No se seleccionó ningún archivo."

    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión a la base de datos."

    try:
        cursor = conn.cursor()

        # 1. Revisa si ya existe un Anexo V para este proceso y lo borra si es así (para evitar archivos basura)
        cursor.execute("SELECT RutaArchivo FROM ConvalidacionDocumentos WHERE ConvalidacionID = ? AND TipoDocumento = 'AnexoV_Solicitud'", convalidacion_id)
        existing_file = cursor.fetchone()
        if existing_file:
            old_path = os.path.join(upload_folder, os.path.basename(existing_file[0]))
            if os.path.exists(old_path):
                os.remove(old_path)
            # Podríamos hacer un UPDATE, pero borrar y crear de nuevo simplifica la lógica
            cursor.execute("DELETE FROM ConvalidacionDocumentos WHERE ConvalidacionID = ? AND TipoDocumento = 'AnexoV_Solicitud'", convalidacion_id)

        # 2. Guarda el nuevo archivo en el servidor con un nombre único
        original_filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
        save_path = os.path.join(upload_folder, unique_filename)
        file.seek(0) # Regresamos el "cursor" del archivo al inicio
        file.save(save_path)
        
        # 3. Extrae los datos del PDF que acabamos de guardar
        file.seek(0) # Regresamos el cursor de nuevo para que pdfplumber pueda leerlo
        extraction_result = extract_data_from_anexo_v(file)

        if not extraction_result["success"]:
            # Si la extracción falla, no continuamos.
            conn.rollback()
            return False, extraction_result.get("error", "Error desconocido durante la extracción.")

        extracted_data = extraction_result["data"]
        
        # 4. Actualiza la tabla principal 'ConvalidacionProcesos' con los datos extraídos
        update_query = """
            UPDATE ConvalidacionProcesos SET
                NombreDestinatario = ?, CargoDestinatario = ?, NombreAlumno = ?, NumeroControl = ?,
                Semestre = ?, InstitutoProcedencia = ?, CarreraOrigen = ?, ClavePlanOrigen = ?,
                CarreraSolicitada = ?, ClavePlanSolicitado = ?, PasoCompletado = 'AnexoRecibido'
            WHERE ConvalidacionID = ?;
        """
        cursor.execute(update_query,
            extracted_data["NombreDestinatario"], extracted_data["CargoDestinatario"], extracted_data["NombreAlumno"],
            extracted_data["NumeroControl"], extracted_data["Semestre"], extracted_data["InstitutoProcedencia"],
            extracted_data["CarreraOrigen"], extracted_data["ClavePlanOrigen"], extracted_data["CarreraSolicitada"],
            extracted_data["ClavePlanSolicitado"], convalidacion_id)

        # 5. Registra el nuevo documento en la tabla 'ConvalidacionDocumentos'
        doc_insert_query = """
            INSERT INTO ConvalidacionDocumentos 
                (ConvalidacionID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo)
            VALUES (?, 'AnexoV_Solicitud', ?, ?, ?);
        """
        # Guardamos la ruta relativa, no la ruta completa del servidor
        relative_path = os.path.join('uploads_convalidaciones', unique_filename)
        cursor.execute(doc_insert_query, convalidacion_id, original_filename, unique_filename, relative_path)

        conn.commit()
        return True, "Archivo procesado y guardado exitosamente."

    except Exception as e:
        conn.rollback()
        print(f"Error en save_anexo_v: {e}")
        return False, "Ocurrió un error inesperado al guardar el proceso."
    finally:
        if conn:
            conn.close()
# En services/convalidaciones_service.py

def get_process_details(convalidacion_id):
    """
    Obtiene todos los detalles de un proceso de convalidación, incluyendo
    los nombres de los documentos subidos. (Versión actualizada)
    """
    conn = get_db_connection()
    if conn is None: return None

    try:
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM ConvalidacionProcesos WHERE ConvalidacionID = ?", convalidacion_id)
        proceso_row = cursor.fetchone()
        if not proceso_row: return None
        proceso_details = dict(zip([column[0] for column in cursor.description], proceso_row))

        # Buscamos los documentos asociados
        cursor.execute("SELECT TipoDocumento, NombreArchivoOriginal FROM ConvalidacionDocumentos WHERE ConvalidacionID = ?", convalidacion_id)
        documentos = cursor.fetchall()
        
        # Añadimos los nombres de los archivos al diccionario principal
        proceso_details['AnexoV_Documento'] = None
        proceso_details['Historial_Documento'] = None
        for doc in documentos:
            if doc.TipoDocumento == 'AnexoV_Solicitud':
                proceso_details['AnexoV_Documento'] = doc.NombreArchivoOriginal
            elif doc.TipoDocumento == 'HistorialAcademico':
                proceso_details['Historial_Documento'] = doc.NombreArchivoOriginal
        
        return proceso_details

    except pyodbc.Error as ex:
        print(f"Error al obtener detalles del proceso: {ex}")
        return None
    finally:
        if conn: conn.close()

def delete_process_completely(convalidacion_id, upload_folder):
    """
    Elimina un proceso de convalidación, sus documentos asociados en la BD
    y los archivos físicos del servidor.
    """
    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión a la base de datos."

    try:
        cursor = conn.cursor()

        # 1. Primero, obtenemos las rutas de los archivos que vamos a borrar del disco.
        cursor.execute("SELECT RutaArchivo FROM ConvalidacionDocumentos WHERE ConvalidacionID = ?", convalidacion_id)
        file_paths = [row[0] for row in cursor.fetchall()]

        # 2. Eliminamos los registros de la tabla hija ('ConvalidacionDocumentos')
        cursor.execute("DELETE FROM ConvalidacionDocumentos WHERE ConvalidacionID = ?", convalidacion_id)

        # 3. Eliminamos el registro de la tabla principal ('ConvalidacionProcesos')
        cursor.execute("DELETE FROM ConvalidacionProcesos WHERE ConvalidacionID = ?", convalidacion_id)

        conn.commit()

        # 4. Si la eliminación en la BD fue exitosa, borramos los archivos físicos.
        for relative_path in file_paths:
            try:
                # Aseguramos que la ruta sea segura y esté dentro de la carpeta de uploads
                full_path = os.path.join(upload_folder, os.path.basename(relative_path))
                if os.path.exists(full_path):
                    os.remove(full_path)
            except Exception as e:
                # Si un archivo no se puede borrar, lo registramos pero no detenemos el proceso
                print(f"No se pudo eliminar el archivo {relative_path}: {e}")

        return True, "Proceso eliminado exitosamente."

    except pyodbc.Error as e:
        conn.rollback()
        print(f"Error al eliminar el proceso {convalidacion_id}: {e}")
        return False, "Error en la base de datos al intentar eliminar el proceso."
    finally:
        if conn:
            conn.close()

def update_process_data_manually(convalidacion_id, data):
    """
    Actualiza los campos de un proceso de convalidación con datos
    editados manualmente por el usuario. (Versión con Logs de Depuración)
    """
    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión a la base de datos."

    try:
        cursor = conn.cursor()

        semestre_str = data.get("Semestre")
        semestre = None
        if semestre_str and str(semestre_str).strip().isdigit():
            semestre = int(semestre_str)

        # === LOG DE DEPURACIÓN 2: Ver los valores que se enviarán a la base de datos ===
        print("\n--- [SERVICIO] Preparando para actualizar en la BD ---")
        print(f"ID del Proceso: {convalidacion_id}")
        print(f"  -> Nombre Destinatario: '{data.get('NombreDestinatario')}'")
        print(f"  -> Cargo Destinatario: '{data.get('CargoDestinatario')}'")
        print(f"  -> Nombre Alumno: '{data.get('NombreAlumno')}'")
        print(f"  -> Número de Control: '{data.get('NumeroControl')}'")
        print(f"  -> Semestre (original): '{semestre_str}' -> (convertido): {semestre}")
        print(f"  -> Instituto: '{data.get('InstitutoProcedencia')}'")
        print(f"  -> Carrera Origen: '{data.get('CarreraOrigen')}'")
        print(f"  -> Clave Plan Origen: '{data.get('ClavePlanOrigen')}'")
        print(f"  -> Carrera Solicitada: '{data.get('CarreraSolicitada')}'")
        print(f"  -> Clave Plan Solicitado: '{data.get('ClavePlanSolicitado')}'")
        print("------------------------------------------------\n")
        # === FIN DEL LOG ===
        
        sql_query = """
            UPDATE ConvalidacionProcesos SET
                NombreDestinatario = ?, CargoDestinatario = ?, NombreAlumno = ?, NumeroControl = ?,
                Semestre = ?, InstitutoProcedencia = ?, CarreraOrigen = ?, ClavePlanOrigen = ?,
                CarreraSolicitada = ?, ClavePlanSolicitado = ?
            WHERE ConvalidacionID = ?;
        """
        
        cursor.execute(sql_query,
            data.get("NombreDestinatario"), data.get("CargoDestinatario"), data.get("NombreAlumno"),
            data.get("NumeroControl"), semestre, data.get("InstitutoProcedencia"),
            data.get("CarreraOrigen"), data.get("ClavePlanOrigen"), data.get("CarreraSolicitada"),
            data.get("ClavePlanSolicitado"), convalidacion_id)

        conn.commit()
        return True, "Datos actualizados correctamente."

    except Exception as e:
        conn.rollback()
        print(f"Error al actualizar datos manualmente: {e}")
        return False, "Ocurrió un error inesperado en la base de datos."
    finally:
        if conn:
            conn.close()

# === Extraccion de historial Academico ===

def extract_materias_from_historial(file_stream):
    """
    Procesa un PDF de historial académico interno (TecNM) para extraer la lista de materias.
    Utiliza la lógica original basada en índices de columna y filtros probados.
    Extrae Clave (0), Nombre (2) y Calificación (3).
    """
    materias_extraidas = []
    try:
        file_stream.seek(0)
        with pdfplumber.open(io.BytesIO(file_stream.read())) as pdf:
            all_subjects = []
            for page in pdf.pages:
                tables = page.extract_tables()
                if tables:
                    for table in tables:
                        for row in table:
                            # --- LÓGICA ORIGINAL PARA FILTRAR MATERIAS ---
                            # Verifica longitud >= 4, clave (0) válida, calificación (3) es número.
                            if len(row) >= 4 and \
                               row[0] and isinstance(row[0], str) and \
                               row[3] and str(row[3]).strip().isdigit():
                                
                                clave = row[0].replace('\n', '').strip()
                                # Verificación robusta del formato de clave
                                if not re.match(r'^[A-Z]{2,4}-?\d{2,4}$', clave):
                                    continue # Saltar si no parece clave

                                nombre = row[2].replace('\n', ' ').strip() if row[2] else "Nombre no encontrado"
                                try:
                                    calificacion = int(str(row[3]).strip())
                                except ValueError:
                                    continue # Saltar si la calificación no es convertible a entero

                                subject = {
                                    "clave": clave,
                                    "nombre": nombre,
                                    "calificacion": calificacion
                                }
                                all_subjects.append(subject)
            
            materias_extraidas = all_subjects

    except Exception as e:
        print(f"Error EXCEPCIÓN en extract_materias_from_historial: {e}")
        return [] 
        
    if not materias_extraidas:
        print("ADVERTENCIA: extract_materias_from_historial no encontró ninguna materia válida.")
        
    return materias_extraidas

# En services/convalidaciones_service.py

def get_historial_documents(convalidacion_id):
    """
    (NUEVA) Obtiene la lista de todos los documentos de 
    historial académico asociados a un proceso.
    """
    conn = get_db_connection()
    if conn is None: return []

    try:
        cursor = conn.cursor()
        sql = """
            SELECT DocumentoID, NombreArchivoOriginal, FechaCarga
            FROM ConvalidacionDocumentos
            WHERE ConvalidacionID = ? AND TipoDocumento = 'HistorialAcademico'
            ORDER BY FechaCarga DESC;
        """
        cursor.execute(sql, convalidacion_id)
        documentos = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        return documentos
    except pyodbc.Error as ex:
        print(f"Error al obtener lista de historiales: {ex}")
        return []
    finally:
        if conn: conn.close()


def get_materias_for_document(documento_id, page=1, per_page=10):
    """
    (NUEVA) Obtiene la lista paginada de materias para UN 
    documento de historial específico.
    """
    conn = get_db_connection()
    if conn is None: return {'materias': [], 'total': 0}

    offset = (page - 1) * per_page

    try:
        cursor = conn.cursor()

        # Contar total de materias para ESTE DOCUMENTO
        count_sql = "SELECT COUNT(*) FROM ConvalidacionMaterias WHERE DocumentoID = ?;"
        cursor.execute(count_sql, documento_id)
        total_materias = cursor.fetchone()[0]

        # Obtener la página de materias para ESTE DOCUMENTO
        sql = """
            SELECT MateriaID, ClaveMateria, NombreMateria, Calificacion 
            FROM ConvalidacionMaterias 
            WHERE DocumentoID = ? 
            ORDER BY MateriaID
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """
        cursor.execute(sql, documento_id, offset, per_page)
        materias = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        
        return {'materias': materias, 'total': total_materias}
    except pyodbc.Error as ex:
        print(f"Error al obtener materias paginadas por documento: {ex}")
        return {'materias': [], 'total': 0}
    finally:
        if conn: conn.close()


# === FUNCIÓN PRINCIPAL PARA EL PASO 2 ===
# En services/convalidaciones_service.py

# En services/convalidaciones_service.py

# --- guardado y extracion de materias ---
def save_historial_and_extract_materias(convalidacion_id, file, upload_folder):
    """
    (Versión 2.0) Guarda un NUEVO historial, extrae materias, y las guarda
    vinculadas al NUEVO DocumentoID creado.
    """
    if not file or file.filename == '':
        return False, "No se seleccionó ningún archivo de historial.", None

    conn = get_db_connection()
    if conn is None: 
        return False, "Error de conexión.", None

    save_path = None 
    try:
        cursor = conn.cursor()

        # 1. Guardar archivo en el disco (sin cambios)
        original_filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
        save_path = os.path.join(upload_folder, unique_filename) 
        file.seek(0)
        file.save(save_path)
        relative_path = os.path.join('uploads_convalidaciones', unique_filename)

        # 2. Registrar el NUEVO documento y OBTENER SU ID
        # ¡Ya no borramos el anterior!
        # Usamos 'OUTPUT Inserted.DocumentoID' para capturar el ID
        doc_insert_query = """
            INSERT INTO ConvalidacionDocumentos
                (ConvalidacionID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo)
            OUTPUT Inserted.DocumentoID
            VALUES (?, 'HistorialAcademico', ?, ?, ?);
        """
        # Capturamos el ID que la BD acaba de crear
        nuevo_documento_id = cursor.execute(doc_insert_query, 
            convalidacion_id, original_filename, unique_filename, relative_path
        ).fetchone()[0]

        # 3. Extraer materias del archivo (sin cambios)
        file.seek(0) 
        materias_extraidas = extract_materias_from_historial(file) 

        if not materias_extraidas:
            print(f"Advertencia: No se extrajeron materias del historial (DocID: {nuevo_documento_id})")

        # 4. Guardar materias nuevas (¡YA NO BORRAMOS LAS ANTIGUAS!)
        if materias_extraidas:
            # ¡Añadimos DocumentoID al INSERT!
            insert_materia_sql = """
                INSERT INTO ConvalidacionMaterias 
                    (ConvalidacionID, DocumentoID, ClaveMateria, NombreMateria, Calificacion) 
                VALUES (?, ?, ?, ?, ?);
            """
            # Creamos la tupla con los 5 valores
            materias_para_insertar = [
                (convalidacion_id, nuevo_documento_id, m['clave'], m['nombre'], m['calificacion']) 
                for m in materias_extraidas
            ]
            cursor.executemany(insert_materia_sql, materias_para_insertar)

        # 7. Actualizar el paso del proceso (sin cambios)
        cursor.execute("UPDATE ConvalidacionProcesos SET PasoCompletado = 'HistorialCargado' WHERE ConvalidacionID = ?", convalidacion_id)

        conn.commit()
        # Devolvemos el ID del nuevo documento, será útil
        return True, "Nuevo historial guardado y materias extraídas.", nuevo_documento_id

    except Exception as e:
        conn.rollback()
        print(f"Error en save_historial_and_extract_materias (v2.0): {e}")
        # Borrar el archivo si falló la BD
        if save_path and os.path.exists(save_path): 
            try: os.remove(save_path)
            except Exception as remove_err: print(f"Error al borrar archivo tras fallo: {remove_err}")
        return False, "Ocurrió un error inesperado al procesar el historial.", None
    finally:
        if conn: conn.close()
# --- Limpiar historial ---

def delete_historial_document(documento_id, upload_folder):
    """
    (Versión 2.0) Elimina UN solo documento de historial y su archivo físico.
    La BD se encarga (por ON DELETE CASCADE) de borrar las materias asociadas.
    """
    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión."

    try:
        cursor = conn.cursor()

        # 1. Obtenemos la ruta del archivo ANTES de borrar el registro
        cursor.execute("SELECT RutaArchivo FROM ConvalidacionDocumentos WHERE DocumentoID = ? AND TipoDocumento = 'HistorialAcademico'", documento_id)
        file_to_delete = cursor.fetchone()

        if not file_to_delete:
            return False, "El documento no existe o no es un historial."

        # 2. Borramos el registro del documento.
        # ¡La BD borrará las materias automáticamente!
        cursor.execute("DELETE FROM ConvalidacionDocumentos WHERE DocumentoID = ?", documento_id)
        conn.commit()

        # 3. Borramos el archivo físico
        full_path = os.path.join(upload_folder, os.path.basename(file_to_delete[0]))
        if os.path.exists(full_path):
            os.remove(full_path)
            
        return True, "Documento y materias asociadas eliminados."

    except Exception as e:
        conn.rollback()
        print(f"Error en delete_historial_document: {e}")
        return False, "Error en la base de datos al eliminar."
    finally:
        if conn:
            conn.close()