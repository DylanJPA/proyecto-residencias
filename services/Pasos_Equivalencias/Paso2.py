import os
import json
import pdfplumber
from google import genai
from database import get_db_connection

# --- CONFIGURACIÓN IA ---
GOOGLE_API_KEY = os.environ.get('GEMINI_API_KEY', 'TU_API_KEY_AQUI')
client = genai.Client(api_key=GOOGLE_API_KEY)
MODEL_NAME = "gemini-flash-latest"

def procesar_historial_con_ia(file, filename_server, upload_folder):
    """
    1. Extrae texto con PDFPlumber.
    2. Lo manda a Gemini.
    3. Retorna la lista de materias limpia.
    """
    path_server = os.path.join(upload_folder, filename_server)
    
    # A. Extraer Texto
    full_text = ""
    try:
        with pdfplumber.open(path_server) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text: full_text += text + "\n"
    except Exception as e:
        return False, f"Error leyendo PDF: {str(e)}", []

    if len(full_text.strip()) < 50:
        return False, "El PDF parece ser una imagen escaneada. Se requiere PDF digital.", []

    
    prompt = f"""
    Analiza este historial académico:
    --- INICIO TEXTO ---
    {full_text}
    --- FIN TEXTO ---
    
    Extrae las materias APROBADAS en formato JSON estricto.
    Reglas:
    - ClaveMateria: Usa el código oficial. Si no hay, pon "S/C".
    - Calificacion: Solo números ENTEROS (0-100 o 0-10). Si es 'AC' o texto, pon 0.
    
    Responde SOLO el JSON con esta estructura:
    [
        {{"ClaveMateria": "LFM101", "NombreMateria": "MATEMATICAS I", "Calificacion": 90}}
    ]
    """

    try:
        response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        texto_limpio = response.text.replace("```json", "").replace("```", "").strip()
        materias = json.loads(texto_limpio)
        return True, "Éxito", materias
    except Exception as e:
        return False, f"Error en IA: {str(e)}", []

def guardar_historial_bd(eq_id, filename_original, filename_server, materias):
    """
    Guarda usando SET NOCOUNT ON para evitar que pyodbc se confunda con el conteo de filas.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Mover archivo a carpeta final
        dest_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias')
        src = os.path.join(dest_folder, 'temp', filename_server)
        dst = os.path.join(dest_folder, filename_server)
        
        if not os.path.exists(dest_folder): os.makedirs(dest_folder)
        
        if os.path.exists(src):
            if os.path.exists(dst): os.remove(dst)
            os.rename(src, dst)

        ruta_db = f"uploads_equivalencias/{filename_server}"

        # 2. Limpiar datos previos
        # --- ESTAS LINEAS SON LAS CULPABLES. COMENTALAS ASÍ: ---
        # cursor.execute("DELETE FROM EquivalenciaMaterias WHERE EquivalenciaID = ?", (eq_id,))
        # cursor.execute("DELETE FROM EquivalenciaDocumentos WHERE EquivalenciaID = ? AND TipoDocumento = 'HistorialAcademico'", (eq_id,))
        # -------------------------------------------------------
        
        # 3. INSERTAR Y RECUPERAR ID (CON SILENCIADOR 'NOCOUNT ON')
        # Esto es vital: 'SET NOCOUNT ON' evita que SQL devuelva el mensaje "1 fila afectada"
        # y permite que Python lea directamente el ID del SELECT SCOPE_IDENTITY.
        sql_insert = """
            SET NOCOUNT ON;
            INSERT INTO EquivalenciaDocumentos (EquivalenciaID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo)
            VALUES (?, 'HistorialAcademico', ?, ?, ?);
            SELECT SCOPE_IDENTITY();
        """
        
        cursor.execute(sql_insert, (eq_id, filename_original, filename_server, ruta_db))
        
        # Ahora fetchone() encontrará el ID directamente sin tropezar con el mensaje de filas
        row = cursor.fetchone()
        
        if not row or row[0] is None:
            # Si aún así falla, buscamos el ID manualmente como respaldo
            print("⚠️ Advertencia: Falló recuperación directa, buscando MAX ID...")
            cursor.execute("SELECT MAX(DocumentoID) FROM EquivalenciaDocumentos")
            row = cursor.fetchone()
            
        nuevo_doc_id = int(row[0])
        print(f"✅ Documento guardado exitosamente. ID: {nuevo_doc_id}")

        # 4. INSERTAR MATERIAS
        for m in materias:
            # Limpieza de datos
            calif_raw = m.get('Calificacion', 0)
            calif = 0
            try:
                calif = int(float(str(calif_raw)))
            except:
                calif = 0 

            clave = str(m.get('ClaveMateria', 'S/C'))[:50]
            nombre = str(m.get('NombreMateria', 'Desconocida'))[:255]

            cursor.execute("""
                INSERT INTO EquivalenciaMaterias (EquivalenciaID, DocumentoID, ClaveMateria, NombreMateria, Calificacion)
                VALUES (?, ?, ?, ?, ?)
            """, (eq_id, nuevo_doc_id, clave, nombre, calif))

        # 5. Actualizar estado
        cursor.execute("UPDATE EquivalenciaProcesos SET PasoCompletado = 'HistorialCargado' WHERE EquivalenciaID = ?", (eq_id,))
        
        conn.commit()
        return True, "Guardado correctamente"

    except Exception as e:
        conn.rollback()
        print(f"❌ ERROR SQL: {e}") 
        return False, f"Error BD: {str(e)}"
    finally:
        conn.close()