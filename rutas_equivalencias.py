from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify, make_response
from datetime import datetime
import pyodbc
import math
import os
import os
import json
import uuid 
import pdfplumber 
from werkzeug.utils import secure_filename

# 1. IMPORTAR LA CONEXIÃN (La llave maestra)
from database import get_db_connection

# 2. IMPORTAR SERVICIOS
# Servicios generales (Bandeja, crear, borrar)
from services.equivalencias_service import get_all_equivalencias, create_new_equivalencia, delete_equivalencia

# Servicio ESPECÃFICO del Paso 1 (El nuevo que hicimos con Regex)
from services.Pasos_Equivalencias.Paso1 import previsualizar_archivo_paso1, guardar_datos_paso1
# 3. BLUEPRINT
equivalencias_bp = Blueprint('equivalencias_bp', __name__)

# Servicio ESPECÃFICO del Paso 2 (El nuevo que hicimos con Regex)

from services.Pasos_Equivalencias.Paso2 import procesar_historial_con_ia, guardar_historial_bd
# Servicio ESPECÃFICO del Paso 3 (AnÃ¡lisis y Carga Masiva)
from services.Pasos_Equivalencias.Paso3 import verificar_datos_institucion_plan, registrar_plan_estudio, analizar_contenido_zip, guardar_temarios_confirmados, realizar_analisis_equivalencia
# --- FUNCIÃN AUXILIAR: Obtener detalles ---
def get_equivalencia_details(equivalencia_id):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # 1. Obtener datos del proceso
        cursor.execute("SELECT * FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
        columns = [column[0] for column in cursor.description]
        row = cursor.fetchone()
        
        if not row: return None
        detalles = dict(zip(columns, row))

        # 2. NUEVO: Buscar si ya tiene el PDF del Anexo (Paso 1) cargado
        cursor.execute("""
            SELECT NombreArchivoOriginal 
            FROM EquivalenciaDocumentos 
            WHERE EquivalenciaID = ? AND TipoDocumento = 'AnexoSolicitud'
        """, (equivalencia_id,))
        
        doc = cursor.fetchone()
        if doc:
            detalles['NombreArchivoAnexo'] = doc[0] # Guardamos el nombre para usarlo en el HTML
        else:
            detalles['NombreArchivoAnexo'] = None

        return detalles
    finally:
        conn.close()
# ====================================================
# === RUTAS DE BANDEJA ===
# ====================================================
@equivalencias_bp.route('/presidente/equivalencias')
def presidente_equivalencias():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))

    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all')
    search = request.args.get('search', '')
    month = request.args.get('month', '')
    year = request.args.get('year', '')
    
    user_id = session['user_id']
    resultado = get_all_equivalencias(user_id, page=page, status=status, search=search, month=month, year=year)
    
    procesos = resultado['procesos']
    total_records = resultado['total']
    per_page = 8
    total_pages = math.ceil(total_records / per_page)

    return render_template('PresidenteVista/Equivalencias.html', 
                           procesos=procesos,
                           current_page=page,
                           total_pages=total_pages,
                           current_status=status,
                           search_query=search,
                           current_month=month,
                           current_year=year)

# ====================================================
# === CREAR NUEVO PROCESO ===
# ====================================================
@equivalencias_bp.route('/presidente/equivalencia/crear')
def crear_nueva_equivalencia():
    if 'user_role' not in session: return redirect(url_for('login_page'))
    
    new_id, msg = create_new_equivalencia(session['user_id'])
    
    if new_id:
        return redirect(url_for('equivalencias_bp.proceso_equivalencia_paso', equivalencia_id=new_id))
    else:
        return "Error al crear proceso", 500

# ====================================================
# === NAVEGACIÃN PRINCIPAL (CEREBRO DE PASOS) ===
# ====================================================
@equivalencias_bp.route('/presidente/equivalencia/<int:equivalencia_id>', methods=['GET', 'POST'])
def proceso_equivalencia_paso(equivalencia_id):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))

    proceso = get_equivalencia_details(equivalencia_id)
    if not proceso: return "Proceso no encontrado", 404

    # 1. CALCULAR NIVEL DE ACCESO (max_step)
    # Esto le dice al HTML quÃ© botones habilitar
    estado_bd = proceso['PasoCompletado']
    
    mapa_progreso = {
        'Inicio': 1,
        'DatosGuardados': 2,     # Si ya guardÃ³ datos, puede ver el paso 2
        'HistorialCargado': 3,   # Si ya cargÃ³ historial, puede ver el paso 3
        'AnalisisCompleto': 4,
        'Finalizado': 4
    }
    # Por defecto nivel 1, si no encuentra el estado
    max_step_allowed = mapa_progreso.get(estado_bd, 1)

    # --- CORRECCIÃN AUTOMÃTICA DE ESTADO (BUGFIX) ---
    # Si el usuario regresÃ³ al Paso 1, el estado bajÃ³ a 'DatosGuardados' (2).
    # Verificamos si en realidad ya tiene materias (Paso 3 incompleto o listo).
    if estado_bd == 'DatosGuardados':
        conn_fix = get_db_connection()
        try:
            cursor_fix = conn_fix.cursor()
            cursor_fix.execute("SELECT COUNT(*) FROM EquivalenciaMaterias WHERE EquivalenciaID = ?", (equivalencia_id,))
            row_count = cursor_fix.fetchone()
            if row_count and row_count[0] > 0:
                # Si tiene materias, DEBERÃA tener acceso al paso 3 (Historial Cargado)
                max_step_allowed = 3
                # Actualizamos la BD para corregir la inconsistencia de raÃ­z
                cursor_fix.execute("UPDATE EquivalenciaProcesos SET PasoCompletado = 'HistorialCargado' WHERE EquivalenciaID = ?", (equivalencia_id,))
                conn_fix.commit()
                print(f"â AUTO-FIX: Proceso {equivalencia_id} desbloqueado al Paso 3 (TenÃ­a materias).")
        except Exception as e:
            print(f"â ï¸ Error en auto-fix de navegaciÃ³n: {e}")
        finally:
            conn_fix.close()
    # ------------------------------------------------

    # 2. DETERMINAR QUÃ PASO MOSTRAR AHORA
    step_param = request.args.get('step', type=int)
    
    if step_param:
        # Seguridad: No dejar saltar a pasos futuros bloqueados
        if step_param <= max_step_allowed:
            paso_visual = step_param
        else:
            paso_visual = max_step_allowed 
    else:
        # Si no pide ninguno, vamos al mÃ¡s avanzado posible
        paso_visual = max_step_allowed

    # 3. RENDERIZAR LA PLANTILLA CORRECTA
    
    # --- PASO 1 ---
    if paso_visual == 1:
        # Carga de datos exclusiva del paso 1
        instituciones = []
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT NombreInstitucion FROM Instituciones ORDER BY NombreInstitucion ASC")
            instituciones = [row[0] for row in cursor.fetchall()]
        finally:
            conn.close()

        return render_template('PresidenteVista/Equivalencias/Equivalencia_Paso1.html', 
                               proceso=proceso, 
                               paso_actual=1, 
                               max_step=max_step_allowed, # <--- IMPORTANTE ENVIAR ESTO
                               instituciones=instituciones)

    # --- PASO 2 ---
    elif paso_visual == 2:
        # 1. Buscar si hay documento cargado y materias guardadas
        documentos_historial = []
        materias_db = [] # <--- IMPORTANTE: INICIALIZAR LISTA
        
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            # Buscar el PDF
            cursor.execute("SELECT * FROM EquivalenciaDocumentos WHERE EquivalenciaID = ? AND TipoDocumento = 'HistorialAcademico'", (equivalencia_id,))
            docs = cursor.fetchall()
            if docs:
                documentos_historial = [dict(zip([c[0] for c in cursor.description], row)) for row in docs]
            
            # Buscar las materias guardadas (ESTO ES LO QUE TE FALTA)
            # Usamos ClaveMateria que es el nombre real en tu BD
            cursor.execute("SELECT DocumentoID, ClaveMateria, NombreMateria, Calificacion FROM EquivalenciaMaterias WHERE EquivalenciaID = ?", (equivalencia_id,))
            materias_rows = cursor.fetchall()
            for m in materias_rows:
                materias_db.append({
            'DocumentoID': m[0],   
            'ClaveMateria': m[1],   
            'NombreMateria': m[2],  
            'Calificacion': m[3]    
        })
        finally:
            conn.close()
        
        return render_template('PresidenteVista/Equivalencias/Equivalencia_Paso2.html', 
                               proceso=proceso, 
                               paso_actual=2,
                               max_step=max_step_allowed,
                               documentos_historial=documentos_historial, 
                               materias=materias_db)  
    # --- PASO 3 ---
    elif paso_visual == 3:
        return render_template('PresidenteVista/Equivalencias/Equivalencia_Paso3.html', 
                               proceso=proceso, 
                               paso_actual=3,
                               max_step=max_step_allowed)

    # --- PASO 4 ---
    elif paso_visual == 4:
        # Check for existing "Analisis" document
        anexo6_info = None
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT NombreArchivoOriginal, FechaCarga, RutaArchivo 
                FROM EquivalenciaDocumentos 
                WHERE EquivalenciaID = ? AND TipoDocumento = 'Analisis'
            """, (equivalencia_id,))
            doc_row = cursor.fetchone()
            if doc_row:
                anexo6_info = {
                    'nombre': doc_row[0],
                    'fecha': doc_row[1],
                    'ruta': doc_row[2]
                }
        except Exception as e:
            print(f"Error fetching docs step 4: {e}")

        # Check for existing "Dictamen" document
        anexo7_info = None
        try:
            cursor.execute("SELECT NombreArchivoOriginal, FechaCarga, RutaArchivo FROM EquivalenciaDocumentos WHERE EquivalenciaID = ? AND TipoDocumento = 'Dictamen'", (equivalencia_id,))
            doc_row = cursor.fetchone()
            if doc_row:
                anexo7_info = {
                    'nombre': doc_row[0],
                    'fecha': doc_row[1],
                    'ruta': doc_row[2]
                }
            conn.close()
        except Exception as e:
            print(f"Error fetching docs step 4 (Dictamen): {e}")
            if conn: conn.close()

        return render_template('PresidenteVista/Equivalencias/Equivalencia_Paso4.html', 
                               proceso=proceso, 
                               paso_actual=4,
                               max_step=max_step_allowed,
                               equivalencia_id=equivalencia_id,
                               anexo6_info=anexo6_info,
                               anexo7_info=anexo7_info)

    return "Paso no vÃ¡lido", 404
# ====================================================
# === API 1: SUBIR Y PREVISUALIZAR (SIN BD) ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/previsualizar', methods=['POST'])
def api_previsualizar_equivalencia():
    if 'user_role' not in session: return jsonify({'success': False}), 403
    
    file = request.files.get('anexo_pdf')
    if not file: return jsonify({'success': False, 'error': 'Falta archivo'}), 400

    upload_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias')
    if not os.path.exists(upload_folder): os.makedirs(upload_folder)

    # Llamamos a la nueva funciÃ³n que NO guarda en BD
    success, msg, data, filename_server, filename_original = previsualizar_archivo_paso1(file, upload_folder)
    
    if success:
        # Devolvemos los datos Y los nombres de archivo temporal para que el frontend los guarde en memoria
        return jsonify({
            'success': True, 
            'data': data, 
            'temp_server_name': filename_server,
            'temp_original_name': filename_original
        })
    else:
        return jsonify({'success': False, 'error': msg}), 500

# ====================================================
# === API 2: GUARDAR DEFINITIVO (CON BD) ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/actualizar-datos', methods=['POST'])
def api_actualizar_datos_equivalencia():
    if 'user_role' not in session: return jsonify({'success': False}), 403
    
    req_data = request.get_json()
    eq_id = req_data.get('equivalencia_id')
    
    # Extraemos nombres de archivo si vienen (solo si el usuario subiÃ³ uno nuevo)
    nuevo_server = req_data.get('nuevo_archivo_server')
    nuevo_original = req_data.get('nuevo_archivo_original')

    # Llamamos a la funciÃ³n que SÃ guarda en BD
    success, msg = guardar_datos_paso1(eq_id, req_data, nuevo_server, nuevo_original)
    
    if success:
        next_url = url_for('equivalencias_bp.proceso_equivalencia_paso', equivalencia_id=eq_id)
        return jsonify({'success': True, 'redirect_url': next_url})
    else:
        return jsonify({'success': False, 'error': msg}), 500
    
# ====================================================
# === API 3: PREVISUALIZAR HISTORIAL (EXTRAER MATERIAS) ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/previsualizar-historial', methods=['POST'])
def api_previsualizar_historial():
    if 'user_role' not in session: return jsonify({'success': False}), 403
    
    file = request.files.get('historial_pdf')
    if not file: return jsonify({'success': False, 'error': 'Falta archivo'}), 400

    upload_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias', 'temp')
    if not os.path.exists(upload_folder): os.makedirs(upload_folder)

    try:
        # 1. Guardar temporal
        filename_original = secure_filename(file.filename)
        filename_server = f"temp_hist_{uuid.uuid4().hex}_{filename_original}"
        path_server = os.path.join(upload_folder, filename_server)
        file.save(path_server)

        # 2. LLAMAR AL SERVICIO (IA)
        success, msg, materias = procesar_historial_con_ia(file, filename_server, upload_folder)

        if success:
            return jsonify({
                'success': True, 
                'materias': materias,
                'temp_server_name': filename_server,
                'temp_original_name': filename_original
            })
        else:
            return jsonify({'success': False, 'error': msg})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
# ====================================================
# === API 4: GUARDAR HISTORIAL DEFINITIVO ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/guardar-historial', methods=['POST'])
def api_guardar_historial():
    if 'user_role' not in session: return jsonify({'success': False}), 403
    
    data = request.get_json()
    eq_id = data.get('equivalencia_id')
    f_server = data.get('archivo_server')
    f_original = data.get('archivo_original')
    materias = data.get('materias', [])

    # LLAMAR AL SERVICIO
    success, msg = guardar_historial_bd(eq_id, f_original, f_server, materias)

    if success:
        next_url = url_for('equivalencias_bp.proceso_equivalencia_paso', equivalencia_id=eq_id)
        return jsonify({'success': True, 'redirect_url': next_url})
    else:
        return jsonify({'success': False, 'error': msg}), 500
# ====================================================
# === API 5: ELIMINAR UN DOCUMENTO DEL HISTORIAL ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/eliminar-documento', methods=['POST'])
def api_eliminar_documento_historial():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 401
    
    data = request.get_json()
    doc_id = data.get('documento_id')
    eq_id = data.get('equivalencia_id') # Necesario para verificar permisos o loggear
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Obtener la ruta del archivo antes de borrar el registro (para borrarlo del disco)
        cursor.execute("SELECT RutaArchivo FROM EquivalenciaDocumentos WHERE DocumentoID = ?", (doc_id,))
        row = cursor.fetchone()
        
        if row:
            ruta_relativa = row[0] # Ej: uploads_equivalencias/archivo.pdf
            # Construir ruta absoluta
            ruta_absoluta = os.path.join(os.getcwd(), 'static', ruta_relativa)
            
            # Borrar archivo fÃ­sico si existe
            if os.path.exists(ruta_absoluta):
                try:
                    os.remove(ruta_absoluta)
                except Exception as e:
                    print(f"â ï¸ No se pudo borrar el archivo fÃ­sico: {e}")

        # 2. Borrar de la BD (Gracias al ON DELETE CASCADE de tu SQL, 
        #    esto borrarÃ¡ automÃ¡ticamente las materias asociadas)
        cursor.execute("DELETE FROM EquivalenciaDocumentos WHERE DocumentoID = ?", (doc_id,))
        
        conn.commit()
        return jsonify({'success': True, 'mensaje': 'Documento y materias eliminados'})

    except Exception as e:
        conn.rollback()
        print(f"â Error al eliminar documento: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        conn.close()

# ====================================================
# === API: ELIMINAR PROCESO ===
# ====================================================
@equivalencias_bp.route('/api/equivalencias/eliminar', methods=['POST'])
def eliminar_equivalencia_api():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 401
    
    data = request.get_json()
    eq_id = data.get('equivalencia_id')
    
    if delete_equivalencia(eq_id):
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'No se pudo eliminar'}), 500

# ====================================================
# === API PASO 3: GESTIÃN DE PLANES Y ANÃLISIS ===
# ====================================================

@equivalencias_bp.route('/api/equivalencia/paso3/check-status', methods=['POST'])
def api_paso3_check_status():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    eq_id = data.get('equivalencia_id')
    result = verificar_datos_institucion_plan(eq_id)
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/paso3/registrar-plan', methods=['POST'])
def api_paso3_registrar_plan():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = registrar_plan_estudio(
        data.get('equivalencia_id'),
        data.get('clave_plan'),
        data.get('nombre_plan'),
        data.get('cct')
    )
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/paso3/upload-zip', methods=['POST'])
def api_paso3_upload_zip():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    
    file = request.files.get('archivo_zip')
    # plan_id e institucion_id ya no se usan en esta fase, son para el guardado
    
    if not file: return jsonify({'success': False, 'error': 'No file'}), 400
    
    upload_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias', 'temp_zips')
    if not os.path.exists(upload_folder): os.makedirs(upload_folder)
    
    # Solo Analisis
    result = analizar_contenido_zip(file, upload_folder)
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/paso3/confirmar-temarios', methods=['POST'])
def api_paso3_confirmar_temarios():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    plan_id = data.get('plan_id')
    
    # Obtener institucion_id desde Plan
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT InstitucionID FROM PlanesDeEstudio WHERE PlanID = ?", (plan_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({'success': False, 'error': 'Plan no encontrado'}), 404
        institucion_id = row[0]
        
        lista_asignaturas = data.get('asignaturas', [])
        
        result = guardar_temarios_confirmados(plan_id, institucion_id, lista_asignaturas)
        return jsonify(result)
    finally:
        conn.close()

@equivalencias_bp.route('/api/equivalencia/paso3/analisis', methods=['POST'])
def api_paso3_analisis():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    eq_id = data.get('equivalencia_id')
    result = realizar_analisis_equivalencia(eq_id)
    return jsonify(result)

from services.Pasos_Equivalencias.Paso3_Resultados import obtener_resultados_analisis

@equivalencias_bp.route('/api/equivalencia/paso3/get-results', methods=['POST'])
def api_paso3_results_get():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    try:
        data = request.get_json()
        result = obtener_resultados_analisis(data.get('equivalencia_id'))
        return jsonify(result)
    except Exception as e:
        print(f"ERROR EN GET-RESULTS: {e}")
        return jsonify({'success': False, 'error': f"Server Error: {str(e)}"}), 500

# ====================================================
# === API PASO 3: SUBIDA INDIVIDUAL (NO REGISTRADAS) ===
# ====================================================
from services.Pasos_Equivalencias.Paso3_Individual import preview_pdf_individual, guardar_pdf_individual_bd

@equivalencias_bp.route('/api/equivalencia/paso3/preview-pdf', methods=['POST'])
def api_paso3_preview_pdf():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    
    file = request.files.get('archivo_pdf')
    if not file: return jsonify({'success': False, 'error': 'No file'}), 400
    
    upload_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias', 'temp_manual')
    if not os.path.exists(upload_folder): os.makedirs(upload_folder)
    
    result = preview_pdf_individual(file, upload_folder)
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/paso3/guardar-pdf-individual', methods=['POST'])
def api_paso3_guardar_pdf():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    upload_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias', 'temp_manual')
    
    result = guardar_pdf_individual_bd(data, upload_folder, data.get('plan_id'))
    return jsonify(result)

# ====================================================
# === API PASO 3: REVISIÃN MANUAL GRANULAR ===
# ====================================================
from services.Pasos_Equivalencias.Paso3RevisionManual import obtener_asignaturas_destino, obtener_temario_destino, obtener_temario_origen, limpiar_analisis_previo, guardar_mapeo_manual_service, actualizar_estatus_materia

@equivalencias_bp.route('/api/equivalencia/manual/asignaturas-destino', methods=['POST'])
def api_manual_asignaturas_destino():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = obtener_asignaturas_destino(plan_id=data.get('plan_id'), equivalencia_id=data.get('equivalencia_id'))
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/manual/temas-destino', methods=['POST'])
def api_manual_temas_destino():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = obtener_temario_destino(data.get('asignatura_id'))
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/manual/temas-origen', methods=['POST'])
def api_manual_temas_origen():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = obtener_temario_origen(data.get('materia_id'))
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/manual/reset', methods=['POST'])
def api_manual_reset():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = limpiar_analisis_previo(data.get('materia_origen_id'))
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/manual/guardar-mapeo', methods=['POST'])
def api_manual_guardar_mapeo():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = guardar_mapeo_manual_service(data)
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/paso3/cambiar-estatus', methods=['POST'])
def api_manual_cambiar_estatus():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    data = request.get_json()
    result = actualizar_estatus_materia(data.get('materia_id'), data.get('nuevo_estatus'))
    return jsonify(result)

@equivalencias_bp.route('/api/equivalencia/paso3/finalizar', methods=['POST'])
def api_paso3_finalizar():
    if 'user_role' not in session: return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    eq_id = data.get('equivalencia_id')
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # VALIDACIÃN DOBLE CHECK: Asegurar que no hay pendientes
        cursor.execute("SELECT COUNT(*) FROM EquivalenciaMaterias WHERE EquivalenciaID = ? AND Estatus IN ('Pendiente', 'No_Registrada')", (eq_id,))
        pendientes = cursor.fetchone()[0]
        
        if pendientes > 0:
            return jsonify({'success': False, 'error': f'AÃºn hay {pendientes} materias pendientes o no registradas.'})
            
        # Actualizar estado a 4
        cursor.execute("UPDATE EquivalenciaProcesos SET PasoCompletado = 'AnalisisCompleto' WHERE EquivalenciaID = ?", (eq_id,))
        conn.commit()
        
        # URL de redirecciÃ³n al Paso 4
        next_url = url_for('equivalencias_bp.proceso_equivalencia_paso', equivalencia_id=eq_id, step=4)
        return jsonify({'success': True, 'redirect_url': next_url})
        
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        conn.close()

# ====================================================
# === GENERACIÃN DE PDF: ANÃLISIS ACADÃMICO (PASO 4) ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/analisis/generar/<int:equivalencia_id>')
def generar_analisis_equivalencia(equivalencia_id):
    if 'user_role' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 403

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Obtener Datos Generales
        cursor.execute("SELECT * FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
        eq_data = cursor.fetchone()
        if not eq_data: return jsonify({'error': 'Equivalencia no encontrada'}), 404
        
        datos = dict(zip([c[0] for c in cursor.description], eq_data))
        
        # Mapear nombres a lo que espera el PDF
        datos_generales = {
            'nombre_alumno': datos.get('NombreAlumno', 'ALUMNO XXX'),
            'carrera_origen': datos.get('CarreraOrigen', 'Carrera Origen'),
            'carrera_destino': datos.get('CarreraDestino', 'Ingeniería en Sistemas Computacionales'), # Default Tec
            'plan_origen': 'S/N', # No siempre tenemos esto en BD
            'plan_destino': datos.get('PlanDestino', '2010'), 
            'institucion_origen': datos.get('InstitutoProcedencia', 'Institución Procedencia'),
            'institucion_destino': 'Tecnológico de Estudios Superiores de Coacalco'
        }

        # 2. Extract Siglas Carrera (from ClavePlanSolicitado: e.g. ISIC-2010-229 -> SIC)
        clave_solicitada = "ISIC-2010-224" # Default fallback
        if 'ClavePlanSolicitado' in datos and datos['ClavePlanSolicitado']:
             clave_solicitada = datos['ClavePlanSolicitado']
             
        siglas_carrera = "ISC" # Default
        if clave_solicitada and '-' in clave_solicitada:
            parts = clave_solicitada.split('-')
            if len(parts) > 0:
                full_acronym = parts[0] # e.g., ISIC
                if len(full_acronym) > 1 and full_acronym.startswith('I'):
                    siglas_carrera = full_acronym[1:] # e.g., SIC
                else:
                    siglas_carrera = full_acronym

        # 3. Obtener Firmas (Presidente y Jefe Div)
        cursor.execute("SELECT Nombre, ApellidoPaterno, ApellidoMaterno, Rol FROM Usuarios WHERE UsuarioID = ?", (session['user_id'],))
        firma_pres = cursor.fetchone()
        
        nombre_completo = "Presidente"
        if firma_pres:
             # Formato: Nombre ApellidoP ApellidoM, filtrando Nones o vacÃ­os
             parts = [p for p in [firma_pres[0], firma_pres[1], firma_pres[2]] if p]
             nombre_completo = " ".join(parts)
        
        firmas = {
            'nombre_presidente': f"Mtro. {nombre_completo}",
            'cargo_presidente': f"Presidente de la Academia\nde {siglas_carrera}",
            'nombre_destinatario': "Mtro. [NOMBRE DEL JEFE DE DIVISIÓN AQUI]", 
            'cargo_destinatario': f"Jefe de División de {siglas_carrera}"
        }

        # 3. OBTENER MATERIAS Y FUSIONES
        # A. Obtener Fusiones (Grupos)
        cursor.execute("SELECT AsignaturaDestinoID, MateriasOrigenIDs, ScoreGrupal FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ?", (equivalencia_id,))
        fusiones_raw = cursor.fetchall()
        fusiones_map = {} 
        materias_origen_en_fusion = set()
        
        for f in fusiones_raw:
            dest_id = f[0]
            origen_ids_str = f[1]
            score = f[2]
            try:
                origen_ids = [int(x) for x in origen_ids_str.split(',')]
                for oid in origen_ids: materias_origen_en_fusion.add(oid)
                fusiones_map[dest_id] = {'origen_ids': origen_ids, 'score': score}
            except: pass

        # B. Obtener Detalle de Materias
        lista_final = []
        cursor.execute("""
            SELECT 
                em.MateriaID, em.ClaveMateria, em.NombreMateria, em.Calificacion, em.Estatus, em.PorcentajeEquivalencia,
                em.AsignaturaID_Oficial,
                ao.ClaveAsignatura, ao.NombreAsignatura
            FROM EquivalenciaMaterias em
            LEFT JOIN Asignaturas ao ON em.AsignaturaID_Oficial = ao.AsignaturaID
            WHERE em.EquivalenciaID = ?
            ORDER BY em.MateriaID
        """, (equivalencia_id,))
        
        rows = cursor.fetchall()
        procesados_destino = set()
        
        # Mapa auxiliar
        origen_info = {} 
        for r in rows:
            origen_info[r[0]] = {'nombre': r[2], 'clave': r[1], 'calif': r[3]}

        for r in rows:
            m_id = r[0]
            estatus = r[4]
            dest_id = r[6]
            dest_clave = r[7] if r[7] else ""
            dest_nombre = r[8] if r[8] else ""
            porcentaje = r[5]
            
            # CASO 1: Materia FusiÃ³n
            if m_id in materias_origen_en_fusion:
                if dest_id and dest_id not in procesados_destino:
                    fusion_data = fusiones_map.get(dest_id)
                    if fusion_data:
                        nombres_origen = []
                        for oid in fusion_data['origen_ids']:
                            info = origen_info.get(oid)
                            if info: nombres_origen.append(info['nombre'])
                        
                        lista_final.append({
                            'tipo': 'fusion',
                            'nombres_origen': nombres_origen,
                            'nombre_destino': dest_nombre,
                            'clave_destino': dest_clave,
                            'porcentaje': f"{int(fusion_data['score'])}%"
                        })
                        procesados_destino.add(dest_id)
                continue

            # CASO 2: Simple (Aceptada o Rechazada con propuesta)
            if dest_id and dest_id not in procesados_destino:
                if dest_id in fusiones_map: continue # Should be handled by fusion block, but just in case
                
                lista_final.append({
                    'tipo': 'simple',
                    'nombres_origen': [r[2]], 
                    'nombre_destino': dest_nombre,
                    'clave_destino': dest_clave,
                    'porcentaje': f"{int(porcentaje)}%"
                })
            
            # CASO 3: Rechazada sin propuesta (Realmente vacÃ­a)
            elif not dest_id:
                lista_final.append({
                    'tipo': 'rechazada',
                    'nombres_origen': [r[2]],
                    'nombre_destino': "-----------------------",
                    'clave_destino': "-------",
                    'porcentaje': "---"
                })

        # --- GENERAR PDF ---
        from services.pdf_generation.AnalisisE import AnalisisEquivalenciaPDF
        pdf = AnalisisEquivalenciaPDF()
        
        import tempfile
        # Usamos tempfile para generar bytes, pero luego guardaremos en disco final
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
            pdf_bytes = pdf.generar_documento(datos_generales, lista_final, firmas)
            tmp.write(pdf_bytes)
            tmp_path = tmp.name
        
        with open(tmp_path, 'rb') as f: pdf_data = f.read()
        try: os.remove(tmp_path)
        except: pass

        # --- PERSISTENCIA: GUARDAR EN SERVIDOR Y BD ---
        try:
            upload_folder = os.path.join(os.getcwd(), 'static', 'uploads_equivalencias')
            if not os.path.exists(upload_folder): os.makedirs(upload_folder)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename_original = f"Analisis_Equivalencia_{equivalencia_id}.pdf"
            # Nombre seguro y Ãºnico
            filename_server = f"{timestamp}_{uuid.uuid4().hex[:8]}_Analisis.pdf"
            filepath = os.path.join(upload_folder, filename_server)
            
            # Guardar archivo fÃ­sico
            with open(filepath, 'wb') as f_out:
                f_out.write(pdf_data)
                
            # Guardar en BD (Reemplazando versiÃ³n anterior si existe)
            cursor.execute("DELETE FROM EquivalenciaDocumentos WHERE EquivalenciaID = ? AND TipoDocumento = 'Analisis'", (equivalencia_id,))
            
            ruta_relativa = f"uploads_equivalencias/{filename_server}"
            cursor.execute("""
                INSERT INTO EquivalenciaDocumentos 
                (EquivalenciaID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo, FechaCarga)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (equivalencia_id, 'Analisis', filename_original, filename_server, ruta_relativa, datetime.now()))
            
            conn.commit()
        except Exception as e_save:
            # Si falla el guardado, al menos entregamos el PDF al usuario pero logueamos
            print(f"Error guardando PDF en servidor: {e_save}")
            # No retornamos error fatal para no bloquear al usuario, pero idealmente deberÃ­a saberse.

        response = make_response(pdf_data)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=Analisis_Equivalencia_{equivalencia_id}.pdf'
        return response

    except Exception as e:
        # conn.close() serÃ¡ manejado por finally
        print(f"Error fatal generando analisis: {e}")
        return jsonify({'success': False, 'error': f'Error generando PDF: {str(e)}'}), 500
    
    finally:
        if conn: 
            try:
                conn.close()
            except: pass

# ====================================================

# === GENERACIÃ N DE PDF: DICTAMEN TÃ0 CNICO (ANEXO XV) ===

# ====================================================

from services.pdf_generation.DictamenE import DictamenEquivalenciaPDF



@equivalencias_bp.route('/api/equivalencia/dictamen/generar/<int:equivalencia_id>')

def generar_dictamen_equivalencia(equivalencia_id):

    if 'user_role' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 403



    conn = get_db_connection()

    try:

        cursor = conn.cursor()

        

        # 1. Obtener Datos Generales (Igual que Analisis)

        cursor.execute("SELECT * FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))

        eq_data = cursor.fetchone()

        if not eq_data: return jsonify({'error': 'Equivalencia no encontrada'}), 404

        

        datos = dict(zip([c[0] for c in cursor.description], eq_data))

        

        carrera_destino = datos.get('CarreraDestino', 'Ingeniería en Sistemas Computacionales')
        # Si es clave (ej. ISIC-2010-224), forzar nombre completo
        if carrera_destino and ('-' in carrera_destino or len(carrera_destino) < 15):
             # Mapeo simple (Expandir según necesidad)
             if 'ISIC' in carrera_destino or 'Sistemas' in carrera_destino:
                 carrera_destino = 'Ingeniería en Sistemas Computacionales'
             elif 'IGEM' in carrera_destino:
                 carrera_destino = 'Ingeniería en Gestión Empresarial'
             # Fallback: Si no machea conocido, dejar original o default?? 
             # Mejor dejar original si no sabemos, pero el usuario se queja de "ISIC"
             if carrera_destino.startswith('ISIC'):
                  carrera_destino = 'Ingeniería en Sistemas Computacionales'
        
        datos_generales = {
            'nombre_alumno': datos.get('NombreAlumno', 'ALUMNO XXX'),
            'carrera_origen': datos.get('CarreraOrigen', 'Carrera Origen'),
            'carrera_destino': carrera_destino,
            'institucion_origen': datos.get('InstitutoProcedencia', 'Institución Procedencia'),
            'institucion_destino': 'Tecnológico de Estudios Superiores de Coacalco'
        }

        # 3. Firmas (Solo Jefe de Division)
        firmas = {
            'nombre_destinatario': "Mtro. [NOMBRE DEL JEFE DE DIVISIÓN AQUI]", 
            'cargo_destinatario': f"Jefe de la División de {carrera_destino}" 
        }



        # 4. Materias
        # Agregamos AsignaturaID_Oficial y PorcentajeEquivalencia al SELECT principal
        cursor.execute("""
            SELECT MateriaID, NombreMateria, Calificacion, Estatus, AsignaturaID_Oficial, PorcentajeEquivalencia
            FROM EquivalenciaMaterias
            WHERE EquivalenciaID = ? AND Estatus IN ('Equivalente', 'Aceptado', 'Fusionado', 'Fusionada', 'Rechazado')
        """, (equivalencia_id,))
        materias_raw = cursor.fetchall()
        
        lista_materias = []
        # Mapa maestro para agrupar: dest_id -> item_dict
        # Usamos un dict para poder actualizar la lista de origenes
        master_group_map = {} 

        # A. Fusiones (Cachear grupos)
        cursor.execute("SELECT AsignaturaDestinoID, MateriasOrigenIDs, ScoreGrupal FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ?", (equivalencia_id,))
        fusiones_raw = cursor.fetchall()

        for mid, nombre_origen, calif, estatus, asig_oficial_id, pct_oficial in materias_raw:
            st = estatus.strip()
            
            # Variables temporales para determinar destino
            target_dest_id = None
            target_dest_nombre = "Sin asignar"
            target_dest_clave = ""
            target_porcentaje = "0%"
            
            # --- 1. RESOLVER DESTINO ---
            
            # A) Si es FUSION explícita
            if st in ['Fusionado', 'Fusionada']:
                for fus in fusiones_raw:
                    dest_id, raw_ids, score_grupal = fus
                    try:
                        orig_ids = json.loads(raw_ids)
                    except:
                        val = str(raw_ids).strip()
                        if ',' in val:
                            orig_ids = [int(x) for x in val.split(',') if x.strip().isdigit()]
                        elif val.isdigit():
                            orig_ids = [int(val)]
                        else: orig_ids = []
                        
                    if mid in orig_ids:
                        target_dest_id = dest_id
                        target_porcentaje = f"{int(score_grupal)}%"
                        break
            
            # B) Si es SIMPLE / MANUAL / ACEPTADO
            elif st in ['Equivalente', 'Aceptado']:
                # Prioridad 1: AsignaturaID_Oficial (Tabla Materias)
                if asig_oficial_id:
                    target_dest_id = asig_oficial_id
                    try: target_porcentaje = f"{int(pct_oficial)}%"
                    except: target_porcentaje = f"{pct_oficial}%"
                
                # Prioridad 2: Fallback a ManualDetalles
                else:
                    cursor.execute("SELECT TemaDestinoID, Porcentaje FROM EquivalenciaManualDetalles WHERE MateriaID = ?", (mid,))
                    det = cursor.fetchone()
                    if det:
                        tid, pct_val = det
                        target_dest_id = tid
                        try: target_porcentaje = f"{int(pct_val)}%"
                        except: target_porcentaje = f"{pct_val}%"
                        
            # --- 2. OBTENER DATOS DESTINO ---
            if target_dest_id:
                cursor.execute("SELECT NombreAsignatura, ClaveAsignatura FROM Asignaturas WHERE AsignaturaID = ?", (target_dest_id,))
                dr = cursor.fetchone()
                if dr:
                    target_dest_nombre = dr[0]
                    target_dest_clave = dr[1]
                else:
                    # Si no existe ID en Asignaturas (Raro), reset
                    target_dest_id = None

            # --- 3. AGRUPAR O CREAR ---
            if target_dest_id:
                if target_dest_id in master_group_map:
                    # SI YA EXISTE: Solo agregamos el nombre origen a la lista
                    master_group_map[target_dest_id]['nombres_origen'].append(nombre_origen)
                    # Opcional: Podríamos recalcular porcentaje si fuera necesario, pero mantenemos el del primero o grupo
                else:
                    # NUEVO GRUPO
                    master_group_map[target_dest_id] = {
                        'tipo': 'agrupado', # Generico
                        'nombres_origen': [nombre_origen],
                        'nombre_destino': target_dest_nombre,
                        'clave_destino': target_dest_clave,
                        'porcentaje': target_porcentaje
                    }
            else:
                 # Si no tiene destino (Sin asignar), se agrega como item suelto (o se ignora según reglas)
                 # En dictamen solo suelen ir las aceptadas con destino.
                 # Agregamos con clave unica (mid) para no perderlo si el usuario quiere verlo
                 pass
        
        # Convertir mapa a lista
        lista_materias = list(master_group_map.values())



        # 5. Generar PDF

        pdf = DictamenEquivalenciaPDF()

        

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        nombre_archivo = f"ANEXO_XV_Dictamen_{equivalencia_id}_{timestamp}.pdf"

        ruta_relativa = f"uploads_equivalencias/{nombre_archivo}"

        ruta_absoluta = os.path.join(os.getcwd(), 'static', ruta_relativa)

        

        if os.path.exists(ruta_absoluta): os.remove(ruta_absoluta)
        
        print(f"--- INICIO GENERACION PDF DICTAMEN ---")
        print(f"Datos Generales: {datos_generales}")
        print(f"Materias: {len(lista_materias)}")
        
        try:
            # FPDF2 puede devolver bytearray, pero Flask/Werkzeug exige bytes inmutables
            raw_output = pdf.generar_documento(datos_generales, lista_materias, firmas)
            pdf_bytes = bytes(raw_output) 
            print("--- PDF GENERADO EXITOSAMENTE ---")
        except Exception as e_pdf:
            print(f"--- ERROR INTERNO FPDF: {e_pdf} ---")
            import traceback
            traceback.print_exc()
            raise e_pdf

        with open(ruta_absoluta, 'wb') as f:

            f.write(pdf_bytes)

            

        # 6. Guardar Referencia en BD

        cursor.execute("DELETE FROM EquivalenciaDocumentos WHERE EquivalenciaID = ? AND TipoDocumento = 'Dictamen'", (equivalencia_id,))
        cursor.execute("""
            INSERT INTO EquivalenciaDocumentos 
            (EquivalenciaID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo, FechaCarga)
            VALUES (?, 'Dictamen', ?, ?, ?, GETDATE())
        """, (equivalencia_id, nombre_archivo, nombre_archivo, ruta_relativa))
        
        conn.commit()

        

        conn.commit()

        

        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename={nombre_archivo}'
        return response



    except Exception as e:

        import traceback

        traceback.print_exc()

        return jsonify({'success': False, 'error': str(e)}), 500

    finally:

        conn.close()


# ====================================================
# === FINALIZAR PROCESO ===
# ====================================================
@equivalencias_bp.route('/api/equivalencia/finalizar/<int:equivalencia_id>', methods=['POST'])
def finalizar_proceso(equivalencia_id):
    if 'user_role' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # Actualizar estado a 'Completado'
        # Actualizar estado a 'Completado' y asignar FechaVeredicto
        cursor.execute("UPDATE EquivalenciaProcesos SET EstadoGeneral = 'Completado', FechaVeredicto = GETDATE() WHERE EquivalenciaID = ?", (equivalencia_id,))
        conn.commit()
        
        return jsonify({'success': True, 'message': 'Proceso finalizado correctamente'})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        conn.close()
