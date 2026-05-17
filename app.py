# app.py (versión final, corregida y organizada)

# app.py (nuevas importaciones)
import locale


from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_from_directory

# 1. Servicios de Autenticación
from services.auth_service import verify_user_login

# 2. Servicios de Gestión de Usuarios
from services.user_management_service import (
    create_user,
    get_all_users,
    get_user_by_id,
    update_user_status,
    validate_emails_exist
)

# 3. Servicios de Mensajería
from services.messaging_service import (
    send_message,
    get_received_messages,
    get_sent_messages,
    get_trashed_messages,
    get_message_details,
    get_attachment_if_authorized,
    update_message_status_for_recipient,
    update_message_status_for_sender,
    permanently_delete_message_for_recipient,
)

# 4. Servicios de Bitácora
from services.bitacora_service import get_bitacora_logs, get_bitacora_log_by_id

app = Flask(__name__, template_folder='views')
app.secret_key = 'TU_SECRET_KEY_AQUI'
try:
    locale.setlocale(locale.LC_TIME, 'Spanish_Spain.1252')
except locale.Error:
    try:
        locale.setlocale(locale.LC_TIME, 'es_ES.UTF-8')
    except locale.Error:
        print("Advertencia: No se pudo establecer el local a español para las fechas.")


# 5. Convalidaciones
from services.convalidaciones_service import (get_all_processes,
create_new_process,
save_anexo_v_and_update_process,
get_process_details,
extract_data_from_anexo_v,
delete_process_completely,
update_process_data_manually,
get_historial_documents,
get_materias_for_document,
delete_historial_document,
save_historial_and_extract_materias,
extract_materias_from_historial,
)
import os
import uuid
from services.Pasos_Covalidaciones.analisis_service import (
    perform_auto_analysis,
    get_analysis_data,
    update_materia_verdict,
    get_official_subjects_list
)

from database import get_db_connection
# 6. Convalidaciones importacion generacion de pdf
from flask import make_response
from services.pdf_generation.AnalisisC import AnalisisPDF
from services.pdf_generation.DictamenC import DictamenPDF
from flask import jsonify


# 7. Enlace para nuevo cebro de equivalencias 

from rutas_equivalencias import equivalencias_bp
app.register_blueprint(equivalencias_bp)

# 8. Enlace para Nuevas Funciones (Extensión)
from NuevasFunciones import nuevas_funciones_bp
app.register_blueprint(nuevas_funciones_bp)

# =====================================================================
# === RUTAS DE AUTENTICACIÓN Y PÁGINAS PÚBLICAS
# =====================================================================

@app.route('/')
def index():
    return redirect(url_for('login_page'))

@app.route('/login')
def login_page():
    if 'user_role' in session:
        if session['user_role'] == 'Control Escolar':
            return redirect(url_for('panel_usuarios'))
        elif session['user_role'] == 'Presidente de Academia':
            return redirect(url_for('presidente_inicio'))
        elif session['user_role'] == 'Jefe de Carrera':
            return redirect(url_for('jefe_carrera_inicio'))
    return render_template('login.html')

@app.route('/registro', methods=['GET', 'POST'])
def registro_page():
    if request.method == 'POST':
        user_data = request.get_json()
        if not user_data: return jsonify({"error": "No se recibieron datos."}), 400
        success, message = create_user(user_data)
        if success: return jsonify({"message": message}), 201
        else: return jsonify({"error": message}), 400
    return render_template('registro.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

# =====================================================================
# === RUTAS DEL PANEL DE CONTROL ESCOLAR (VISTAS PROTEGIDAS)
# =====================================================================

@app.route('/panel/usuarios')
def panel_usuarios():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return redirect(url_for('login_page'))
    # CORRECCIÓN: Se quitó 'panel/' de la ruta
    return render_template('ControlEscolar/usuarios.html', current_user_id=session['user_id'])

@app.route('/panel/solicitud/<int:user_id>')
def panel_solicitud(user_id):
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return redirect(url_for('login_page'))
    user = get_user_by_id(user_id)
    if user is None: return "Usuario no encontrado", 404
    # CORRECCIÓN: Se quitó 'panel/' de la ruta
    return render_template('ControlEscolar/solicitud.html', user=user)

@app.route('/panel/bitacora')
def panel_bitacora():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return redirect(url_for('login_page'))
    # CORRECCIÓN: Se quitó 'panel/' de la ruta
    return render_template('ControlEscolar/bitacora.html')

@app.route('/panel/bitacora/<int:log_id>')
def panel_bitacora_detalle(log_id):
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return redirect(url_for('login_page'))
    log_entry = get_bitacora_log_by_id(log_id)
    if log_entry is None: return "Registro de bitácora no encontrado", 404
    # CORRECCIÓN: Se quitó 'panel/' de la ruta
    return render_template('ControlEscolar/bitacora_detalle.html', log=log_entry)

@app.route('/control_escolar/bandeja')
def control_escolar_bandeja():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return redirect(url_for('login_page'))
    # Apunta a la plantilla compartida y le pasa sus variables
    return render_template('shared/_bandeja_base.html',
                           base_template='ControlEscolar/base_panel.html',
                           compose_route='control_escolar_redactar')
    
@app.route('/control_escolar/redactar')
def control_escolar_redactar():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return redirect(url_for('login_page'))

    all_users = get_all_users()
    # Ahora renderiza la plantilla compartida, pasándole las variables que necesita
    return render_template('shared/_redactar_base.html', 
                           base_template='ControlEscolar/base_panel.html', 
                           return_url=url_for('control_escolar_bandeja'),
                           all_users=all_users)
# =====================================================================
# === RUTAS DEL PANEL DE PRESIDENTE DE ACADEMIA (VISTAS PROTEGIDAS)
# =====================================================================

# =====================================================================
# === PESTAÑA INICIAL O DASHBOARD
# =====================================================================
@app.route('/presidente/inicio')
def presidente_inicio():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    # Estructura de datos separada para poder filtrar en el Frontend
    data = {
        'conv': {'total': 0, 'progreso': 0, 'completado': 0},
        'equiv': {'total': 0, 'progreso': 0, 'completado': 0},
        'recientes': []
    }

    try:
        # 1. ESTADÍSTICAS CONVALIDACIONES
        sql_conv = """
            SELECT 
                COUNT(*) as Total,
                SUM(CASE WHEN EstadoGeneral = 'En Progreso' THEN 1 ELSE 0 END),
                SUM(CASE WHEN EstadoGeneral = 'Completado' THEN 1 ELSE 0 END)
            FROM ConvalidacionProcesos WHERE UsuarioID_Presidente = ?
        """
        row_conv = cursor.execute(sql_conv, [user_id]).fetchone()
        if row_conv:
            data['conv']['total'] = row_conv[0] or 0
            data['conv']['progreso'] = row_conv[1] or 0
            data['conv']['completado'] = row_conv[2] or 0

        # 2. ESTADÍSTICAS EQUIVALENCIAS (Nueva Tabla)
        sql_equiv = """
            SELECT 
                COUNT(*) as Total,
                SUM(CASE WHEN EstadoGeneral = 'En Progreso' THEN 1 ELSE 0 END),
                SUM(CASE WHEN EstadoGeneral = 'Completado' THEN 1 ELSE 0 END) -- Nota: Ahora usamos 'Completado'
            FROM EquivalenciaProcesos WHERE UsuarioID_Presidente = ?
        """
        row_equiv = cursor.execute(sql_equiv, [user_id]).fetchone()
        if row_equiv:
            data['equiv']['total'] = row_equiv[0] or 0
            data['equiv']['progreso'] = row_equiv[1] or 0
            data['equiv']['completado'] = row_equiv[2] or 0


        # 3. LISTA RECIENTE (MEZCLADA)
        # CAMBIO: Aumentamos de TOP 5 a TOP 15 para tener historial para paginar
        cursor.execute("""
            SELECT TOP 15 ConvalidacionID as ID, NombreAlumno, EstadoGeneral, FechaCreacion, 'Convalidación' as Tipo
            FROM ConvalidacionProcesos WHERE UsuarioID_Presidente = ? ORDER BY FechaCreacion DESC
        """, [user_id])
        recientes_conv = [dict(zip([c[0] for c in cursor.description], r)) for r in cursor.fetchall()]

        cursor.execute("""
            SELECT TOP 15 EquivalenciaID as ID, NombreAlumno, EstadoGeneral, FechaCreacion, 'Equivalencia' as Tipo
            FROM EquivalenciaProcesos WHERE UsuarioID_Presidente = ? ORDER BY FechaCreacion DESC
        """, [user_id])
        recientes_equiv = [dict(zip([c[0] for c in cursor.description], r)) for r in cursor.fetchall()]

        lista_mix = recientes_conv + recientes_equiv
        lista_mix.sort(key=lambda x: x['FechaCreacion'], reverse=True)

        # CAMBIO: Enviamos hasta 20 o 30 registros para que el JS los pagine
        data['recientes'] = lista_mix[:20] 

    except Exception as e:
        print(f"Error en dashboard unificado: {e}")
    finally:
        conn.close()

    # Enviamos 'data' al HTML
    return render_template('PresidenteVista/inicio.html', data=data)
# =====================================================================
# === RUTAS DEL PANEL DE PRESIDENTE DE ACADEMIA (VISTAS PROTEGIDAS)
# =====================================================================
# =====================================================================
# === RUTAS DE EXPEDIENTES (GESTOR DE ARCHIVOS) ===
# =====================================================================

@app.route('/presidente/expedientes')
@app.route('/presidente/expedientes/<int:carpeta_id>')
def presidente_expedientes(carpeta_id=None):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    carpetas = []
    archivos = []
    carpeta_actual = None

    try:
        # Si NO estamos dentro de una carpeta, mostramos la lista de carpetas
        if carpeta_id is None:
            cursor.execute("SELECT * FROM ExpedienteCarpetas WHERE UsuarioID = ? ORDER BY FechaCreacion DESC", user_id)
            columns = [column[0] for column in cursor.description]
            carpetas = [dict(zip(columns, row)) for row in cursor.fetchall()]
        
        # Si ESTAMOS dentro de una carpeta, mostramos los archivos
        else:
            # 1. Validar que la carpeta sea mía
            cursor.execute("SELECT * FROM ExpedienteCarpetas WHERE CarpetaID = ? AND UsuarioID = ?", (carpeta_id, user_id))
            row = cursor.fetchone()
            if not row:
                return "Carpeta no encontrada o no autorizada", 403
            columns = [column[0] for column in cursor.description]
            carpeta_actual = dict(zip(columns, row))

            # 2. Obtener archivos
            cursor.execute("SELECT * FROM ExpedienteArchivos WHERE CarpetaID = ? ORDER BY FechaSubida DESC", carpeta_id)
            columns_files = [column[0] for column in cursor.description]
            archivos = [dict(zip(columns_files, row)) for row in cursor.fetchall()]

    except Exception as e:
        print(f"Error expedientes: {e}")
    finally:
        conn.close()

    return render_template('PresidenteVista/expedientes.html', 
                           carpetas=carpetas, 
                           archivos=archivos, 
                           carpeta_actual=carpeta_actual)

# --- API: Crear Carpeta ---
@app.route('/api/presidente/expedientes/crear-carpeta', methods=['POST'])
def api_crear_carpeta():
    if 'user_id' not in session: return jsonify({"success": False}), 403
    
    data = request.get_json()
    nombre = data.get('nombre')
    user_id = session['user_id']

    if not nombre: return jsonify({"success": False, "error": "Nombre vacío"})

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO ExpedienteCarpetas (UsuarioID, NombreCarpeta) VALUES (?, ?)", (user_id, nombre))
        conn.commit()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})
    finally:
        conn.close()

# --- API: Subir MÚLTIPLES Archivos a Carpeta ---
@app.route('/api/presidente/expedientes/subir-archivo', methods=['POST'])
def api_subir_archivo_expediente():
    if 'user_id' not in session: return jsonify({"success": False}), 403

    carpeta_id = request.form.get('carpeta_id')
    # CAMBIO IMPORTANTE: Usamos getlist para recibir varios archivos
    files = request.files.getlist('archivos') 

    if not files or not carpeta_id:
        return jsonify({"success": False, "error": "Faltan datos o archivos"})

    upload_folder = os.path.join(app.root_path, 'static', 'uploads_expedientes')
    if not os.path.exists(upload_folder): os.makedirs(upload_folder)

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # Iteramos sobre cada archivo recibido
        for file in files:
            if file.filename == '': continue # Saltar archivos vacíos

            nombre_original = file.filename
            nombre_servidor = f"{uuid.uuid4()}_{nombre_original}"
            ruta_completa = os.path.join(upload_folder, nombre_servidor)
            
            # Guardar físico
            file.save(ruta_completa)
            
            ruta_relativa = f"uploads_expedientes/{nombre_servidor}"

            # Guardar en BD (Uno por uno dentro del loop)
            cursor.execute("""
                INSERT INTO ExpedienteArchivos (CarpetaID, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo)
                VALUES (?, ?, ?, ?)
            """, (carpeta_id, nombre_original, nombre_servidor, ruta_relativa))
        
        conn.commit()
        return jsonify({"success": True})
        
    except Exception as e:
        print(f"Error subiendo archivos: {e}")
        return jsonify({"success": False, "error": str(e)})
    finally:
        conn.close()
# --- API: Renombrar Carpeta ---
@app.route('/api/presidente/expedientes/renombrar-carpeta', methods=['POST'])
def api_renombrar_carpeta():
    if 'user_id' not in session: return jsonify({"success": False}), 403
    data = request.get_json()
    carpeta_id = data.get('carpeta_id')
    nuevo_nombre = data.get('nuevo_nombre')

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE ExpedienteCarpetas SET NombreCarpeta = ? WHERE CarpetaID = ? AND UsuarioID = ?", 
                       (nuevo_nombre, carpeta_id, session['user_id']))
        conn.commit()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})
    finally:
        conn.close()
# --- API: Eliminar Archivo de Expediente ---
@app.route('/api/presidente/expedientes/eliminar-archivo', methods=['POST'])
def api_eliminar_archivo_expediente():
    if 'user_id' not in session: return jsonify({"success": False}), 403
    
    data = request.get_json()
    archivo_id = data.get('archivo_id')

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Obtenemos la ruta y verificamos que el archivo pertenezca a una carpeta de este usuario
        # (Join con ExpedienteCarpetas para seguridad)
        cursor.execute("""
            SELECT A.RutaArchivo, A.NombreArchivoServidor 
            FROM ExpedienteArchivos A
            JOIN ExpedienteCarpetas C ON A.CarpetaID = C.CarpetaID
            WHERE A.ArchivoID = ? AND C.UsuarioID = ?
        """, (archivo_id, session['user_id']))
        
        row = cursor.fetchone()
        if not row:
            return jsonify({"success": False, "error": "Archivo no encontrado o sin permiso"})
        
        ruta_relativa = row[0]
        # Construimos la ruta completa física en el servidor
        full_path = os.path.join(app.root_path, 'static', ruta_relativa)
        
        # 2. Borramos el registro de la Base de Datos
        cursor.execute("DELETE FROM ExpedienteArchivos WHERE ArchivoID = ?", (archivo_id,))
        conn.commit()
        
        # 3. Borramos el archivo físico del disco duro (si existe)
        if os.path.exists(full_path):
            os.remove(full_path)
            
        return jsonify({"success": True})
        
    except Exception as e:
        print(f"Error eliminando archivo: {e}")
        return jsonify({"success": False, "error": str(e)})
    finally:
        conn.close()
# --- API: Eliminar Carpeta Completa (BD y Físico) ---
@app.route('/api/presidente/expedientes/eliminar-carpeta', methods=['POST'])
def api_eliminar_carpeta():
    if 'user_id' not in session: return jsonify({"success": False}), 403
    
    data = request.get_json()
    carpeta_id = data.get('carpeta_id')
    user_id = session['user_id']

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # 1. Seguridad: Verificar que la carpeta pertenezca al usuario
        cursor.execute("SELECT CarpetaID FROM ExpedienteCarpetas WHERE CarpetaID = ? AND UsuarioID = ?", (carpeta_id, user_id))
        if not cursor.fetchone():
            return jsonify({"success": False, "error": "Carpeta no encontrada o sin permiso"})

        # 2. Obtener lista de archivos para borrarlos del DISCO DURO
        cursor.execute("SELECT RutaArchivo FROM ExpedienteArchivos WHERE CarpetaID = ?", (carpeta_id,))
        archivos = cursor.fetchall()

        for archivo in archivos:
            ruta_relativa = archivo[0]
            full_path = os.path.join(app.root_path, 'static', ruta_relativa)
            # Borrado físico
            if os.path.exists(full_path):
                try:
                    os.remove(full_path)
                except Exception as e:
                    print(f"No se pudo borrar archivo físico: {e}")

        # 3. Borrado en Base de Datos
        # Primero los archivos hijos
        cursor.execute("DELETE FROM ExpedienteArchivos WHERE CarpetaID = ?", (carpeta_id,))
        # Luego la carpeta padre
        cursor.execute("DELETE FROM ExpedienteCarpetas WHERE CarpetaID = ?", (carpeta_id,))
        
        conn.commit()
        return jsonify({"success": True})

    except Exception as e:
        print(f"Error eliminando carpeta: {e}")
        conn.rollback()
        return jsonify({"success": False, "error": str(e)})
    finally:
        conn.close()
# =====================================================================
# === RUTAS DE BANDEJA  ===
# =====================================================================
@app.route('/presidente/bandeja')
def presidente_bandeja():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))
    return render_template('shared/_bandeja_base.html',
                           base_template='PresidenteVista/base_presidente.html',
                           compose_route='presidente_redactar')
        
@app.route('/presidente/redactar')
def presidente_redactar():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))
    all_users = get_all_users()
    return render_template('shared/_redactar_base.html', 
                           base_template='PresidenteVista/base_presidente.html', 
                           return_url=url_for('presidente_bandeja'),
                           all_users=all_users)

# ===  @app.route('/presidente/equivalencias')
# === def presidente_equivalencias():
# ===     if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
# ===         return redirect(url_for('login_page'))
# ===     return render_template('PresidenteVista/Equivalencias.html')

# --- Rutas del Módulo de Convalidaciones ---

@app.route('/presidente/convalidaciones')
def presidente_convalidaciones():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))
    
    # 1. Obtener parámetros
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', 'all')
    search_query = request.args.get('search', '').strip() 
    month = request.args.get('month', '')
    year = request.args.get('year', '')
    user_id = session['user_id']
    
    per_page = 8
    offset = (page - 1) * per_page
    
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # 2. Construcción Dinámica del WHERE
        where_clauses = ["UsuarioID_Presidente = ?"]
        params = [user_id]

        # Filtro de Estado
        if status_filter == 'En Progreso':
            where_clauses.append("EstadoGeneral = 'En Progreso'")
        elif status_filter == 'Completado':
             # Ajuste para soportar ambos estados si es necesario, o solo 'Completado'
            where_clauses.append("EstadoGeneral = 'Completado'")
        
        # Filtro de Búsqueda
        if search_query:
            where_clauses.append("""
                (NombreAlumno LIKE ? OR 
                 NumeroControl LIKE ? OR 
                 CAST(ConvalidacionID AS NVARCHAR) LIKE ?)
            """)
            search_term = f"%{search_query}%"
            params.extend([search_term, search_term, search_term])
            
        # Filtro de Fecha (Mes y Año) - PRIORIDAD: FechaVeredicto, sino FechaCreacion
        if month and str(month).isdigit() and int(month) > 0:
            where_clauses.append("MONTH(ISNULL(FechaVeredicto, FechaCreacion)) = ?")
            params.append(int(month))
            
        if year and str(year).isdigit() and int(year) > 0:
            where_clauses.append("YEAR(ISNULL(FechaVeredicto, FechaCreacion)) = ?")
            params.append(int(year))
        
        # Unimos todo
        where_sql = " WHERE " + " AND ".join(where_clauses)

        # 3. Contar TOTAL
        count_query = f"SELECT COUNT(*) FROM ConvalidacionProcesos {where_sql}"
        cursor.execute(count_query, params)
        total_procesos = cursor.fetchone()[0]
        
        total_pages = (total_procesos + per_page - 1) // per_page

        # 4. Obtener Registros
        data_query = f"""
            SELECT * FROM ConvalidacionProcesos 
            {where_sql}
            ORDER BY FechaCreacion DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """
        params_query = params + [offset, per_page]
        
        cursor.execute(data_query, params_query)
        columns = [column[0] for column in cursor.description]
        procesos = [dict(zip(columns, row)) for row in cursor.fetchall()]

    except Exception as e:
        print(f"Error en dashboard: {e}")
        procesos = []
        total_pages = 1
    finally:
        conn.close()
    
    return render_template(
        'PresidenteVista/Convalencias.html', 
        procesos=procesos,
        current_page=page,
        total_pages=total_pages,
        current_status=status_filter,
        search_query=search_query,
        current_month=month,
        current_year=year
    )
@app.route('/presidente/convalidacion/crear')
def crear_nuevo_proceso():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))
    
    user_id = session['user_id']
    nuevo_id, message = create_new_process(user_id)
    
    if nuevo_id:
        return redirect(url_for('proceso_convalidacion_paso', convalidacion_id=nuevo_id))
    else:
        return redirect(url_for('presidente_convalidaciones'))


# proceso_convalidacion_paso

# =====================================================================
# === RUTA PRINCIPAL DE NAVEGACIÓN (CON LÓGICA DE ANEXO 6 AGREGADA) ===
# =====================================================================
# =====================================================================
# === RUTA PRINCIPAL DE NAVEGACIÓN (CON CANDADO DE FINALIZACIÓN) ===
# =====================================================================
@app.route('/presidente/convalidacion/<int:convalidacion_id>', methods=['GET', 'POST'])
def proceso_convalidacion_paso(convalidacion_id):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return redirect(url_for('login_page'))

    proceso = get_process_details(convalidacion_id)
    if not proceso: return "Proceso no encontrado.", 404

    # --- LÓGICA POST (MODIFICADA PARA NO ROMPER AJAX) ---
    if request.method == 'POST':
         upload_folder = os.path.join(app.root_path, 'static', 'uploads_convalidaciones')
         if not os.path.exists(upload_folder): os.makedirs(upload_folder)

         success = False
         message = "No se procesó ningún archivo."
         paso_destino = 1 

         # Lógica de guardado (igual que antes)
         if 'anexo_v_pdf' in request.files and request.files['anexo_v_pdf'].filename != '':
             file = request.files['anexo_v_pdf']
             success, message = save_anexo_v_and_update_process(convalidacion_id, file, upload_folder)
             paso_destino = 2 
         elif 'historial_pdf' in request.files and request.files['historial_pdf'].filename != '':
             file = request.files['historial_pdf']
             success, message, new_doc_id = save_historial_and_extract_materias(convalidacion_id, file, upload_folder)
             paso_destino = 2 
         
         # === LA CORRECCIÓN IMPORTANTE ESTÁ AQUÍ ===
         if success:
             # Si JavaScript nos pide respuesta (AJAX), le damos JSON con la URL destino
             if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
                 return jsonify({
                     "success": True, 
                     "redirect_url": url_for('proceso_convalidacion_paso', convalidacion_id=convalidacion_id, mostrar_paso=paso_destino)
                 })
             
             # Si es un formulario normal, redirigimos normal
             return redirect(url_for('proceso_convalidacion_paso', convalidacion_id=convalidacion_id, mostrar_paso=paso_destino))
         else:
             # Si falló, avisamos el error
             if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json:
                 return jsonify({"success": False, "error": message}), 400
             
             return f"Error: {message}", 400

    # --- LÓGICA GET (AQUÍ ESTÁ LA REDUCCIÓN INTELIGENTE) ---
    paso_completado_actual = proceso.get('PasoCompletado', 'Inicio')
    estado_general = proceso.get('EstadoGeneral')

    # 1. ¿EL PROCESO YA TERMINÓ?
    ya_finalizo = (paso_completado_actual == 'ProcesoTerminado' or estado_general == 'Completado')

    if ya_finalizo:
        # === CANDADO ACTIVADO ===
        # Si ya acabó, NO calculamos nada. Lo mandamos directo al final.
        paso_real_num = 4
        indice_completado = 4 # Marca todos los pasos como hechos visualmente
        plantilla_a_usar = 'PresidenteVista/generacionC.html'
    else:
        # === COMPORTAMIENTO NORMAL (Si sigue vivo) ===
        pasos_orden = ['Inicio', 'AnexoRecibido', 'HistorialCargado', 'AnalisisIniciado', 'AnalisisCompletado']
        indice_completado = pasos_orden.index(paso_completado_actual) if paso_completado_actual in pasos_orden else 0

        mapa_estados_a_paso = {
            'Inicio': 1, 'AnexoRecibido': 2, 'HistorialCargado': 3,
            'AnalisisIniciado': 3, 'AnalisisCompletado': 4
        }
        paso_segun_bd = mapa_estados_a_paso.get(paso_completado_actual, 1)

        # Control de Navegación (Validar que no se salten pasos)
        paso_solicitado = request.args.get('mostrar_paso', default=None)
        
        if paso_solicitado and paso_solicitado.isdigit():
            paso_req = int(paso_solicitado)
            # Solo permitimos ir al paso solicitado si es menor o igual al permitido por la BD
            if paso_req <= paso_segun_bd:
                paso_real_num = paso_req
            else:
                paso_real_num = paso_segun_bd
        else:
            paso_real_num = paso_segun_bd

        # Diccionario de plantillas
        plantillas = {
            1: 'PresidenteVista/crear_convalidacion.html',
            2: 'PresidenteVista/paso2_historial.html',
            3: 'PresidenteVista/paso3_analisis.html',
            4: 'PresidenteVista/generacionC.html',
        }
        plantilla_a_usar = plantillas.get(paso_real_num, 'PresidenteVista/crear_convalidacion.html')


    # 2. PREPARAR DATOS COMUNES
    template_data = {
        "proceso": proceso,
        "paso_actual_num": paso_real_num,
        "indice_completado": indice_completado,
        "es_solo_lectura": ya_finalizo, # Variable clave para el HTML
        "anexo6_info": None,
        "anexo7_info": None
    }
    
    # 3. CARGAR DATOS ESPECÍFICOS SEGÚN EL PASO
    
    # Si estamos en Paso 2 (Historial)
    if paso_real_num == 2:
        template_data["documentos_historial"] = get_historial_documents(convalidacion_id)
        template_data["materias"] = [] 
        template_data["materias_current_page"] = 1
        template_data["materias_total_pages"] = 1

    # Si estamos en Paso 4 (Generación/PDFs)
    if paso_real_num == 4:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            # Cargar Anexo 6
            cursor.execute("SELECT NombreArchivoOriginal, RutaArchivo, FechaCarga FROM ConvalidacionDocumentos WHERE ConvalidacionID = ? AND TipoDocumento = 'Anexo6_Generado'", [convalidacion_id])
            row6 = cursor.fetchone()
            if row6: template_data["anexo6_info"] = {'nombre': row6[0], 'ruta': row6[1], 'fecha': row6[2]}
            
            # Cargar Anexo 7
            cursor.execute("SELECT NombreArchivoOriginal, RutaArchivo, FechaCarga FROM ConvalidacionDocumentos WHERE ConvalidacionID = ? AND TipoDocumento = 'Anexo7_Generado'", [convalidacion_id])
            row7 = cursor.fetchone()
            if row7: template_data["anexo7_info"] = {'nombre': row7[0], 'ruta': row7[1], 'fecha': row7[2]}
        finally:
            conn.close()

    return render_template(plantilla_a_usar, **template_data)

     
# Visualizar datos.

@app.route('/api/presidente/convalidacion/previsualizar-anexo', methods=['POST'])
def previsualizar_anexo_api():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    if 'anexo_v_pdf' not in request.files:
        return jsonify({"success": False, "error": "No se envió ningún archivo."}), 400

    file = request.files['anexo_v_pdf']
    if file.filename == '':
        return jsonify({"success": False, "error": "Nombre de archivo vacío."}), 400

    # 1. OBTENER ID (Puede venir en el form-data o hay que extraerlo de la sesión/url si no viene)
    convalidacion_id = request.form.get('convalidacion_id')
    
    # Si no traemos ID, solo extraemos datos (comportamiento antiguo para evitar crash)
    if not convalidacion_id:
         result = extract_data_from_anexo_v(file)
         return jsonify(result)

    # 2. GUARDAR EL ARCHIVO FÍSICAMENTE Y EN BD AHORA MISMO
    upload_folder = os.path.join(app.root_path, 'static', 'uploads_convalidaciones')
    if not os.path.exists(upload_folder): 
        os.makedirs(upload_folder)

    # Usamos tu servicio que ya guarda y actualiza el estado
    success, message = save_anexo_v_and_update_process(convalidacion_id, file, upload_folder)

    if success:
        # 3. SI SE GUARDÓ, LEEMOS EL ARCHIVO PARA EXTRAER LOS DATOS Y MOSTRARLOS
        # Como save_anexo_v... mueve el puntero del archivo, lo reiniciamos o leemos la ruta
        # (Dependiendo de tu implementación de 'save...', puede que 'file' ya esté cerrado)
        # Para asegurar, leemos el archivo guardado:
        
        # Intentamos extraer del objeto file original si aún está abierto
        try:
            file.seek(0)
            datos = extract_data_from_anexo_v(file)
        except:
            # Si falló, devolvemos éxito genérico, el usuario verá los datos vacíos pero el archivo ya está
            datos = {}

        return jsonify({
            "success": True, 
            "message": "Archivo cargado correctamente.",
            "data": datos # Tu JS debe leer esto
        })
    else:
        return jsonify({"success": False, "error": message}), 500

@app.route('/api/presidente/convalidacion/eliminar', methods=['POST'])
def eliminar_proceso_api():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    data = request.get_json()
    convalidacion_id = data.get('convalidacion_id')
    if not convalidacion_id:
        return jsonify({"success": False, "error": "ID del proceso no proporcionado."}), 400

    upload_folder = os.path.join(app.root_path, 'uploads_convalidaciones')
    success, message = delete_process_completely(convalidacion_id, upload_folder)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500
    
    # NUEVA RUTA API PARA GUARDAR DATOS EDITADOS 

@app.route('/api/presidente/convalidacion/actualizar-datos', methods=['POST'])
def actualizar_datos_api():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    data = request.get_json()
    
    # === LOG DE DEPURACIÓN 1: Ver los datos crudos que llegan del navegador ===
    print("\n--- [API] Datos JSON recibidos ---")
    print(data)
    print("---------------------------------\n")
    # === FIN DEL LOG ===

    if not data or not data.get('convalidacion_id'):
        return jsonify({"success": False, "error": "Datos incompletos."}), 400
    
    convalidacion_id = data.get('convalidacion_id')
    success, message = update_process_data_manually(convalidacion_id, data)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500
    
# === ¡NUEVA RUTA API PARA PREVISUALIZAR MATERIAS DEL HISTORIAL! ===
@app.route('/api/presidente/convalidacion/previsualizar-historial', methods=['POST'])
def previsualizar_historial_api():
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    if 'historial_pdf' not in request.files:
        return jsonify({"success": False, "error": "No se envió ningún archivo."}), 400

    file = request.files['historial_pdf']
    if file.filename == '':
        return jsonify({"success": False, "error": "Nombre de archivo vacío."}), 400

    # Llama a la función de extracción de materias pero NO GUARDA NADA
    materias_extraidas = extract_materias_from_historial(file)

    if materias_extraidas is None: # Si la función devuelve None por un error grave
        return jsonify({"success": False, "error": "Error al procesar el PDF."}), 500
        
    # Devuelve la lista de materias encontradas (puede ser vacía si no encontró válidas)
    return jsonify({"success": True, "materias": materias_extraidas})


    # Limpiar historial)


    
    # =====================================================================
# === API PARA LÓGICA DE HISTORIALES MÚLTIPLES
# =====================================================================

@app.route('/api/presidente/convalidacion/documento/<int:documento_id>/materias')
def api_get_materias_por_documento(documento_id):
    """
    Devuelve la lista paginada de materias para UN solo documento.
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    # (Aquí podrías añadir una validación para asegurar que el documento_id
    # pertenece a un proceso del usuario logueado, por seguridad)

    page = request.args.get('page', 1, type=int)
    per_page = 10 # Puedes ajustar esto

    materias_data = get_materias_for_document(documento_id, page=page, per_page=per_page)
    
    # Calculamos el total de páginas aquí
    total_pages = (materias_data['total'] + per_page - 1) // per_page
    
    return jsonify({
        "success": True,
        "materias": materias_data['materias'],
        "total": materias_data['total'],
        "current_page": page,
        "total_pages": total_pages
    })

@app.route('/api/presidente/convalidacion/documento/eliminar', methods=['POST'])
def api_eliminar_documento_historial():
    """
    Elimina un solo documento de historial y sus materias asociadas (vía CASCADE).
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    data = request.get_json()
    documento_id = data.get('documento_id')

    if not documento_id:
        return jsonify({"success": False, "error": "ID de documento no proporcionado."}), 400

    # (Aquí también iría una validación de seguridad)

    upload_folder = os.path.join(app.root_path, 'uploads_convalidaciones')
    success, message = delete_historial_document(documento_id, upload_folder)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500
    
# =====================================================================
# === RUTA FALTANTE PARA SUBIDA AJAX (PASO 2) ===
# =====================================================================

@app.route('/api/presidente/convalidacion/historial/subir/<int:convalidacion_id>', methods=['POST'])
def api_subir_historial(convalidacion_id):
    """
    Recibe el archivo PDF del historial vía AJAX, lo guarda y extrae materias.
    Devuelve JSON en lugar de redirigir HTML.
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    if 'historial_pdf' not in request.files:
        return jsonify({"success": False, "error": "No se envió archivo"}), 400
        
    file = request.files['historial_pdf']
    if file.filename == '':
        return jsonify({"success": False, "error": "Nombre vacío"}), 400

    upload_folder = os.path.join(app.root_path, 'uploads_convalidaciones')
    
    # Usamos tu función existente para guardar y extraer
    # Asegúrate de tener importada 'save_historial_and_extract_materias'
    success, message, new_doc_id = save_historial_and_extract_materias(convalidacion_id, file, upload_folder)
    
    if success:
        return jsonify({"success": True, "message": message, "doc_id": new_doc_id})
    else:
        return jsonify({"success": False, "error": message}), 500
# =====================================================================
# === RUTAS PARA EL PASO 3: ANÁLISIS Y AUTO-MATCH ===
# =====================================================================

@app.route('/api/presidente/convalidacion/analisis/iniciar', methods=['POST'])
def api_iniciar_analisis_auto():
    """
    Ejecuta el algoritmo de comparación (Auto-Match).
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    data = request.get_json()
    convalidacion_id = data.get('convalidacion_id')

    if not convalidacion_id:
        return jsonify({"success": False, "error": "Faltan datos."}), 400

    # Llamamos a la función de tu nuevo servicio
    success, message = perform_auto_analysis(convalidacion_id)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500


@app.route('/api/presidente/convalidacion/analisis/datos/<int:convalidacion_id>', methods=['GET'])
def api_obtener_datos_analisis(convalidacion_id):
    """
    Obtiene la lista de materias (Origen vs Destino) para llenar la tabla.
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    # Llamamos a la función de tu nuevo servicio
    datos = get_analysis_data(convalidacion_id)
    
    return jsonify({"success": True, "data": datos})


@app.route('/api/presidente/convalidacion/materia/verdict', methods=['POST'])
def api_guardar_veredicto_materia():
    """
    Guarda la decisión manual (cambio de % o materia oficial) de una fila.
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    data = request.get_json()
    
    materia_id = data.get('materia_id')
    oficial_id = data.get('oficial_id') # Puede ser ID o vacío
    porcentaje = data.get('porcentaje')
    estatus = data.get('estatus') # 'Aceptada', 'Pendiente', etc.

    success, message = update_materia_verdict(materia_id, oficial_id, porcentaje, estatus)

    if success:
        return jsonify({"success": True, "message": message})
    else:
        return jsonify({"success": False, "error": message}), 500
    
@app.route('/api/presidente/convalidacion/catalogo/oficiales/<int:convalidacion_id>', methods=['GET'])
def api_obtener_catalogo_oficial(convalidacion_id):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    materias = get_official_subjects_list(convalidacion_id)
    return jsonify({"success": True, "data": materias})
                       
# =====================================================================
# === RUTAS PARA EL PASO 4: GENERACION DE PDFS ===
# =====================================================================
@app.route('/api/presidente/convalidacion/analisis/finalizar', methods=['POST'])
def api_finalizar_analisis():
    """
    Cierra el paso de Análisis y avanza al paso de Veredicto (Generación de PDF).
    """
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({"success": False, "error": "No autorizado"}), 403

    data = request.get_json()
    convalidacion_id = data.get('convalidacion_id')

    if not convalidacion_id:
        return jsonify({"success": False, "error": "Faltan datos."}), 400

    # Actualizamos el estado en la BD usando pyodbc directo o una función de servicio
    # Aquí lo haré directo para rapidez, pero idealmente úsalo en services
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("UPDATE ConvalidacionProcesos SET PasoCompletado = 'AnalisisCompletado' WHERE ConvalidacionID = ?", convalidacion_id)
        conn.commit()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn: conn.close()

# =====================================================================
# === RUTAS DE GENERACION DE PDFS CONVALIDACIONES===
# =====================================================================
# --- RUTAS DE PRUEBA PDF ---

# =====================================================================
# === GENERACIÓN DE PDF - ANEXO 6 (FINAL: CON GUARDADO EN BD) ===
# =====================================================================
@app.route('/api/presidente/convalidacion/analisis/generar/<int:convalidacion_id>', methods=['GET'])
def api_generar_analisis_pdf(convalidacion_id):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return "No autorizado", 403

    # 1. Obtener datos del proceso
    proceso = get_process_details(convalidacion_id)
    if not proceso:
        return "Proceso no encontrado", 404

    # 2. Obtener materias y mapear datos
    materias_db = get_analysis_data(convalidacion_id)
    lista_materias = []
    
    # DEBUG: Para verificar en consola si algo falla
    if materias_db and len(materias_db) > 0:
        print("DEBUG - LLAVES MATERIA:", materias_db[0].keys())

    for m in materias_db:
        # Usamos tu corrección de llaves (NombreOriginal / ClaveOriginal)
        nombre_origen = m.get('NombreOriginal') or m.get('NombreMateria') or ''
        clave_origen = m.get('ClaveOriginal') or m.get('ClaveMateria') or ''
        
        item = {
            'estatus': m.get('Estatus'), 
            'nombre_origen': nombre_origen, 
            'clave_origen': clave_origen,
            'calificacion_origen': m.get('Calificacion', 0),
            'nombre_destino': m.get('NombreOficial', ''),
            'clave_destino': m.get('ClaveOficial', ''),
            'porcentaje': m.get('PorcentajeEquivalencia', 100)
        }
        lista_materias.append(item)

    # 3. Obtener Presidente
    nombre_presidente = "Desconocido"
    id_presidente = proceso.get('UsuarioID_Presidente')
    
    if id_presidente:
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            query = "SELECT Nombre + ' ' + ApellidoPaterno + ' ' + ISNULL(ApellidoMaterno, '') as NombreCompleto FROM Usuarios WHERE UsuarioID = ?"
            cursor.execute(query, id_presidente)
            row = cursor.fetchone()
            if row: nombre_presidente = row[0].strip()
        finally: conn.close()
    else:
        nombre_presidente = session.get('user_name', 'Presidente')

    # 4. Lógica de Siglas (MCT, ISC, etc.)
    clave_destino = proceso.get('ClavePlanSolicitado', '')
    siglas_carrera = "ESTUDIOS PROFESIONALES" 

    if clave_destino and '-' in clave_destino:
        primera_parte = clave_destino.split('-')[0]
        if len(primera_parte) > 1: 
            siglas_carrera = primera_parte[1:]

    # 5. Preparar diccionarios para el PDF
    datos_generales = {
        'nombre_alumno': proceso.get('NombreAlumno', 'N/A'),
        'carrera_origen': proceso.get('CarreraOrigen', 'N/A'),
        'plan_origen': proceso.get('ClavePlanOrigen', 'N/A'),
        'institucion_origen': proceso.get('InstitutoProcedencia', 'N/A'),
        'carrera_destino': proceso.get('CarreraSolicitada', 'N/A'),
        'plan_destino': proceso.get('ClavePlanSolicitado', 'N/A')
    }

    firmas = {
        'nombre_presidente': nombre_presidente,
        'cargo_presidente': f"Presidente de la Academia de {siglas_carrera}",
        'nombre_destinatario': proceso.get('NombreDestinatario', ''),
        'cargo_destinatario': f"Jefe de División de {siglas_carrera}"
    }

    # 6. Generar PDF
    pdf = AnalisisPDF()
    try:
        # Generamos el PDF en memoria (bytes)
        pdf_bytes = pdf.generar_documento(datos_generales, lista_materias, firmas)
        
        # --- AQUÍ EMPIEZA LA PARTE DE GUARDADO ---
        
        # A. Definir Nombres de Archivo
        # Ejemplo: Anexo6_Analisis_20210410.pdf
        nombre_original = f"Anexo6_Analisis_{proceso.get('NumeroControl')}.pdf"
        # Nombre único para el servidor (para evitar que se sobrescriban si hay duplicados)
        nombre_servidor = f"{uuid.uuid4()}_{nombre_original}"
        
        # B. Definir Ruta donde se guardará (static/uploads_convalidaciones)
        upload_folder = os.path.join(app.root_path, 'static', 'uploads_convalidaciones')
        
        # Crear la carpeta si no existe
        if not os.path.exists(upload_folder):
            os.makedirs(upload_folder)
            
        ruta_completa = os.path.join(upload_folder, nombre_servidor)
        
        # C. Guardar el archivo físico en el disco duro
        with open(ruta_completa, 'wb') as f:
            f.write(pdf_bytes)
            
        # D. Guardar el registro en la Base de Datos (SQL)
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            # 1. Borramos si ya existía un Anexo 6 anterior para este alumno (limpieza)
            cursor.execute("DELETE FROM ConvalidacionDocumentos WHERE ConvalidacionID = ? AND TipoDocumento = 'Anexo6_Generado'", convalidacion_id)
            
            # 2. Insertamos el nuevo registro
            ruta_relativa = f"uploads_convalidaciones/{nombre_servidor}"
            
            query_insert = """
                INSERT INTO ConvalidacionDocumentos 
                (ConvalidacionID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo, FechaCarga)
                VALUES (?, ?, ?, ?, ?, GETDATE())
            """
            cursor.execute(query_insert, (convalidacion_id, 'Anexo6_Generado', nombre_original, nombre_servidor, ruta_relativa))
            conn.commit()
            print(f"ÉXITO: PDF guardado en BD y en {ruta_relativa}")
        except Exception as e:
            print(f"ERROR SQL al guardar documento: {e}")
            # No detenemos el programa, solo avisamos en consola
        finally:
            conn.close()

        # 7. Finalmente, devolvemos el PDF al navegador para que el usuario lo vea
        response = make_response(bytes(pdf_bytes))
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename={nombre_original}'
        return response

    except Exception as e:
        print(f"Error CRÍTICO generando PDF: {e}")
        return f"Error al generar el PDF: {str(e)}", 500
# =====================================================================
# === GENERACIÓN DE PDF - ANEXO 7 (DICTAMEN TÉCNICO) ===
# =====================================================================
@app.route('/api/presidente/convalidacion/dictamen/generar/<int:convalidacion_id>', methods=['GET'])
def api_generar_dictamen_pdf(convalidacion_id):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return "No autorizado", 403

    proceso = get_process_details(convalidacion_id)
    if not proceso: return "Proceso no encontrado", 404

    # Obtener todas las materias
    materias_db = get_analysis_data(convalidacion_id)
    lista_materias_aceptadas = []
    
    # --- FILTRADO Y MAPEO PARA ANEXO 7 ---
    for m in materias_db:
        estatus = m.get('Estatus')
        # SOLO MATERIAS ACEPTADAS
        if estatus in ['Aceptada', 'Pre-Aceptada']:
            
            nombre_origen = m.get('NombreOriginal') or m.get('NombreMateria') or ''
            # Nota: En tu debug vi que la BD trae 'CreditosOficiales'
            creditos = m.get('CreditosOficiales') or 0 
            
            item = {
                'nombre_origen': nombre_origen,
                'calificacion_origen': m.get('Calificacion', 0),
                'nombre_destino': m.get('NombreOficial', ''),
                'creditos': creditos 
            }
            lista_materias_aceptadas.append(item)

    # --- LÓGICA DE SIGLAS (MCT, ISC...) ---
    clave_destino = proceso.get('ClavePlanSolicitado', '')
    siglas_carrera = "ESTUDIOS PROFESIONALES"
    if clave_destino and '-' in clave_destino:
        primera_parte = clave_destino.split('-')[0]
        if len(primera_parte) > 1: siglas_carrera = primera_parte[1:]

    datos_generales = {
        'nombre_alumno': proceso.get('NombreAlumno', 'N/A'),
        'carrera_origen': proceso.get('CarreraOrigen', 'N/A'),
        'plan_origen': proceso.get('ClavePlanOrigen', 'N/A'),
        'institucion_origen': proceso.get('InstitutoProcedencia', 'N/A'),
        'carrera_destino': proceso.get('CarreraSolicitada', 'N/A'),
        'plan_destino': proceso.get('ClavePlanSolicitado', 'N/A')
    }

    firmas = {
        'nombre_destinatario': proceso.get('NombreDestinatario', ''),
        'cargo_destinatario': f"Jefe de División de {siglas_carrera}"
    }

    # GENERAR PDF
    pdf = DictamenPDF()
    try:
        pdf_bytes = pdf.generar_documento(datos_generales, lista_materias_aceptadas, firmas)
        
        # --- GUARDADO EN DISCO Y BD ---
        nombre_original = f"Anexo7_Dictamen_{proceso.get('NumeroControl')}.pdf"
        nombre_servidor = f"{uuid.uuid4()}_{nombre_original}"
        
        upload_folder = os.path.join(app.root_path, 'static', 'uploads_convalidaciones')
        if not os.path.exists(upload_folder): os.makedirs(upload_folder)
            
        ruta_completa = os.path.join(upload_folder, nombre_servidor)
        
        with open(ruta_completa, 'wb') as f:
            f.write(pdf_bytes)
            
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            # Borrar anterior si existe
            cursor.execute("DELETE FROM ConvalidacionDocumentos WHERE ConvalidacionID = ? AND TipoDocumento = 'Anexo7_Generado'", convalidacion_id)
            
            ruta_relativa = f"uploads_convalidaciones/{nombre_servidor}"
            
            query_insert = """
                INSERT INTO ConvalidacionDocumentos 
                (ConvalidacionID, TipoDocumento, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo, FechaCarga)
                VALUES (?, ?, ?, ?, ?, GETDATE())
            """
            cursor.execute(query_insert, (convalidacion_id, 'Anexo7_Generado', nombre_original, nombre_servidor, ruta_relativa))
            conn.commit()
            print("PDF Anexo 7 guardado en BD exitosamente.")
        except Exception as e:
            print(f"Error BD Anexo 7: {e}")
        finally:
            conn.close()

        response = make_response(bytes(pdf_bytes))
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename={nombre_original}'
        return response

    except Exception as e:
        print(f"Error Dictamen PDF: {e}")
        return f"Error: {str(e)}", 500
    
# =====================================================================
# === FINALIZAR PROCESO (CERRAR CONVALIDACIÓN) ===
# =====================================================================
@app.route('/api/presidente/convalidacion/finalizar/<int:convalidacion_id>', methods=['POST'])
def api_finalizar_convalidacion(convalidacion_id):
    if 'user_role' not in session or session['user_role'] != 'Presidente de Academia':
        return jsonify({'success': False, 'message': 'No autorizado'}), 403

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # Actualizamos 3 cosas:
        # 1. EstadoGeneral -> 'Completado'
        # 2. PasoCompletado -> 'ProcesoTerminado' (Para que ya no salga en pendientes)
        # 3. FechaVeredicto -> GETDATE() (La fecha y hora exacta de hoy)
        
        query = """
            UPDATE ConvalidacionProcesos
            SET EstadoGeneral = 'Completado',
                PasoCompletado = 'ProcesoTerminado',
                FechaVeredicto = GETDATE()
            WHERE ConvalidacionID = ?
        """
        cursor.execute(query, [convalidacion_id])
        conn.commit()
        
        return jsonify({'success': True, 'message': 'Proceso finalizado correctamente'})

    except Exception as e:
        print(f"Error al finalizar proceso: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        conn.close()

# =====================================================================
# === RUTAS DE API (PARA JAVASCRIPT)
# =====================================================================
@app.route('/api/validate_emails', methods=['POST'])
def api_validate_emails():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403
    
    data = request.get_json()
    recipients_emails_str = data.get('recipients', '')
    
    success, message = validate_emails_exist(recipients_emails_str)
    
    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 400
    
@app.route('/login_submit', methods=['POST'])
def login_submit():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    role = data.get('role')
    success, result = verify_user_login(email, password, role)

    if success:
        session['user_id'] = result['user_id']
        session['user_role'] = result['role']
        session['full_name'] = result['full_name']
        
        redirect_url = ''
        if result['role'] == 'Control Escolar':
            redirect_url = url_for('panel_usuarios')
        elif result['role'] == 'Presidente de Academia':
            redirect_url = url_for('presidente_inicio')
        
        return jsonify({"status": "SUCCESS", "redirect_url": redirect_url}), 200
    else:
        return jsonify({"status": result}), 401

@app.route('/api/users')
def get_all_users_api():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return jsonify({"error": "No autorizado"}), 403
    users = get_all_users()
    return jsonify(users)

@app.route('/api/user/status', methods=['POST'])
def update_user_status_api():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return jsonify({"error": "No autorizado"}), 403
    admin_id = session['user_id']
    data = request.get_json()
    user_id = data.get('user_id')
    new_status = data.get('new_status')
    if not user_id or not new_status:
        return jsonify({"error": "Faltan datos"}), 400
    success = update_user_status(user_id, new_status, admin_id)
    if success:
        return jsonify({"message": "Estado actualizado"}), 200
    else:
        return jsonify({"error": "No se pudo actualizar el estado"}), 500

@app.route('/api/bitacora')
def get_bitacora_api():
    if 'user_role' not in session or session['user_role'] != 'Control Escolar':
        return jsonify({"error": "No autorizado"}), 403
    logs = get_bitacora_logs()
    return jsonify(logs)

@app.route('/api/mensajes/recibidos')
def api_get_recibidos():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403
    
    user_id = session['user_id']
    search_term = request.args.get('search', None)
    page = request.args.get('page', 1, type=int)

    result = get_received_messages(user_id, search_term=search_term, page=page)
    
    return jsonify(result)

@app.route('/api/mensaje/<int:message_id>')
def api_get_mensaje_detalle(message_id):
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403
    user_id = session['user_id']
    details = get_message_details(user_id, message_id)
    if details:
        return jsonify(details)
    else:
        return jsonify({"error": "Mensaje no encontrado o sin permiso"}), 404
        
@app.route('/api/mensaje/enviar', methods=['POST'])
def api_enviar_mensaje():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403
    sender_id = session['user_id']
    recipients_emails_str = request.form.get('recipients', '')
    subject = request.form.get('subject', 'Sin Asunto')
    body = request.form.get('body', '')
    files = request.files.getlist('attachments')
    success, message = send_message(sender_id, recipients_emails_str, subject, body, files)
    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 400
    
@app.route('/descargar_adjunto/<int:attachment_id>')
def descargar_adjunto(attachment_id):
    if 'user_id' not in session:
        return "Acceso no autorizado", 403

    user_id = session['user_id']
    attachment_info = get_attachment_if_authorized(user_id, attachment_id)

    if attachment_info:
        try:
            return send_from_directory(
                directory=app.root_path,
                path=attachment_info['path'],
                as_attachment=True,
                download_name=attachment_info['filename']
            )
        except FileNotFoundError:
            return "Archivo no encontrado en el servidor.", 404
    else:
        return "No tienes permiso para descargar este archivo o no existe.", 403     

@app.route('/api/mensaje/estado', methods=['POST'])
def api_actualizar_estado_mensaje():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403

    data = request.get_json()
    message_id = data.get('message_id')
    new_status = data.get('new_status')

    if not message_id or not new_status:
        return jsonify({"error": "Faltan datos (message_id, new_status)"}), 400

    user_id = session['user_id']
    success, message = update_message_status_for_recipient(user_id, message_id, new_status)

    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 403
    
@app.route('/api/mensajes/enviados')
def api_get_enviados():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403
    user_id = session['user_id']
    search_term = request.args.get('search', None)
    page = request.args.get('page', 1, type=int)
    result = get_sent_messages(user_id, search_term=search_term, page=page)
    return jsonify(result)

@app.route('/api/mensajes/papelera')
def api_get_papelera():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403
    user_id = session['user_id']
    search_term = request.args.get('search', None)
    page = request.args.get('page', 1, type=int)
    result = get_trashed_messages(user_id, search_term=search_term, page=page)
    return jsonify(result)

@app.route('/api/mensaje/estado_remitente', methods=['POST'])
def api_actualizar_estado_remitente():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403

    data = request.get_json()
    message_id = data.get('message_id')
    new_status = data.get('new_status')

    if not message_id or not new_status:
        return jsonify({"error": "Faltan datos"}), 400

    user_id = session['user_id']
    success, message = update_message_status_for_sender(user_id, message_id, new_status)

    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 403
    
@app.route('/api/mensaje/eliminar_permanente', methods=['POST'])
def api_eliminar_permanente():
    if 'user_id' not in session:
        return jsonify({"error": "No autorizado"}), 403

    data = request.get_json()
    message_id = data.get('message_id')
    user_id = session['user_id']

    success, message = permanently_delete_message_for_recipient(user_id, message_id)

    if success:
        return jsonify({"message": message}), 200
    else:
        return jsonify({"error": message}), 500
    

@app.route('/api/compose_form')
def api_compose_form():
    if 'user_id' not in session:
        return "No autorizado", 403
    
    # Esta ruta simplemente devuelve el HTML del formulario
    return render_template('shared/_redactar_form.html')
# =====================================================================


# =====================================================================
# === RUTAS DEL JEFE DE CARRERA
# =====================================================================

@app.route('/jefe-carrera/inicio')
def jefe_carrera_inicio():
    if 'user_role' not in session or session['user_role'] != 'Jefe de Carrera':
        return redirect(url_for('login_page'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    data = {
        'total': 0, 
        'pendientes': 0, 
        'realizados': 0,
        'recientes': []
    }

    try:
        # 1. ESTADÍSTICAS FIRMAS (Tabla subidosFirmas)
        sql_stats = """
            SELECT 
                COUNT(*) as Total,
                SUM(CASE WHEN Estado = 'Pendiente' THEN 1 ELSE 0 END) as Pendientes,
                SUM(CASE WHEN Estado = 'Realizado' THEN 1 ELSE 0 END) as Realizados
            FROM subidosFirmas
            WHERE UsuarioID = ?
        """
        cursor.execute(sql_stats, (user_id,))
        row = cursor.fetchone()
        if row:
            data['total'] = row[0] or 0
            data['pendientes'] = row[1] or 0
            data['realizados'] = row[2] or 0

        # 2. RECIENTES
        sql_recientes = """
            SELECT TOP 5 ID, NombreCaso, FechaSubida, Estado 
            FROM subidosFirmas
            WHERE UsuarioID = ?
            ORDER BY FechaSubida DESC
        """
        cursor.execute(sql_recientes, (user_id,))
        columns = [column[0] for column in cursor.description]
        data['recientes'] = [dict(zip(columns, r)) for r in cursor.fetchall()]

    except Exception as e:
        print(f"Error en dashboard Jefe Carrera: {e}")
    finally:
        conn.close()

    return render_template('JefeDeCarrera/Inicio.html', data=data)

@app.route('/jefe-carrera/bandeja')
def jefe_carrera_bandeja():
    if 'user_role' not in session or session['user_role'] != 'Jefe de Carrera':
        return redirect(url_for('login_page'))
    return render_template('shared/_bandeja_base.html',
                           base_template='JefeDeCarrera/base_Jefe.html',
                           compose_route='jefe_carrera_redactar')

@app.route('/jefe-carrera/redactar', methods=['GET', 'POST'])
def jefe_carrera_redactar():
    if 'user_role' not in session or session['user_role'] != 'Jefe de Carrera':
        return redirect(url_for('login_page'))

    if request.method == 'POST':
        destinatario_id = request.form.get('destinatario_id')
        asunto = request.form.get('asunto')
        contenido = request.form.get('contenido')
        file = request.files.get('adjunto')
        
        exito, mensaje = send_message(session['user_id'], destinatario_id, asunto, contenido, file)
        if exito:
            return jsonify({'success': True, 'message': 'Mensaje enviado correctamente'})
        else:
            return jsonify({'success': False, 'message': mensaje})

    users = get_all_users()
    destinatarios = [u for u in users if u['UsuarioID'] != session['user_id']]
    
    return render_template('shared/_redactar_form.html', 
                           base_template='JefeDeCarrera/base_Jefe.html',
                           destinatarios=destinatarios,
                           back_route='jefe_carrera_bandeja')

if __name__ == '__main__':
    app.run(debug=True)