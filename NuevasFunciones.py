from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify, send_file
from database import get_db_connection

# Crear el Blueprint
nuevas_funciones_bp = Blueprint('nuevas_funciones_bp', __name__)

# --- RUTA DE PRUEBA (Para verificar que funciona) ---
@nuevas_funciones_bp.route('/nuevas-funciones/test')
def test_nuevas_funciones():
    if 'user_role' not in session:
        return jsonify({'status': 'error', 'message': 'No autenticado'}), 401
    
    return jsonify({
        'status': 'success', 
        'message': 'El módulo NuevasFunciones está activo y conectado correctamente.',
        'user': session.get('full_name')
    })

# --- RUTA: MI PERFIL (Visualizar Información de Usuario) ---
from services.user_management_service import get_user_by_id

@nuevas_funciones_bp.route('/mi-perfil')
def mi_perfil():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    user_id = session['user_id']
    user = get_user_by_id(user_id)
    
    if not user:
        return "Usuario no encontrado", 404

    # Consulta para obtener la firma electrónica
    firma = None
    try:
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT Firma FROM FirmaElectronica WHERE IDUsuario = ?", user_id)
            result_firma = cursor.fetchone()
            if result_firma:
                firma = result_firma[0]
            conn.close()
    except Exception as e:
        print(f"Error al obtener firma: {e}")

    # Determinar qué plantilla base usar según el rol
    role = session.get('user_role')
    if role == 'Presidente de Academia':
        base_template = 'PresidenteVista/base_presidente.html'
    elif role == 'Control Escolar':
        base_template = 'ControlEscolar/base_panel.html'
    elif role == 'Jefe de Carrera':
        base_template = 'JefeDeCarrera/base_Jefe.html'
    else:
        # Fallback genérico
        base_template = 'PresidenteVista/base_presidente.html' 

    return render_template('shared/InformacionUsuario.html', user=user, firma=firma, base_template=base_template)

# --- RUTA: GUARDAR FIRMA ELECTRÓNICA ---
from services.FirmaElectronicaRU import guardar_firma_digital

@nuevas_funciones_bp.route('/guardar-firma', methods=['POST'])
def guardar_firma():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Sesión no válida'}), 401

    data = request.get_json()
    if not data or 'imagen' not in data:
        return jsonify({'status': 'error', 'message': 'No se recibieron datos de la imagen'}), 400

    base64_img = data['imagen']
    user_id = session['user_id']

    success, message = guardar_firma_digital(user_id, base64_img)

    if success:
        return jsonify({'status': 'success', 'message': message})
    else:
        return jsonify({'status': 'error', 'message': message}), 400

from werkzeug.utils import secure_filename
import os
import uuid
from datetime import datetime
from services.PDFSigningService import estampar_firma

# Configuración de carpetas
UPLOAD_PDF_FOLDER = os.path.join(os.getcwd(), 'static', 'uploadsPDF')
if not os.path.exists(UPLOAD_PDF_FOLDER):
    os.makedirs(UPLOAD_PDF_FOLDER)

# --- RUTA: VISTA DE GESTIÓN DE FIRMAS Y LISTADO DE PDFs ---
@nuevas_funciones_bp.route('/mis-firmas')
def mis_firmas():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    user_id = session['user_id']
    user = get_user_by_id(user_id)
    
    if not user: return "Usuario no encontrado", 404

    # 1. Obtener Firma existente (para saber si puede firmar)
    firma_existente = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT Firma FROM FirmaElectronica WHERE IDUsuario = ?", user_id)
        row = cursor.fetchone()
        if row: firma_existente = row[0]
        
        # 2. Obtener Documentos Subidos
        cursor.execute("""
            SELECT ID, NombreCaso, ArchivoPDF, FechaSubida, Estado 
            FROM subidosFirmas 
            WHERE UsuarioID = ? 
            ORDER BY FechaSubida DESC
        """, user_id)
        
        # Convertir a lista de diccionarios
        documentos = []
        columns = [column[0] for column in cursor.description]
        for row_doc in cursor.fetchall():
            documentos.append(dict(zip(columns, row_doc)))
            
    except Exception as e:
        print(f"Error cargando firmas/docs: {e}")
        documentos = []
    finally:
        if conn: conn.close()

    # Base Template
    role = session.get('user_role')
    base_template = 'PresidenteVista/base_presidente.html'
    if role == 'Control Escolar': base_template = 'ControlEscolar/base_panel.html'
    elif role == 'Jefe de Carrera': base_template = 'JefeDeCarrera/base_Jefe.html'

    return render_template('shared/Firmas.html', 
                           user=user, 
                           base_template=base_template,
                           firma_existente=firma_existente,
                           documentos=documentos)

# --- RUTA: SUBIR NUEVO PDF ---
@nuevas_funciones_bp.route('/subir-pdf', methods=['POST'])
def subir_pdf_firmas():
    if 'user_id' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    user_id = session['user_id']
    nombre_caso = request.form.get('nombre_caso', 'Sin Nombre')
    # incluir_firma ya no se usa al subir, siempre es false/pendiente
    archivo = request.files.get('archivo_pdf')
    
    if not archivo: return jsonify({'success': False, 'error': 'No se envió archivo'}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 1. Guardar Archivo Original
        filename_original = secure_filename(archivo.filename)
        ext = os.path.splitext(filename_original)[1]
        unique_name = f"doc_{user_id}_{uuid.uuid4().hex[:8]}{ext}"
        path_final = os.path.join(UPLOAD_PDF_FOLDER, unique_name)
        
        archivo.save(path_final)
        
        estado = 'Pendiente'
        
        # 2. Guardar en BD
        ruta_web = f"uploadsPDF/{unique_name}" # Ruta relativa para static
        cursor.execute("""
            INSERT INTO subidosFirmas (UsuarioID, NombreCaso, ArchivoPDF, FechaSubida, Estado)
            VALUES (?, ?, ?, GETDATE(), ?)
        """, (user_id, nombre_caso, ruta_web, estado))
        
        conn.commit()
        return jsonify({'success': True})

    except Exception as e:
        print(f"Error subiendo PDF: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn: conn.close()

# --- RUTA: FIRMAR DOCUMENTO EXISTENTE ---
@nuevas_funciones_bp.route('/previsualizar-firma', methods=['POST'])
def previsualizar_firma():
    if 'user_id' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    data = request.get_json()
    doc_id = data.get('id')
    manual_coords = data.get('manual_coords') 
    user_id = session['user_id']
    
    import tempfile
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT ArchivoPDF FROM subidosFirmas WHERE ID = ? AND UsuarioID = ?", (doc_id, user_id))
        doc_row = cursor.fetchone()
        
        if not doc_row: return jsonify({'success': False, 'error': 'Documento no encontrado'})
        ruta_web = doc_row[0]
        
        cursor.execute("SELECT Firma FROM FirmaElectronica WHERE IDUsuario = ?", user_id)
        firma_row = cursor.fetchone()
        if not firma_row: return jsonify({'success': False, 'error': 'No tienes una firma configurada'})
        
        # Rutas
        pdf_path_abs = os.path.join(os.getcwd(), 'static', ruta_web.replace('/', os.sep))
        firma_path_abs = os.path.join(os.getcwd(), 'uploadsFirmas', firma_row[0])
        
        # Usar el _orig si existe (para probar sobre limpio)
        base, ext = os.path.splitext(pdf_path_abs)
        pdf_path_orig = f"{base}_clean{ext}"
        target_input = pdf_path_orig if os.path.exists(pdf_path_orig) else pdf_path_abs
        
        # Temp Output
        fd, temp_path = tempfile.mkstemp(suffix='.pdf')
        os.close(fd)
        
        page_index = data.get('page_index')
        
        # Estampar (Solo página firmada para preview)
        success, msg = estampar_firma(target_input, 
                                      firma_path_abs, 
                                      temp_path, 
                                      manual_coords=manual_coords, 
                                      page_index=page_index,
                                      return_single_page=True)
        
        if success:
            return send_file(temp_path, mimetype='application/pdf', as_attachment=False, download_name='preview.pdf')
        else:
            return jsonify({'success': False, 'error': msg})

    except Exception as e:
        print(f"Error preview: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn: conn.close()

@nuevas_funciones_bp.route('/firmar-documento-existente', methods=['POST'])
def firmar_documento_existente():
    if 'user_id' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    data = request.get_json()
    doc_id = data.get('id')
    manual_coords = data.get('manual_coords') # Opcional
    user_id = session['user_id']
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 1. Obtener documento y firma
        cursor.execute("SELECT ArchivoPDF, Estado FROM subidosFirmas WHERE ID = ? AND UsuarioID = ?", (doc_id, user_id))
        doc_row = cursor.fetchone()
        
        if not doc_row: return jsonify({'success': False, 'error': 'Documento no encontrado'})
        # PERMITIMOS RE-FIRMAR: No bloqueamos si ya está 'Realizado'
        
        ruta_web = doc_row[0]
        
        cursor.execute("SELECT Firma FROM FirmaElectronica WHERE IDUsuario = ?", user_id)
        firma_row = cursor.fetchone()
        if not firma_row: return jsonify({'success': False, 'error': 'No tienes una firma configurada'})
        
        # 2. Preparar Rutas
        pdf_path_abs = os.path.join(os.getcwd(), 'static', ruta_web.replace('/', os.sep))
        firma_path_abs = os.path.join(os.getcwd(), 'uploadsFirmas', firma_row[0])
        
        # ESTRATEGIA DE RESPALDO (Original limpio)
        # Nombre del original: mismo nombre pero con _orig antes de .pdf
        base, ext = os.path.splitext(pdf_path_abs)
        pdf_path_orig = f"{base}_clean{ext}"
        
        # Si no existe el respaldo (es la primera vez que se firma), lo creamos
        import shutil
        if not os.path.exists(pdf_path_orig):
            # Si el archivo actual existe, lo copiamos como original
            if os.path.exists(pdf_path_abs):
                shutil.copy2(pdf_path_abs, pdf_path_orig)
            else:
                 return jsonify({'success': False, 'error': 'Archivo físico no encontrado'})
        
        # 3. Estampar Firma
        # Input: Siempre el original limpio
        # Output: El archivo público (sobrescribe el firmado anterior)
        success_sign, msg_sign = estampar_firma(pdf_path_orig, firma_path_abs, pdf_path_abs, manual_coords=manual_coords)
        
        if success_sign:
            cursor.execute("UPDATE subidosFirmas SET Estado = 'Realizado' WHERE ID = ?", (doc_id,))
            conn.commit()
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': msg_sign})

    except Exception as e:
        print(f"Error firmando: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn: conn.close()

# --- RUTA: ELIMINAR PDF ---
@nuevas_funciones_bp.route('/eliminar-pdf-firma', methods=['POST'])
def eliminar_pdf_firma():
    if 'user_id' not in session: return jsonify({'success': False}), 401
    data = request.get_json()
    doc_id = data.get('id')
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Obtener ruta para borrar archivo
        cursor.execute("SELECT ArchivoPDF FROM subidosFirmas WHERE ID = ? AND UsuarioID = ?", (doc_id, session['user_id']))
        row = cursor.fetchone()
        
        if row:
            ruta_web = row[0]
            # Borrar físico
            full_path = os.path.join(os.getcwd(), 'static', ruta_web.replace('/', os.sep))
            if os.path.exists(full_path):
                os.remove(full_path)
            
            # Borrar BD
            cursor.execute("DELETE FROM subidosFirmas WHERE ID = ?", (doc_id,))
            conn.commit()
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Documento no encontrado'})
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn: conn.close()


# --- RECUPERACIÓN DE CONTRASEÑA (REGISTRO CORREO) ---
from services.EmailService import EmailService
from datetime import datetime, timedelta

# Instancia Global del Servicio (Con Credenciales Proporcionadas)
# Nota: App Password sin espacios
email_service = EmailService(sender_email='correostescosistema@gmail.com', sender_password='dqrpdtlxfuxqvpsh')

@nuevas_funciones_bp.route('/enviar-codigo-registro', methods=['POST'])
def enviar_codigo_registro():
    if 'user_id' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    data = request.get_json()
    correo_destino = data.get('correo')
    
    if not correo_destino or '@gmail.com' not in correo_destino:
         return jsonify({'success': False, 'error': 'Ingrese un correo de Gmail válido.'})
         
    # Generar Código
    codigo = email_service.generar_codigo()
    
    # Guardar en sesión con expiración (10 min)
    session['verification_code'] = {
        'code': codigo,
        'email': correo_destino,
        'expires': (datetime.now() + timedelta(minutes=10)).timestamp()
    }
    
    # Enviar Correo
    asunto = "Código de Verificación - Sistema TESCO"
    cuerpo = f"""
    <h3>Verificación de Correo de Recuperación</h3>
    <p>Su código de verificación es:</p>
    <h2 style="color: #0d6efd;">{codigo}</h2>
    <p>Este código expira en 10 minutos.</p>
    """
    
    success, msg = email_service.enviar_correo(correo_destino, asunto, cuerpo)
    
    if success:
        return jsonify({'success': True, 'message': 'Código enviado. Revise su correo.'})
    else:
        # En caso de error (ej. App Password requerida), imprimir en consola para debug
        print(f"DEBUG CODE (Fallback): {codigo}") 
        return jsonify({'success': False, 'error': f"Error enviando correo: {msg}. (Revise consola si es entorno local)"})

@nuevas_funciones_bp.route('/verificar-codigo-registro', methods=['POST'])
def verificar_codigo_registro():
    if 'user_id' not in session: return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    data = request.get_json()
    codigo_ingresado = data.get('codigo')
    
    stored = session.get('verification_code')
    
    if not stored:
        return jsonify({'success': False, 'error': 'No hay ningún código pendiente o ha expirado.'})
        
    if datetime.now().timestamp() > stored['expires']:
        session.pop('verification_code', None)
        return jsonify({'success': False, 'error': 'El código ha expirado. Solicite uno nuevo.'})
        
    if stored['code'] == codigo_ingresado:
        # ÉXITO: Actualizar BD
        new_email = stored['email']
        user_id = session['user_id']
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE Usuarios SET CorreoRecuperacion = ? WHERE UsuarioID = ?", (new_email, user_id))
            conn.commit()
            
            # Limpiar sesión
            session.pop('verification_code', None)
            
            return jsonify({'success': True, 'message': 'Correo registrado exitosamente.'})
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)})
        finally:
            if conn: conn.close()
    else:
        return jsonify({'success': False, 'error': 'Código incorrecto.'})

# --- RESTABLECIMIENTO DE CONTRASEÑA ---
import hashlib

@nuevas_funciones_bp.route('/solicitar-recuperacion', methods=['POST'])
def solicitar_recuperacion():
    data = request.get_json()
    email_inst = data.get('email')
    rol = data.get('rol')
    
    if not email_inst or not rol:
        return jsonify({'success': False, 'error': 'Faltan datos.'})
        
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 1. Buscar usuario por CorreoInstitucional Y Rol
        cursor.execute("SELECT UsuarioID, CorreoRecuperacion, Nombre FROM Usuarios WHERE CorreoInstitucional = ? AND Rol = ?", (email_inst, rol))
        user = cursor.fetchone()
        
        if not user:
            return jsonify({'success': False, 'error': 'No se encontró un usuario con ese correo y rol.'})
            
        user_id, correo_recup, nombre = user
        
        # 2. Validar Correo Recuperación
        if not correo_recup:
            return jsonify({'success': False, 'error': 'Este usuario NO tiene un correo de recuperación configurado. Imposible restablecer.'})
            
        # 3. Generar Código
        codigo = email_service.generar_codigo()
        
        # 4. Guardar en Sesión (Expira en 3 min)
        session['reset_flow'] = {
            'user_id': user_id,
            'code': codigo,
            'expires': (datetime.now() + timedelta(minutes=3)).timestamp()
        }
        
        # 5. Enviar Correo
        asunto = "Restablecimiento de Contraseña - TESCO"
        cuerpo = f"""
        <h3>Solicitud de Restablecimiento de Contraseña</h3>
        <p>Hola <strong>{nombre}</strong>,</p>
        <p>Se ha solicitado un cambio de contraseña para tu cuenta.</p>
        <p>Tu código de verificación es:</p>
        <h2 style="color: #d93025;">{codigo}</h2>
        <p>Este código expira en 3 minutos.</p>
        <p>Si no fuiste tú, ignora este correo.</p>
        """
        
        success, msg = email_service.enviar_correo(correo_recup, asunto, cuerpo)
        
        if success:
            # Enmascarar correo para mostrar al usuario
            masked = correo_recup[0:2] + "***" + correo_recup.split('@')[1]
            return jsonify({'success': True, 'message': f'Código enviado a {masked}', 'debug_code': codigo})
        else:
             print(f"DEBUG FAIL EMAIL: {codigo}")
             return jsonify({'success': False, 'error': f"Error enviando correo: {msg}"})
             
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        if conn: conn.close()

@nuevas_funciones_bp.route('/verificar-codigo-recuperacion', methods=['POST'])
def verificar_codigo_recuperacion():
    data = request.get_json()
    codigo_ingresado = data.get('codigo')
    
    flow = session.get('reset_flow')
    
    if not flow: 
        return jsonify({'success': False, 'error': 'La solicitud ha expirado. Inicia de nuevo.'})
        
    if datetime.now().timestamp() > flow['expires']:
        session.pop('reset_flow', None)
        return jsonify({'success': False, 'error': 'El tiempo límite (3 min) ha expirado.'})
        
    if flow['code'] == codigo_ingresado:
        # IMPORTANTE: Reasignar diccionario para asegurar persistencia en Flask Session
        flow['verified'] = True
        session['reset_flow'] = flow
        return jsonify({'success': True})
    else:
        return jsonify({'success': False, 'error': 'Código incorrecto.'})

import re

@nuevas_funciones_bp.route('/restablecer-password', methods=['POST'])
def restablecer_password():
    data = request.get_json()
    new_pass = data.get('password')
    
    flow = session.get('reset_flow')
    
    if not flow or not flow.get('verified'):
         return jsonify({'success': False, 'error': 'Acceso no autorizado o sesión expirada.'})
         
    user_id = flow['user_id']
    
    # Validar Complejidad
    if len(new_pass) < 6:
        return jsonify({'success': False, 'error': 'La contraseña debe tener al menos 6 caracteres.'})
        
    if not re.search(r"[A-Z]", new_pass):
        return jsonify({'success': False, 'error': 'La contraseña debe incluir al menos una mayúscula.'})
        
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", new_pass):
        return jsonify({'success': False, 'error': 'La contraseña debe incluir al menos un carácter especial.'})
    
    try:
        # Hash SHA256
        hashed_pass = hashlib.sha256(new_pass.encode('utf-8')).hexdigest()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Actualizar PasswordHash
        cursor.execute("UPDATE Usuarios SET PasswordHash = ? WHERE UsuarioID = ?", (hashed_pass, user_id))
        conn.commit()
        
        # Limpiar sesión totalmente
        session.pop('reset_flow', None)
        
        return jsonify({'success': True})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})
    finally:
        if conn: conn.close()
