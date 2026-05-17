import os
import uuid
from werkzeug.utils import secure_filename
from database import get_db_connection
import re
from collections import Counter
import math
import difflib
import unicodedata

# --- Lógica de Negocio Paso 3 ---

def verificar_datos_institucion_plan(equivalencia_id):
    """
    Verifica si la institución y el plan de estudio ya existen y están completos.
    Retorna un diccionario con el estado.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Obtener datos básicos de la equivalencia (Institución de Procedencia)
        cursor.execute("SELECT InstitutoProcedencia, CarreraOrigen, ClavePlanOrigen FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
        row = cursor.fetchone()
        if not row:
            return {'success': False, 'error': 'Equivalencia no encontrada'}
            
        nombre_institucion = row[0]
        nombre_carrera = row[1]
        clave_plan_origen = row[2]
        
        # 2. Buscar Institución
        cursor.execute("SELECT InstitucionID FROM Instituciones WHERE NombreInstitucion = ?", (nombre_institucion,))
        inst_row = cursor.fetchone()
        
        datos = {
            'InstitucionExiste': False,
            'InstitucionID': None,
            'PlanExiste': False,
            'PlanID': None,
            'AsignaturasCargadas': False,
            'TemariosCargados': False,
            # Contexto para prellenado
            'NombreInstitucion': nombre_institucion,
            'NombreCarreraPre': nombre_carrera,
            'ClavePlanPre': clave_plan_origen
        }
        
        if inst_row:
            datos['InstitucionExiste'] = True
            datos['InstitucionID'] = inst_row[0]
            
            # 3. Buscar Plan de Estudio 
            cursor.execute("SELECT PlanID FROM PlanesDeEstudio WHERE InstitucionID = ? AND NombreCarrera LIKE ?", (datos['InstitucionID'], f"%{nombre_carrera}%"))
            plan_row = cursor.fetchone()
            
            if plan_row:
                datos['PlanExiste'] = True
                datos['PlanID'] = plan_row[0]
                
                # 4. Verificar si tiene Asignaturas y Temarios Externos
                cursor.execute("SELECT COUNT(*) FROM ReticulaExterna WHERE PlanID = ?", (datos['PlanID'],))
                count_asignaturas = cursor.fetchone()[0]
                
                if count_asignaturas > 0:
                    datos['AsignaturasCargadas'] = True
                    
                    cursor.execute("""
                        SELECT COUNT(*) 
                        FROM TemariosExternos t
                        JOIN ReticulaExterna r ON t.AsignaturaExternaID = r.AsignaturaExternaID
                        WHERE r.PlanID = ?
                    """, (datos['PlanID'],))
                    count_temarios = cursor.fetchone()[0]
                    
                    if count_temarios > 0:
                        datos['TemariosCargados'] = True

        # 5. Verificar si YA EXISTE un analisis previo (para mostrar resultados directamente)
        cursor.execute("SELECT COUNT(*) FROM EquivalenciaMaterias WHERE EquivalenciaID = ? AND MetodoAnalisis IS NOT NULL", (equivalencia_id,))
        count_analisis = cursor.fetchone()[0]
        datos['AnalisisRealizado'] = (count_analisis > 0)

        return {'success': True, 'data': datos}
            
    except Exception as e:
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()

def registrar_plan_estudio(equivalencia_id, clave_plan, nombre_plan, cct_institucion=None):
    """
    Registra el plan de estudio si no existe.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Obtener nombre inst de la equivalencia
        cursor.execute("SELECT InstitutoProcedencia, CarreraOrigen FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
        row = cursor.fetchone()
        nombre_institucion = row[0]
        
        # 2. Buscar o Crear Institución
        cursor.execute("SELECT InstitucionID FROM Instituciones WHERE NombreInstitucion = ?", (nombre_institucion,))
        inst_row = cursor.fetchone()
        
        if inst_row:
            institucion_id = inst_row[0]
        else:
            cursor.execute("INSERT INTO Instituciones (NombreInstitucion, CCT) VALUES (?, ?)", (nombre_institucion, cct_institucion))
            institucion_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]
            
        # 3. Crear Plan
        cursor.execute("INSERT INTO PlanesDeEstudio (InstitucionID, ClavePlan, NombreCarrera) VALUES (?, ?, ?)", 
                       (institucion_id, clave_plan, nombre_plan))
        plan_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]
        
        conn.commit()
        return {'success': True, 'PlanID': plan_id}
        
    except Exception as e:
        conn.rollback()
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()

def analizar_contenido_zip(file, upload_folder):
    """
    Simula el procesamiento del ZIP sin guardar en BD.
    Retorna la lista de materias detectadas para validación del usuario.
    """
    import zipfile
    import rarfile
    import pdfplumber
    import shutil
    import json

    rarfile.UNRAR_TOOL = r"C:\Program Files\WinRAR\UnRAR.exe" 

    report = {'found': [], 'warnings': [], 'error': []}
    extracted_data = [] # Lista de objetos {clave, nombre, temas, filename}
    
    filename = secure_filename(file.filename)
    file_ext = os.path.splitext(filename)[1].lower()
    
    archive_path = os.path.join(upload_folder, filename)
    extract_path = os.path.join(upload_folder, f"extract_{uuid.uuid4().hex}")
    
    try:
        file.save(archive_path)
        
        try:
            if file_ext == '.zip':
                if not zipfile.is_zipfile(archive_path):
                    raise ValueError("El archivo tiene extensión .zip pero no es un ZIP válido.")
                with zipfile.ZipFile(archive_path, 'r') as zf:
                    zf.extractall(extract_path)
                    
            elif file_ext == '.rar':
                if not rarfile.is_rarfile(archive_path):
                    raise ValueError("El archivo tiene extensión .rar pero no es un RAR válido.")
                with rarfile.RarFile(archive_path, 'r') as rf:
                    rf.extractall(extract_path)
            else:
                return {'success': False, 'error': 'Formato no soportado. Solo se aceptan .zip y .rar'}

        except (zipfile.BadZipFile, rarfile.NotRarFile) as e:
            return {'success': False, 'error': 'El archivo está dañado o no es un formato válido.'}
        except Exception as e:
            if "rar" in str(e).lower() and "found" in str(e).lower():
                return {'success': False, 'error': 'Error de configuración en el servidor: No se encontró UnRAR.'}
            return {'success': False, 'error': f"Error al descomprimir: {str(e)}"}
            
        pdf_files = []
        for root, dirs, files in os.walk(extract_path):
            for f in files:
                if f.lower().endswith('.pdf'):
                    pdf_files.append(os.path.join(root, f))
        
        if not pdf_files:
            return {'success': False, 'error': 'No se encontraron archivos PDF dentro del comprimido.'}

        for filepath in pdf_files:
            file_name = os.path.basename(filepath)
            name_no_ext = os.path.splitext(file_name)[0]
            
            posible_nombre = name_no_ext
            # FIX: Default clave logic if regex fails (take first word if digit, else empty)
            posible_clave = ""
            clave_from_filename = False
            
            # --- FIX REGEX: Permitir espacios como separador (Ej: "1104 Bioquimica") ---
            match_filename = re.match(r'^(\d+)[\s\-_]+(.*)', name_no_ext)
            if match_filename:
                posible_clave = match_filename.group(1).strip()
                posible_nombre = match_filename.group(2).replace('_', ' ').strip()
                clave_from_filename = True
            else:
                 # Fallback: Si empieza con digitos pero sin separador claro, intentamos separar
                 match_loose = re.match(r'^(\d+)\s*(.*)', name_no_ext)
                 if match_loose:
                     # Solo si los digitos son 3 o 4 (claves comunes)
                     if 3 <= len(match_loose.group(1)) <= 5: 
                         posible_clave = match_loose.group(1).strip()
                         posible_nombre = match_loose.group(2).strip()
                     else:
                        posible_nombre = name_no_ext.replace('_', ' ').strip()
                 else:
                     posible_nombre = name_no_ext.replace('_', ' ').replace('-', ' ').strip()

            text_content = ""
            topics = []
            
            try:
                with pdfplumber.open(filepath) as pdf:
                    for page in pdf.pages:
                        extracted = page.extract_text()
                        if extracted:
                            text_content += extracted + "\n"
                            
                clean_lines = [line.strip() for line in text_content.split('\n') if line.strip()]
                
                capturing = False
                nombre_encontrado_en_pdf = False
                
                for i, line in enumerate(clean_lines):
                    line_clean = line.strip()
                    
                    if not clave_from_filename and "clave" in line.lower():
                        match_clave = re.search(r'clave\s*[:\.]?\s*(\d+)', line, re.IGNORECASE)
                        if match_clave:
                            posible_clave = match_clave.group(1)

                    if not nombre_encontrado_en_pdf and "asignatura de" in line.lower():
                        match_nombre = re.search(r'asignatura\s*de:?[\s_]*(.+)', line, re.IGNORECASE)
                        if match_nombre:
                            texto_nombre = match_nombre.group(1).strip()
                            if len(texto_nombre) > 3:
                                posible_nombre = texto_nombre
                                nombre_encontrado_en_pdf = True
                        
                        if not nombre_encontrado_en_pdf and i + 1 < len(clean_lines):
                            next_line = clean_lines[i+1].strip()
                            if len(next_line) > 3 and not re.match(r'^(clave|semestre|créditos|tipo|modalidad)', next_line, re.IGNORECASE):
                                posible_nombre = next_line
                                nombre_encontrado_en_pdf = True

                    if re.search(r'^(indice|contenido|temario)', line, re.IGNORECASE):
                         capturing = True
                         continue
                    
                    if capturing:
                        if re.search(r'^(bibliograf|evaluaci|actividades|fuentes)', line, re.IGNORECASE):
                            capturing = False
                            continue 
                        
                        if re.match(r'^(\d+(\.\d+)*|[IVX]+)\.?\s+\w+', line):
                            topics.append(line)
                
                # --- FIX NAME DUPLICATION ---
                # Si el nombre empieza con la clave, la quitamos.
                if posible_clave and posible_nombre.startswith(posible_clave):
                    posible_nombre = posible_nombre[len(posible_clave):].strip()
                    # Limpiar separadores residuales
                    posible_nombre = re.sub(r'^[\s\-_:\.]+', '', posible_nombre)

                # Guardar objeto extraido
                extracted_data.append({
                    'filename': file_name,
                    'clave': posible_clave,
                    'nombre': posible_nombre,
                    'temas': topics
                })
                
                report['found'].append(f"{posible_nombre} ({len(topics)} temas)")

            except Exception as e:
                report['warnings'].append(f"No se pudo leer {file_name}: {str(e)}")

        return {'success': True, 'report': report, 'data': extracted_data}

    except Exception as e:
        msg = str(e)
        if "is not a zip file" in msg: msg = "El archivo no es un ZIP válido."
        return {'success': False, 'error': msg}
    finally:
        if os.path.exists(extract_path):
            shutil.rmtree(extract_path)
        if os.path.exists(archive_path):
            os.remove(archive_path)

def guardar_temarios_confirmados(plan_id, institucion_id, lista_asignaturas):
    """
    Recibe la lista de asignaturas VALIDADA por el usuario (tras previsualización)
    y la guarda finalmente en la BD.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        count_inserted = 0
        
        for item in lista_asignaturas:
            nombre = item.get('nombre')
            clave = item.get('clave')
            temas = item.get('temas', [])
            
            # 1. Buscar o Crear Asignatura Externa
            cursor.execute("""
                SELECT AsignaturaExternaID FROM AsignaturasExternas 
                WHERE InstitucionID = ? AND NombreAsignatura = ?
            """, (institucion_id, nombre))
            
            row_asig = cursor.fetchone()
            
            if row_asig:
                asignatura_externa_id = row_asig[0]
                # Update clave if missing?
                if clave:
                     cursor.execute("UPDATE AsignaturasExternas SET ClaveAsignatura = ? WHERE AsignaturaExternaID = ?", (clave, asignatura_externa_id))
            else:
                cursor.execute("""
                    INSERT INTO AsignaturasExternas (InstitucionID, NombreAsignatura, ClaveAsignatura)
                    VALUES (?, ?, ?)
                """, (institucion_id, nombre, clave))
                asignatura_externa_id = cursor.execute("SELECT @@IDENTITY").fetchone()[0]
            
            # 2. Vincular con el Plan (ReticulaExterna)
            cursor.execute("SELECT * FROM ReticulaExterna WHERE PlanID = ? AND AsignaturaExternaID = ?", (plan_id, asignatura_externa_id))
            if not cursor.fetchone():
                cursor.execute("INSERT INTO ReticulaExterna (PlanID, AsignaturaExternaID) VALUES (?, ?)", (plan_id, asignatura_externa_id))
            
            # 3. Guardar Temarios
            if temas:
                # Limpiar anteriores
                cursor.execute("DELETE FROM TemariosExternos WHERE AsignaturaExternaID = ?", (asignatura_externa_id,))
                
                for i, topic in enumerate(temas):
                    match = re.match(r'^([\d\.]+)\s+(.*)', topic)
                    num = match.group(1) if match else str(i+1)
                    name = match.group(2) if match else topic
                    
                    cursor.execute("""
                        INSERT INTO TemariosExternos (AsignaturaExternaID, NumeroTema, NombreTema)
                        VALUES (?, ?, ?)
                    """, (asignatura_externa_id, num, name[:255])) 
            
            count_inserted += 1
            
        conn.commit()
        return {'success': True, 'inserted': count_inserted}
        
    except Exception as e:
        conn.rollback()
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()


def calculate_cosine_similarity(text1, text2):
    """
    Calcula similitud coseno entre dos textos (bag of words).
    Retorna porcentaje 0-100.
    """
    if not text1 or not text2:
        return 0.0

    def get_tokens(text):
        clean = remove_accents(text)
        return re.findall(r'\w{4,}', clean.lower()) 

    tokens1 = get_tokens(text1)
    tokens2 = get_tokens(text2)

    if not tokens1 or not tokens2:
        return 0.0

    vec1 = Counter(tokens1)
    vec2 = Counter(tokens2)

    intersection = set(vec1.keys()) & set(vec2.keys())
    numerator = sum([vec1[x] * vec2[x] for x in intersection])

    sum1 = sum([vec1[x]**2 for x in vec1.keys()])
    sum2 = sum([vec2[x]**2 for x in vec2.keys()])
    denominator = math.sqrt(sum1) * math.sqrt(sum2)

    if denominator == 0:
        return 0.0
    
    return (numerator / denominator) * 100.0

def remove_accents(input_str):
    if not input_str:
        return ""
    nfkd_form = unicodedata.normalize('NFKD', input_str)
    return "".join([c for c in nfkd_form if not unicodedata.combining(c)])

def calculate_keyword_overlap(name1, name2):
    """
    Calcula si hay coincidencia de palabras clave significativas (Set Intersection).
    Retorna True si comparten al menos una palabra significativa (len > 3),
    ignorando stop words academicas y acentos.
    """
    if not name1 or not name2:
        return False

    STOP_WORDS = {
        'DE', 'LA', 'EL', 'LOS', 'LAS', 'EN', 'Y', 'A', 'DEL', 'AL', 'POR', 'PARA',
        'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII',
        'TALLER', 'LABORATORIO', 'SEMINARIO', 'FUNDAMENTOS', 'INTRODUCCION', 
        'TEMAS', 'SELECTOS', 'APLICACIONES', 'PRINCIPIOS', 'BASICO', 'AVANZADO',
        'GENERAL', 'INTEGRAL', 'ANALISIS', 'EVALUACION', 'SUSTENTABLE',
        'GESTION', 'PROYECTO', 'INVESTIGACION', 'INGENIERIA'
    }
    
    def tokenize(text):
        # Normalize accents first, then upper
        clean_text = remove_accents(text).upper()
        tokens = re.findall(r'\w+', clean_text)
        return {t for t in tokens if t not in STOP_WORDS and len(t) > 3}

    set1 = tokenize(name1)
    set2 = tokenize(name2)
    
    return len(set1.intersection(set2)) > 0

def calculate_coverage_score(text_source, text_dest):
    """
    Calcula qué porcentaje del vector Destino está cubierto por el origen.
    No penaliza si el origen tiene información extra.
    """
    if not text_source or not text_dest:
        return 0.0

    def get_tokens(text):
        # Normalizamos acentos para evitar mismatch "Ética" vs "Etica"
        clean = remove_accents(text)
        return re.findall(r'\w{4,}', clean.lower()) 

    tokens_src = get_tokens(text_source)
    tokens_dest = get_tokens(text_dest)

    if not tokens_src or not tokens_dest:
        return 0.0

    vec_src = Counter(tokens_src)
    vec_dest = Counter(tokens_dest) 

    intersection = set(vec_src.keys()) & set(vec_dest.keys())
    
    matched_weight = sum([min(vec_src[x], vec_dest[x]) for x in intersection])
    total_dest_weight = sum(vec_dest.values())
    
    # DEBUG PRINT
    # print(f"DEBUG COVERAGE: Matched={matched_weight}, Total={total_dest_weight}")
    
    if total_dest_weight == 0:
        return 0.0
        
    raw_percentage = (matched_weight / total_dest_weight) * 100.0
    return min(raw_percentage, 100.0)

def realizar_analisis_equivalencia(equivalencia_id):
    """
    1. Fase Rápida: Filtra las top 5 materias candidato usando blobs de texto.
    2. Fase Detallada: Analiza item por item solo en las finalistas.
    Revive la velocidad instantánea.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # 1. Obtener datos de la Equivalencia (Plan Destino)
        cursor.execute("""
            SELECT ClavePlanSolicitado, CarreraSolicitada 
            FROM EquivalenciaProcesos 
            WHERE EquivalenciaID = ?
        """, (equivalencia_id,))
        
        proc_row = cursor.fetchone()

        # LIMPIEZA PREVIA DE GRUPOS
        cursor.execute("DELETE FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ?", (equivalencia_id,))
        
        if not proc_row:
             return {'success': False, 'error': 'Proceso no encontrado'}
        
        clave_plan_solicitado = proc_row[0]
        
        cursor.execute("SELECT PlanID FROM PlanesDeEstudio WHERE ClavePlan = ?", (clave_plan_solicitado,))
        plan_dest_row = cursor.fetchone()
        
        if not plan_dest_row:
             return {'success': False, 'error': f'El Plan Solicitado "{clave_plan_solicitado}" NO existe en la BD.'}
             
        plan_id_destino = plan_dest_row[0]

        # 2. Cargar Materias Destino (TESCO) - Precarga Optimizada
        materias_destino = {}
        
        cursor.execute("""
            SELECT a.AsignaturaID, a.NombreAsignatura, a.ClaveAsignatura, t.NombreTema, t.TemaID 
            FROM Asignaturas a
            JOIN Reticula r ON a.AsignaturaID = r.AsignaturaID
            LEFT JOIN Temario t ON a.AsignaturaID = t.AsignaturaID
            WHERE r.PlanID = ?
        """, (plan_id_destino,))
        
        rows_destino = cursor.fetchall()
        for aid, aname, aclave, tema_nombre, tema_id in rows_destino:
            if aid not in materias_destino:
                # 'texto_blob' para filtrado rápido, 'temas' para detalle
                materias_destino[aid] = { 'nombre': aname, 'clave': aclave, 'temas': [], 'texto_blob': str(aname) } 
            if tema_nombre:
                clean_tema = str(tema_nombre).strip()
                # CORRECCIÓN: Evitar duplicados si la BD está sucia
                # Guardamos objeto completo {id, nombre}
                exists = any(t['nombre'] == clean_tema for t in materias_destino[aid]['temas'])
                if not exists:
                    materias_destino[aid]['temas'].append({'id': tema_id, 'nombre': clean_tema})
                    materias_destino[aid]['texto_blob'] += " " + clean_tema

        # 3. Obtener Materias Origen (Alumno)
        cursor.execute("""
            SELECT MateriaID, ClaveMateria, NombreMateria, Calificacion 
            FROM EquivalenciaMaterias 
            WHERE EquivalenciaID = ?
        """, (equivalencia_id,))
        materias_origen = cursor.fetchall()

        # updated_count = 0  <-- Moved to final phase
        pre_results = []
        lista_resultados = []
        
        for m_id, m_clave, m_nombre, m_calif in materias_origen:
            # 4. Buscar Contenido Externo
            cursor.execute("""
                SELECT ae.AsignaturaExternaID 
                FROM AsignaturasExternas ae
                WHERE ae.ClaveAsignatura = ?
            """, (m_clave,)) 
            ae_row = cursor.fetchone()
            
            if not ae_row:
                 cursor.execute("SELECT AsignaturaExternaID FROM AsignaturasExternas WHERE NombreAsignatura = ?", (m_nombre,))
                 ae_row = cursor.fetchone()
            
            source_items = []
            texto_origen_blob = str(m_nombre)
            
            # --- VALIDACIÓN DE EXISTENCIA EN BD ---
            if not ae_row:
                # Si no existe en la BD externa, es una "Materia Fantasma"
                # Solo permitimos si YA fue validada manualmente (Estatus != Pendiente/Rechazado incial?)
                # Por ahora, simplemente la marcamos como No Registrada
                pre_results.append({
                    'MateriaID': m_id,
                    'ClaveMateria': m_clave,
                    'NombreMateria': m_nombre,
                    'Calificacion': m_calif,
                    'PropuestaID': None,
                    'PropuestaClave': '',
                    'PropuestaNombre': 'Sin Registro en BD',
                    'TemarioOrigenBlob': '',
                    'TemarioDestinoNombre': '',
                    'Detalles': [],
                    'Porcentaje': 0,
                    'Estatus': 'No_Registrada', # Nuevo Estatus
                    'Nota': 'Requiere carga de temario (PDF)'
                })
                continue
            
            # Si existe, recuperamos su ID y temas
            ae_id = ae_row[0]
            
            source_items = []
            texto_origen_blob = str(m_nombre)
            
            cursor.execute("SELECT NombreTema FROM TemariosExternos WHERE AsignaturaExternaID = ?", (ae_id,))
            temas_ext = cursor.fetchall()
                
            raw_rows = [t[0].strip() for t in temas_ext if t[0]]
            for r in raw_rows:
                if len(r) > 100 and '\n' in r:
                        parts = [x.strip() for x in r.split('\n') if len(x.strip()) > 5]
                        source_items.extend(parts)
                elif len(r) > 2:
                        source_items.append(r)
                
            if not source_items and raw_rows:
                    source_items = raw_rows
                    
            texto_origen_blob += " " + " ".join(raw_rows)
            
            if not source_items:
                 source_items = [m_nombre] 

            # --- FASE 1: FILTRADO RÁPIDO (Heurística Top 15) ---
            candidates = []
            
            # Normalizar nombre origen para comparacion
            norm_name_src = m_nombre.upper().strip()

            for dest_id, dest_obj in materias_destino.items():
                # Comparacion Blob vs Blob (Muy rapida)
                c_blob_score = calculate_cosine_similarity(texto_origen_blob, dest_obj['texto_blob'])
                
                # Comparacion Nombre vs Nombre (SequenceMatcher es mejor para titulos)
                norm_name_dest = dest_obj['nombre'].upper().strip()
                name_sim = difflib.SequenceMatcher(None, norm_name_src, norm_name_dest).ratio()
                
                # Comparacion Palabras Clave (Keyword Overlap)
                has_keyword = calculate_keyword_overlap(m_nombre, dest_obj['nombre'])
                keyword_boost = 60.0 if has_keyword else 0.0 

                # Estrategia Híbrida:
                # Si el nombre es muy similar (>70%) O hay coincidencia de palabras clave,
                # le damos peso para asegurar que entre al Top 15.
                final_heuristic_score = max(c_blob_score, name_sim * 100, keyword_boost) 
                
                if final_heuristic_score > 0.0:
                    candidates.append((final_heuristic_score, dest_id, name_sim * 100, has_keyword)) # Guardamos tambien score nombre y keyword
            
            # Ordenar por score descendente
            candidates.sort(key=lambda x: x[0], reverse=True)
            top_candidates = candidates[:15]
            
            # --- FASE 2: ANÁLISIS DETALLADO (Item vs Item) solo en Top Candidates ---
            best_match_id = None
            best_score = 0
            best_name_score = 0
            best_keyword_match = False
            best_match_name = ""
            best_match_clave = ""
            best_detalles = []
            
            # Si no hay candidatos (score < 10), probamos la lógica detallada en NADA (skip)
            
            loop_targets = [c[1] for c in top_candidates] if top_candidates else []
            
            # Mapeo rapido de scores de nombre para usar en el loop
            name_scores_map = {c[1]: c[2] for c in top_candidates}
            keyword_map = {c[1]: c[3] for c in top_candidates}

            for dest_id in loop_targets:
                dest_obj = materias_destino[dest_id]
                dest_topics = dest_obj['temas'] # Lista de dicts {id, nombre}
                
                # Fallback por si no hay temas (usar nombre asignatura como "tema unico" dummy)
                if not dest_topics: 
                    # Dummy topic without ID (or we could use AsignaturaID logic if needed, but ManualDetalles expects TemaID usually)
                    # For now, if no topics, manual details might be empty or generic.
                    dest_topics = [{'id': None, 'nombre': dest_obj['nombre']}]
                
                current_detalles = []
                sum_scores = 0
                
                for src_item in source_items:
                    best_sub_score = 0
                    best_sub_target_name = "---"
                    best_sub_target_id = None
                    
                    for tgt_obj in dest_topics:
                        if isinstance(tgt_obj, dict):
                            tgt_name = tgt_obj['nombre']
                            tgt_id = tgt_obj['id']
                        else:
                             # Fallback legacy (should not happen with new code)
                             tgt_name = str(tgt_obj)
                             tgt_id = None

                        sim = calculate_cosine_similarity(src_item, tgt_name)
                        if sim > best_sub_score:
                            best_sub_score = sim
                            best_sub_target_name = tgt_name
                            best_sub_target_id = tgt_id
                    
                    current_detalles.append({
                        'src': src_item,
                        'tgt': best_sub_target_name,
                        'tgt_id': best_sub_target_id, # Nuevo campo ID
                        'score': int(best_sub_score)
                    })
                    sum_scores += best_sub_score
                
                avg_score = 0
                if len(source_items) > 0:
                     avg_score = sum_scores / len(source_items)
                
                # Boost final con nombre: 
                # Si el nombre es muy alto, ayudamos al score temario? O lo guardamos aparte?
                # Decisión: Nos guiamos por el score temario para elegir el "mejor candidate dentro del top",
                # PERO si el score temario es bajo, luego usaremos el score nombre para salvarlo.
                
                if avg_score > best_score:
                    best_score = avg_score
                    best_match_id = dest_id
                    best_match_name = dest_obj['nombre']
                    best_match_clave = dest_obj['clave']
                    best_detalles = current_detalles
                    best_name_score = name_scores_map.get(dest_id, 0)
                    best_keyword_match = keyword_map.get(dest_id, False)


            # --- FASE 3: VALIDACIÓN DE CALIDAD ---
            # Si el mejor promedio es muy bajo (ej. < 40%), se considera "Sin Coincidencia".
            # EXCEPCIÓN: Si el NOMBRE tiene una alta similitud (> 65%), lo ACEPTAMOS aunque el temario difiera.
            
            is_valid_match = False
            
            if best_score >= 40:
                is_valid_match = True
            elif best_name_score >= 65: # Excepción por Nombre
                is_valid_match = True
            elif best_keyword_match: # Excepción por Palabra Clave Compartida
                is_valid_match = True
            
            # --- NUEVO FILTRO: PRIORIDAD DE NOMBRE ---
            # Si el nombre NO se parece (<50%) y NO hay keywords compartidas, 
            # exigimos un score de contenido MUY ALTO (>50%) para creerle.
            # Caso contrario: Es basura (ej. Macroeconomía vs Desarrollo Sustentable @ 32%)
            if best_name_score < 50 and not best_keyword_match:
                if best_score < 50:
                    is_valid_match = False
                    # Log para depuración
                    # print(f"Match Descartado por Nombre: {m_nombre} vs {best_match_name} (Score: {best_score}%, Name: {best_name_score}%)")

            if best_score < 20 and not (best_name_score >= 65 or best_keyword_match):
                # FILTRO DE BASURA: Si el score es muy bajo (<20%) y no hay coincidencia de nombre/keyword,
                # descartamos totalmente para evitar agrupaciones sin sentido (Junk Grouping).
                is_valid_match = False
                best_match_id = None # Wipe ID to prevent grouping
                best_match_name = ""
                best_match_clave = ""
                best_detalles = []
                best_score = 0
                estatus = 'Rechazado'
            elif not is_valid_match:
                # NO BORRAMOS EL ID SI ES >= 20% PERO < 40%, PARA PERMITIR INTENTO DE FUSIÓN EN FASE 4
                # best_match_id = None 
                # best_match_name = ""
                # best_match_clave = ""
                # best_detalles = [] # Opcional: limpiar detalles si es rechazado preliminar (COMENTADO PARA VER DETALLES DE FUSIÓN)

                # PERO... Si fue descartado por el FILTRO DE NOMBRE, SÍ borramos el ID para evitar que se fusione
                if best_name_score < 50 and not best_keyword_match:
                     best_match_id = None
                     best_match_name = ""
                     best_detalles = []
                     best_score = 0
                
                try: 
                    with open(r'c:\Users\Dylan\Desktop\proyecto-residencias\debug_paso3.log', 'a') as f:
                        f.write(f"RECHAZADO PERO GUARDADO: {best_score}%, ID {best_match_id}, Detalles: {len(best_detalles)}\n")
                except: pass
                estatus = 'Rechazado'

            # Estatus
            estatus = 'Rechazado' # Default solo si no hay match
            
            if not best_match_id:
                estatus = 'Rechazado'
            elif best_score >= 80.0:
                 estatus = 'Aceptado'
            else:
                 # CUALQUIER COINCIDENCIA (incluso baja) es Pendiente para revisión manual
                 estatus = 'Pendiente' 

            # Regla anterior (descartada por petición de usuario):
            # elif (best_name_score >= 65.0 or best_keyword_match) and best_score > 0:
            #      estatus = 'Pendiente' 

            # -- ALMACENAR EN BUFFER (NO GUARDAR AUN) --
            pre_results.append({
                'MateriaID': m_id,
                'ClaveMateria': m_clave,
                'NombreMateria': m_nombre,
                'Calificacion': m_calif,
                'PropuestaID': best_match_id,
                'PropuestaClave': best_match_clave,
                'PropuestaNombre': best_match_name,
                'TemarioOrigenBlob': texto_origen_blob, # Guardamos el blob completo para la fase de fusion
                'TemarioDestinoNombre': best_match_name,
                'Detalles': best_detalles,
                'Porcentaje': int(best_score),
                'Estatus': estatus
            })

        # --- FASE 4: Agrupación y Combinación (Many-to-One) ---
        # Detectar casos donde varias materias origen apuntan a la misma destino
        
        # 1. Agrupar por PropuestaID (solo si tiene propuesta)
        grupos = {}
        for item in pre_results:
            pid = item['PropuestaID']
            if pid:
                if pid not in grupos: grupos[pid] = []
                grupos[pid].append(item)
        
        # Set para evitar insertar el mismo grupo multiples veces en la BD
        processed_groups_ids = set()
        nuevos_grupos = [] # Inicializar lista para grupos validos
        usados = set() # Inicializar set para seguimiento de materias usadas en fusiones


        # 2. Analizar Grupos
        for pid, miembros in grupos.items():
            if len(miembros) > 1:
                # OPTIMIZACIÓN DE FUSIÓN:
                # Buscar el subconjunto de miembros que maximice el score.
                # A veces un miembro "basura" puede diluir el score promedio (si usamos promedio)
                # o simplemente no aportar nada en Cobertura.
                # Aquí probamos: 
                # 1. Todos juntos.
                # 2. Si el score es bajo, probamos quitando el peor.
                
                # Recuperar objeto destino
                dest_obj = materias_destino[pid]
                dest_id = pid 
                
                # Función helper para calcular score de una lista de miembros
                def get_group_score(m_list):
                    blob = " ".join([m.get('TemarioOrigenBlob', "") for m in m_list])
                    val = int(calculate_coverage_score(blob, dest_obj['texto_blob']))
                    # print(f"DEBUG GROUP SCORE: {val} for {len(m_list)} members")
                    return val

                # Paso A: Calcular score con TODOS
                current_members = miembros[:]
                best_score_combinado = get_group_score(current_members)
                
                # Paso B: Estrategia Greedy "Drop the Worst"
                # Solo intentamos optimizar si el score no es perfecto (< 100)
                if best_score_combinado < 100:
                    changed = True
                    # Limite de intentos para evitar bucles infinitos (aunque sea greedy)
                    # Solo intentamos quitar miembros mientras tengamos > 1
                    while changed and len(current_members) > 1:
                        changed = False
                        worst_idx = -1
                        max_temp_score = best_score_combinado
                        
                        # Probar quitando cada uno
                        for i in range(len(current_members)):
                            temp_list = current_members[:i] + current_members[i+1:]
                            temp_score = get_group_score(temp_list)
                            
                            # Si mejora el score, o se mantiene igual (preferimos grupos más pequeños si es igual? No, mejor grandes cobertura)
                            # Solo quitamos si MEJORA sustancialmente o si el diff es positivo y el elemento era muy malo?
                            # El usuario dice: "enfocarse en cumplir el mejor porcentaje posible... aunque eso implique descartar materias"
                            
                            if temp_score > max_temp_score:
                                max_temp_score = temp_score
                                worst_idx = i
                        
                        if worst_idx != -1:
                            # Encontramos una mejora al quitar a alguien.
                            removed_item = current_members.pop(worst_idx)
                            best_score_combinado = max_temp_score
                            changed = True
                            # El item 'removed_item' queda fuera de 'current_members'. 
                            # Como 'miembros' (externo loop) itera sobre items YA pre-asignados a esta propuesta,
                            # estos items huerfanos simplemente mantendran su Estatus/Score individual original (del Loop FASE 2).
                            # Esto es correcto: si no ayudan al grupo, mejor que se defiendan solos.

                # Usamos la lista optimizada
                # IMPORTANTE: Actualizar la lista 'miembros' del bucle principal SOLO si validamos la fusión después.
                # Pero necesitamos los datos para validación.
                
                miembros_candidatos = current_members
                score_combinado = best_score_combinado
                
                # --- VALIDACIÓN DE COHERENCIA DEL GRUPO ---
                es_fusion_valida = False
                
                if score_combinado >= 20:
                    es_fusion_valida = True
                elif score_combinado >= 10:
                    t_src_names = " ".join([m['NombreMateria'] for m in miembros_candidatos])
                    if calculate_keyword_overlap(t_src_names, dest_obj['nombre']):
                        es_fusion_valida = True
                
                if not es_fusion_valida:
                        for m_check in miembros_candidatos:
                            sim_name = difflib.SequenceMatcher(None, m_check['NombreMateria'].upper(), dest_obj['nombre'].upper()).ratio()
                            if sim_name > 0.85: 
                                es_fusion_valida = True
                                break

                if es_fusion_valida and len(miembros_candidatos) > 1: 
                    # Confirmamos la optimización
                    miembros = miembros_candidatos



                    if es_fusion_valida:
                        # --- GENERAR DETALLES VISUALES SOLO SI ES VALIDO ---
                        header_detalles = []
                        
                        # CALCULAR APORTES INDIVIDUALES (Para el Header)
                        total_individual_sum = 0
                        member_raw_scores = {}
                        
                        for m in miembros:
                             ind_blob = m.get('TemarioOrigenBlob', "")
                             raw_score = calculate_coverage_score(ind_blob, dest_obj['texto_blob'])
                             member_raw_scores[m['MateriaID']] = raw_score
                             total_individual_sum += raw_score
                        
                        # CONSTRUIR HEADER CON DETALLE DE PORCENTAJES
                        header_parts = []
                        for m in miembros:
                            raw = member_raw_scores.get(m['MateriaID'], 0)
                            contrib = 0
                            if total_individual_sum > 0:
                                contribution_ratio = (raw / total_individual_sum)
                                contrib = score_combinado * contribution_ratio
                            else:
                                contrib = score_combinado / len(miembros)
                            
                            header_parts.append(f"{m['NombreMateria']} ({contrib:.1f}%)")
                            
                        header_text = "Fusión: " + ", ".join(header_parts)

                        # 1. Header con el total
                        header_detalles.append({
                            'src': header_text,
                            'tgt': dest_obj['nombre'],
                            'score': score_combinado,
                            'tgt_id': dest_id,
                            'is_meta': True
                        })
                        
                        # 3. Asignar detalles a cada miembro
                        for m in miembros:
                            try:
                                # Ya no agregamos el row redundante de "APORTE INDIVIDUAL AJUSTADO"
                                # Combinar: [Header Global] + [Detalles Originales]
                                detalles_finales = header_detalles + m.get('Detalles', [])
                                m['Detalles'] = detalles_finales

                            except Exception as e: 
                                pass

                    if es_fusion_valida:
                        # ASIGNACIÓN DE PUNTAJE GRUPAL (CORRECCIÓN)
                        # En lugar de prorratear (dividir) el score, asignamos el score combinado a TODOS.
                        # Esto refleja que el GRUPO en su conjunto logra ese porcentaje.
                        
                        for m in miembros:
                            m['score_final'] = score_combinado
                            m['ScoreGrupal'] = score_combinado # FIX: Ensure frontend sees this immediately
                            # Guardamos en debug por si acaso
                            # print(f"  -> Fusion Assign: {m['NombreMateria']} = {score_combinado}%")

                        # Guardar grupo en DB
                        grupo_id = str(uuid.uuid4())
                        nuevos_grupos.append({
                            'GrupoID': grupo_id,
                            'PropuestaID': dest_id,
                            'ScoreTotal': score_combinado,
                            'Miembros': [m['MateriaID'] for m in miembros]
                        })

                        # Marcar como usados
                        for m in miembros:
                            usados.add(m['MateriaID'])
                            # Actualizar su mejor coincidencia para el reporte final
                            if score_combinado > m['Porcentaje']:
                                m['Porcentaje'] = score_combinado
                                m['PropuestaID'] = dest_id
                                m['PropuestaNombre'] = dest_obj['nombre'] 
                                m['PropuestaClave'] = dest_obj['clave']
                                
                                # MEJORA: Los detalles ya fueron asignados correctamente en el bucle anterior (detalles_finales)
                                # m['Detalles'] ya contiene [Header] + [Aporte] + [Detalles Originales]
                                pass
                                
                                # IMPORTANTE: El estatus se define por el score conjunto
                                if score_combinado >= 80:
                                    m['Estatus'] = 'Aceptado'
                                else:
                                    # Si hay fusión válida, es Pendiente (no Rechazado) aunque el score sea bajo
                                    m['Estatus'] = 'Pendiente'
                    else:
                        # DEBUG EXTRA: Obtener detalles del fallo
                        t_src = re.findall(r'\w{4,}', remove_accents(blob_combinado).lower())
                        t_dest = re.findall(r'\w{4,}', remove_accents(dest_obj['texto_blob']).lower())
                        inter = set(t_src) & set(t_dest)
                        
                        # DEBUG: Marcar que se intentó pero no alcanzó
                        for m in miembros:
                            m['Detalles'].append({
                                'src': '(INTENTO COMBINADO)', 
                                'tgt': f'Score: {score_combinado}% | SrcTokens: {len(t_src)} | DestTokens: {len(t_dest)} | Match: {len(inter)}', 
                                'score': score_combinado
                            })

                        # --- PERSISTENCIA DEL GRUPO EN TABLA NUEVA ---
                        # --- NO PERSISTIR GRUPOS INVALIDOS ---
                        # Antes se guardaba todo lo que se intentaba combinar aunque fuera rechazada.
                        # Ahora solo guardamos si es_fusion_valida (via nuevos_grupos)
                        pass 

        # --- FASE 4.5: Persistencia de Grupos Validos ---
        for gp in nuevos_grupos:
             # gp = {'GrupoID': str, 'PropuestaID': int, 'ScoreTotal': float, 'Miembros': [int, int...]}
             pid = gp['PropuestaID']
             if pid not in processed_groups_ids:
                 materias_ids_str = ",".join([str(mid) for mid in gp['Miembros']])
                 cursor.execute("""
                     INSERT INTO EquivalenciaAnalisisGrupos (EquivalenciaID, AsignaturaDestinoID, ScoreGrupal, MateriasOrigenIDs, Justificacion)
                     VALUES (?, ?, ?, ?, ?)
                 """, (equivalencia_id, pid, gp['ScoreTotal'], materias_ids_str, 'Fusion Automatica'))
                 processed_groups_ids.add(pid)

        # --- FASE 5: Persistencia Final ---
        updated_count = 0
        lista_resultados = [] # Reconstruir lista final limpia
        
        for res in pre_results:
            # Preparar valores finales
            final_status = res['Estatus']
            final_score = res['Porcentaje']
            final_match_id = res['PropuestaID']
            m_id = res['MateriaID']
            
            # Update DB
            if final_match_id:
                cursor.execute("""
                    UPDATE EquivalenciaMaterias
                    SET AsignaturaID_Oficial = ?, 
                        PropuestaID = ?,
                        PorcentajeEquivalencia = ?,
                        Estatus = ?,
                        MetodoAnalisis = 'Automatico',
                        Comentarios = 'Análisis Automático'
                    WHERE MateriaID = ?
                """, (final_match_id, final_match_id, final_score, final_status, m_id)) # PropuestaID = AsignaturaID_Oficial en auto
                updated_count += 1
            else:
                 # Si NO hay match automático
                 new_status = 'Rechazado'
                 comment = 'Sin coincidencia automática'
                 
                 # RESPETAR ESTATUS "No_Registrada" (Materias fantasma)
                 if final_status == 'No_Registrada':
                     new_status = 'No_Registrada'
                     comment = 'Materia no encontrada en BD Externa'

                 cursor.execute("""
                    UPDATE EquivalenciaMaterias 
                    SET Estatus = ?,
                        MetodoAnalisis = 'Automatico',
                        Comentarios = ?,
                        PropuestaID = NULL,
                        AsignaturaID_Oficial = NULL,
                        PorcentajeEquivalencia = 0
                    WHERE MateriaID = ?
                 """, (new_status, comment, m_id))

            # ============================================================
            # GUARDAR DETALLES DE COMPARACIÓN (Temas) - Persistencia Nueva
            # ============================================================
            # Borrar detalles previos de esta materia (por si acaso re-run)
            cursor.execute("DELETE FROM EquivalenciaManualDetalles WHERE MateriaID = ?", (m_id,))
            
            # Insertar nuevos detallles si existen
            detalles_a_guardar = res.get('Detalles', [])
            for det in detalles_a_guardar:
                # det = {'src': str, 'tgt': str, 'tgt_id': int/None, 'score': int}
                tgt_id = det.get('tgt_id')
                # Si tgt_id es None (ej. coincidencia con nombre asignatura o sin match), 
                # EquivalenciaManualDetalles requiere TemaDestinoID? 
                # La tabla suele permitir NULL en TemaDestinoID si es match genérico, o podemos omitirlo.
                # Revisar esquema: CREATE TABLE EquivalenciaManualDetalles (DetalleID PK, MateriaID, TemaDestinoID NULLABLE...)
                # Asumimos nullable.
                
                if res['PropuestaID']: # Solo guardar detalles si hubo propuesta (aunque sea rechazada/pendiente)
                     try:
                        # Si es un row especial (Fusion Header o Aporte), el texto está en 'tgt'
                        # Guardamos ese texto en Justificacion para poder recuperarlo después
                        justificacion = det.get('tgt', 'Automatico') # Default a Automatico si no hay texto extra
                        if justificacion and len(justificacion) > 255: 
                            justificacion = justificacion[:255]

                        val_tgt_id = det.get('tgt_id')
                        try: val_tgt_id_int = int(val_tgt_id)
                        except: val_tgt_id_int = None
                        
                        # --- FIX: BYPASS FOREIGN KEY FOR META ITEMS ---
                        if det.get('is_meta'):
                            val_tgt_id_int = None
                        
                        cursor.execute("""
                            INSERT INTO EquivalenciaManualDetalles 
                            (MateriaID, TemaDestinoID, TemaOrigen, Porcentaje, Justificacion)
                            VALUES (?, ?, ?, ?, ?)
                        """, (m_id, val_tgt_id_int, det['src'][:400], det['score'], justificacion))
                     except Exception as e_ins:
                        try:
                            with open(r'c:\Users\Dylan\Desktop\proyecto-residencias\db_errors.txt', 'a') as f:
                                f.write(f"Error INSERT MateriaID {m_id}: {str(e_ins)}\n")
                        except: pass
            
            # Formatear para retorno JSON (UI)
            # CORRECCIÓN: Si está rechazado, NO enviar la propuesta tentativa para evitar confusión en UI
            ui_propuesta_id = res['PropuestaID']
            ui_propuesta_clave = res['PropuestaClave']
            ui_propuesta_nombre = res['PropuestaNombre']
            
            if final_status in ['Rechazado', 'No_Registrada']:
                ui_propuesta_id = None
                ui_propuesta_clave = "--"
                ui_propuesta_nombre = "Sin coincidencia"

            lista_resultados.append({
                'MateriaID': res['MateriaID'],
                'ClaveMateria': res['ClaveMateria'],
                'NombreMateria': res['NombreMateria'],
                'Calificacion': res['Calificacion'],
                'PropuestaID': ui_propuesta_id,
                'PropuestaClave': ui_propuesta_clave,
                'Propuesta': ui_propuesta_nombre,     
                'TemarioOrigen': res.get('TemarioOrigenBlob', "")[:200] + "...", 
                'TemarioDestino': res['TemarioDestinoNombre'],
                'Detalles': res['Detalles'],
                'Porcentaje': res['Porcentaje'],
                'ScoreGrupal': res.get('ScoreGrupal', 0),
                'Estatus': final_status,
                'Nota': res.get('Nota', '')
            })

        conn.commit()
        
        # ORDENAR RESULTADOS: 
        # 1. Pendientes primero (para ver las fusiones arriba)
        # 2. Por Propuesta (para mantener los grupos juntos)
        lista_resultados.sort(key=lambda x: (
            0 if x['Estatus'] == 'Pendiente' else 1, 
            x['Propuesta'] if x['Propuesta'] else "ZZZZ", 
            x['NombreMateria']
        ))

        return {
            'success': True, 
            'message': f'Análisis optimizado completado. {updated_count} coincidencias.', 
            'resultados': lista_resultados,
            'ClavePlanSolicitado': clave_plan_solicitado
        }

    except Exception as e:
        conn.rollback()
        return {'success': False, 'error': f"Error en análisis: {str(e)}"}
    finally:
        conn.close()
