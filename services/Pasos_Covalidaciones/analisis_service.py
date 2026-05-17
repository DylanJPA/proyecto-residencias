import pyodbc
from database import get_db_connection
import pdfplumber
import io
import re
from werkzeug.utils import secure_filename
import os
import uuid
import difflib
import unicodedata

# =================================================================
# === UTILIDADES INTERNAS ===
# =================================================================

def normalize_text(text):
    """
    Limpia texto: quita acentos, espacios extra y pone mayúsculas.
    """
    if not text: return ""
    text = ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')
    return " ".join(text.upper().split())

def calculate_similarity(text1, text2):
    """
    Devuelve un número entre 0.0 y 1.0 indicando qué tan similares son dos textos.
    """
    return difflib.SequenceMatcher(None, text1, text2).ratio()

def parse_grade(grade_str):
    """
    Convierte la calificación de string a float.
    Maneja casos como 'NA' (No Acreditada) devolviendo 0.
    """
    if not grade_str: return 0.0
    try:
        # Limpiar posibles caracteres extraños
        clean_grade = str(grade_str).strip()
        if clean_grade.upper() == 'NA': return 0.0
        return float(clean_grade)
    except ValueError:
        return 0.0

# =================================================================
# === LÓGICA DEL NEGOCIO (PASO 3) ===
# =================================================================

def perform_auto_analysis(convalidacion_id):
    conn = get_db_connection()
    if conn is None: return False, "Error de conexión."

    try:
        cursor = conn.cursor()

        # 1. Obtener Plan Destino
        cursor.execute("SELECT ClavePlanSolicitado FROM ConvalidacionProcesos WHERE ConvalidacionID = ?", convalidacion_id)
        row = cursor.fetchone()
        if not row or not row[0]: return False, "Sin carrera solicitada."
        clave_plan_solicitado = row[0]

        cursor.execute("SELECT PlanID FROM PlanesDeEstudio WHERE ClavePlan = ?", clave_plan_solicitado)
        plan_row = cursor.fetchone()
        if not plan_row: return False, "Plan no encontrado."
        plan_id_destino = plan_row[0]

        # 2. Obtener Materias OFICIALES (ID, Nombre, Clave)
        sql_oficiales = """
            SELECT A.AsignaturaID, A.NombreAsignatura, A.ClaveAsignatura
            FROM Reticula R
            JOIN Asignaturas A ON R.AsignaturaID = A.AsignaturaID
            WHERE R.PlanID = ?
        """
        cursor.execute(sql_oficiales, plan_id_destino)
        materias_oficiales = cursor.fetchall()

        # 3. Obtener Materias del ALUMNO (¡AHORA INCLUIMOS CALIFICACION!)
        cursor.execute("SELECT MateriaID, NombreMateria, ClaveMateria, Calificacion FROM ConvalidacionMaterias WHERE ConvalidacionID = ?", convalidacion_id)
        materias_alumno = cursor.fetchall()

        match_count = 0
        SIMILARITY_THRESHOLD = 0.85 

        for m_alumno in materias_alumno:
            m_id = m_alumno[0]
            m_nombre_raw = m_alumno[1]
            m_nombre = normalize_text(m_nombre_raw)
            m_clave = m_alumno[2].strip().upper() if m_alumno[2] else ""
            m_calif_raw = m_alumno[3]
            
            # Convertimos calificación a número
            m_calif = parse_grade(m_calif_raw)

            estado_asignado = False

            # === REGLA 1: MATERIAS REPROBADAS (< 70) ===
            if m_calif < 70:
                cursor.execute("""
                    UPDATE ConvalidacionMaterias
                    SET AsignaturaID_Oficial = NULL, PorcentajeEquivalencia = 0, Estatus = 'Descartada'
                    WHERE MateriaID = ?
                """, m_id)
                continue # Saltamos al siguiente ciclo, ya terminamos con esta materia.

            # === REGLA 2: ACTIVIDADES COMPLEMENTARIAS ===
            # Si contiene la frase y está aprobada (ya validamos >= 70 arriba)
            if "ACTIVIDADES COMPLEMENTARIAS" in m_nombre:
                # Intentamos buscar si existe un equivalente oficial por nombre para vincularlo
                # (aunque sea genérico)
                oficial_id_match = None
                for m_oficial in materias_oficiales:
                    oficial_nombre = normalize_text(m_oficial[1])
                    # Buscamos coincidencia parcial fuerte en el nombre oficial
                    if "ACTIVIDADES COMPLEMENTARIAS" in oficial_nombre:
                        # Si encontramos una genérica en el destino, la usamos
                        oficial_id_match = m_oficial[0]
                        break 
                
                # Independientemente de si encontramos ID o no, la APROBAMOS al 100%
                cursor.execute("""
                    UPDATE ConvalidacionMaterias
                    SET AsignaturaID_Oficial = ?, PorcentajeEquivalencia = 100, Estatus = 'Aceptada'
                    WHERE MateriaID = ?
                """, oficial_id_match, m_id)
                match_count += 1
                continue # Siguiente materia

            # === ESTRATEGIA 3: CLAVE EXACTA (Aceptada 100%) ===
            for m_oficial in materias_oficiales:
                oficial_id = m_oficial[0]
                oficial_clave = m_oficial[2].strip().upper()
                
                if m_clave == oficial_clave and m_clave != "":
                    cursor.execute("""
                        UPDATE ConvalidacionMaterias
                        SET AsignaturaID_Oficial = ?, PorcentajeEquivalencia = 100, Estatus = 'Aceptada'
                        WHERE MateriaID = ?
                    """, oficial_id, m_id)
                    estado_asignado = True
                    match_count += 1
                    break
            
            if estado_asignado: continue 

            # === ESTRATEGIA 4: NOMBRE SIMILAR (Pendiente, Asignada pero 0%) ===
            mejor_match_oficial = None
            mejor_ratio = 0.0

            for m_oficial in materias_oficiales:
                oficial_nombre = normalize_text(m_oficial[1])
                ratio = calculate_similarity(m_nombre, oficial_nombre)
                
                if ratio > mejor_ratio:
                    mejor_ratio = ratio
                    mejor_match_oficial = m_oficial

            if mejor_ratio >= SIMILARITY_THRESHOLD and mejor_match_oficial:
                oficial_id = mejor_match_oficial[0]
                cursor.execute("""
                    UPDATE ConvalidacionMaterias
                    SET AsignaturaID_Oficial = ?, PorcentajeEquivalencia = 0, Estatus = 'Pendiente'
                    WHERE MateriaID = ?
                """, oficial_id, m_id)
                estado_asignado = True
            
            # === ESTRATEGIA 5: NO HUBO COINCIDENCIA (Descartada) ===
            if not estado_asignado:
                cursor.execute("""
                    UPDATE ConvalidacionMaterias
                    SET AsignaturaID_Oficial = NULL, PorcentajeEquivalencia = 0, Estatus = 'Descartada'
                    WHERE MateriaID = ?
                """, m_id)

        # Actualizar paso
        cursor.execute("UPDATE ConvalidacionProcesos SET PasoCompletado = 'AnalisisIniciado' WHERE ConvalidacionID = ?", convalidacion_id)
        conn.commit()
        return True, f"Análisis completado."

    except Exception as e:
        conn.rollback()
        print(f"Error: {e}")
        return False, str(e)
    finally:
        if conn: conn.close()

def get_analysis_data(convalidacion_id):
    conn = get_db_connection()
    if conn is None: return []
    try:
        cursor = conn.cursor()
        sql = """
            SELECT 
                CM.MateriaID,
                CM.NombreMateria AS NombreOriginal,
                CM.ClaveMateria AS ClaveOriginal,
                CM.Calificacion,
                CM.PorcentajeEquivalencia,
                CM.Estatus,
                CM.AsignaturaID_Oficial,
                A.ClaveAsignatura AS ClaveOficial,
                A.NombreAsignatura AS NombreOficial,
                A.Creditos AS CreditosOficiales
            FROM ConvalidacionMaterias CM
            LEFT JOIN Asignaturas A ON CM.AsignaturaID_Oficial = A.AsignaturaID
            WHERE CM.ConvalidacionID = ?
            ORDER BY 
                CASE WHEN CM.Estatus = 'Aceptada' THEN 1 
                     WHEN CM.Estatus = 'Pendiente' THEN 2 
                     ELSE 3 END ASC
        """
        cursor.execute(sql, convalidacion_id)
        columns = [column[0] for column in cursor.description]
        
        # Convertimos a lista de diccionarios
        results = [dict(zip(columns, row)) for row in cursor.fetchall()]

        # === AQUÍ ESTÁ LA MAGIA: CORRECCIÓN PARA COMPLEMENTARIAS ===
        for row in results:
            nombre_norm = normalize_text(row['NombreOriginal'])
            
            # Si es Actividad Complementaria
            if "ACTIVIDADES COMPLEMENTARIAS" in nombre_norm:
                
                # 1. Si no tiene nombre oficial (porque en BD es NULL), usamos el original
                if not row['NombreOficial']:
                    row['NombreOficial'] = row['NombreOriginal'] # O poner "ACTIVIDAD COMPLEMENTARIA" fijo
                
                # 2. Si no tiene clave oficial, usamos la original o "AC-GEN"
                if not row['ClaveOficial']:
                    # Si trae clave original úsala, si no, pon una genérica
                    row['ClaveOficial'] = row['ClaveOriginal'] if row['ClaveOriginal'] else "ACT-COMP"
                
                # 3. CRÉDITOS: Siempre valen 1
                if not row['CreditosOficiales']:
                    row['CreditosOficiales'] = 1

        return results

    except Exception as e:
        print(f"Error: {e}")
        return []
    finally:
        if conn: conn.close()
        
def update_materia_verdict(materia_id, oficial_id, porcentaje, estatus):
    conn = get_db_connection()
    if conn is None: return False, "Error conexión"
    try:
        cursor = conn.cursor()
        val_oficial_id = None
        if oficial_id and str(oficial_id).isdigit() and int(oficial_id) > 0:
             val_oficial_id = int(oficial_id)
        
        sql = "UPDATE ConvalidacionMaterias SET AsignaturaID_Oficial = ?, PorcentajeEquivalencia = ?, Estatus = ? WHERE MateriaID = ?"
        cursor.execute(sql, val_oficial_id, porcentaje, estatus, materia_id)
        conn.commit()
        return True, "Guardado"
    except Exception as e:
        return False, str(e)
    finally:
        if conn: conn.close()

def get_official_subjects_list(convalidacion_id):
    conn = get_db_connection()
    if conn is None: return []
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT ClavePlanSolicitado FROM ConvalidacionProcesos WHERE ConvalidacionID = ?", convalidacion_id)
        row = cursor.fetchone()
        if not row: return []
        clave_plan = row[0]
        
        cursor.execute("SELECT PlanID FROM PlanesDeEstudio WHERE ClavePlan = ?", clave_plan)
        plan_row = cursor.fetchone()
        if not plan_row: return []
        plan_id = plan_row[0]

        sql = """
            SELECT A.AsignaturaID, A.ClaveAsignatura, A.NombreAsignatura, A.Creditos
            FROM Reticula R
            JOIN Asignaturas A ON R.AsignaturaID = A.AsignaturaID
            WHERE R.PlanID = ?
            ORDER BY A.NombreAsignatura
        """
        cursor.execute(sql, plan_id)
        columns = [column[0] for column in cursor.description]
        results = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return results
    except Exception as e:
        print(f"Error get_official_subjects_list: {e}")
        return []
    finally:
        if conn: conn.close()