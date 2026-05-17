import os
import re
import pdfplumber
from database import get_db_connection

def preview_pdf_individual(file, upload_folder):
    """
    Lee un PDF individual y extrae Clave, Nombre y Temas.
    NO guarda en BD, solo retorna datos para confirmación.
    """
    filename = file.filename
    path = os.path.join(upload_folder, filename)
    file.save(path)
    
    try:
        text_content = ""
        topics = []
        
        # 1. Leer PDF
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                extracted = page.extract_text()
                if extracted:
                    text_content += extracted + "\n"
        
        clean_lines = [line.strip() for line in text_content.split('\n') if line.strip()]
        
        # 2. Heurística de Nombre y Clave (Similar a Paso3.py)
        posible_nombre = "Desconocido"
        posible_clave = "???"
        clave_found = False
        nombre_found = False
        
        capturing = False
        
        for i, line in enumerate(clean_lines):
            line_clean = line.strip()
            
            # Busqueda Clave
            if not clave_found and "clave" in line.lower():
                match_clave = re.search(r'clave\s*[:\.]?\s*(\d+)', line, re.IGNORECASE)
                if match_clave:
                    posible_clave = match_clave.group(1)
                    clave_found = True

            # Busqueda Nombre (Asignatura de: ...)
            if not nombre_found and "asignatura de" in line.lower():
                match_nombre = re.search(r'asignatura\s*de:?[\s_]*(.+)', line, re.IGNORECASE)
                if match_nombre:
                    texto_nombre = match_nombre.group(1).strip()
                    if len(texto_nombre) > 3:
                        posible_nombre = texto_nombre
                        nombre_found = True
                
                # A veces el nombre está en la siguiente línea
                if not nombre_found and i + 1 < len(clean_lines):
                    next_line = clean_lines[i+1].strip()
                    if len(next_line) > 3 and not re.match(r'^(clave|semestre|créditos)', next_line, re.IGNORECASE):
                        posible_nombre = next_line
                        nombre_found = True

            # Busqueda Temas
            if re.search(r'^(indice|contenido|temario)', line, re.IGNORECASE):
                 capturing = True
                 continue
            
            if capturing:
                if re.search(r'^(bibliograf|evaluaci|actividades|fuentes)', line, re.IGNORECASE):
                    capturing = False
                    continue 
                
                if re.match(r'^(\d+(\.\d+)*|[IVX]+)\.?\s+\w+', line):
                    topics.append(line)
        
        # Si no encontró nombre en el texto, usar el filename
        if not nombre_found:
             name_no_ext = os.path.splitext(filename)[0]
             posible_nombre = name_no_ext.replace('_', ' ')

        return {
            'success': True,
            'data': {
                'NombreDetectado': posible_nombre,
                'ClaveDetectada': posible_clave,
                'TemasEncontrados': len(topics),
                'ListaTemas': topics[:5], # Preview de los primeros 5
                'filename_temp': filename # Para guardarlo después
            }
        }

    except Exception as e:
        return {'success': False, 'error': str(e)}

def guardar_pdf_individual_bd(data, upload_folder, plan_id):
    """
    Guarda la asignatura y temario en la BD tras la confirmación.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        institucion_id = None
        # Obtener InstitucionID del Plan
        cursor.execute("SELECT InstitucionID FROM PlanesDeEstudio WHERE PlanID = ?", (plan_id,))
        row = cursor.fetchone()
        if row: institucion_id = cursor.fetchone()
        
        if not row:
             return {'success': False, 'error': 'Plan no válido'}
        
        institucion_id = row[0]
        
        # Insertar Asignatura
        cursor.execute("""
            INSERT INTO AsignaturasExternas (InstitucionID, NombreAsignatura, ClaveAsignatura)
            VALUES (?, ?, ?)
        """, (institucion_id, data['nombre_final'], data['clave_final']))
        
        asignatura_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]
        
        # Insertar Reticula
        cursor.execute("INSERT INTO ReticulaExterna (PlanID, AsignaturaExternaID) VALUES (?, ?)", (plan_id, asignatura_id))
        
        # Recuperar Temas del PDF (Re-leer o confiar en lo enviado? Mejor Re-leer para full data)
        # Opcion: El frontend envía solo la confirmación, nosotros re-procesamos rápido O guardamos la lista completa en temp.
        # Para simplificar: Re-procesamos el PDF que ya está en temp.
        
        path = os.path.join(upload_folder, data['filename_temp'])
        
        # ... Lógica de extracción (Repetida o Helper? Deberíamos usar Helper, pero por tiempo Copiaré brevemente)
        text_content = ""
        topics = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                extracted = page.extract_text()
                if extracted: text_content += extracted + "\n"
        
        clean_lines = [line.strip() for line in text_content.split('\n') if line.strip()]
        capturing = False
        for line in clean_lines:
            if re.search(r'^(indice|contenido|temario)', line, re.IGNORECASE):
                 capturing = True
                 continue
            if capturing:
                if re.search(r'^(bibliograf|evaluaci|actividades|fuentes)', line, re.IGNORECASE):
                    capturing = False
                    continue 
                if re.match(r'^(\d+(\.\d+)*|[IVX]+)\.?\s+\w+', line):
                    topics.append(line)
                    
        # Insertar Temas
        for i, topic in enumerate(topics):
            match = re.match(r'^([\d\.]+)\s+(.*)', topic)
            num = match.group(1) if match else str(i+1)
            name = match.group(2) if match else topic
            
            cursor.execute("""
                INSERT INTO TemariosExternos (AsignaturaExternaID, NumeroTema, NombreTema)
                VALUES (?, ?, ?)
            """, (asignatura_id, num, name[:255]))
            
        conn.commit()
        
        # Borrar temp
        if os.path.exists(path): os.remove(path)
            
        return {'success': True}

    except Exception as e:
        conn.rollback()
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()
