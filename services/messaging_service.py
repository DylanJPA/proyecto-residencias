# services/messaging_service.py

import pyodbc
from database import get_db_connection
import os
import uuid # Necesario para generar nombres de archivo únicos
from flask import current_app # Para acceder a la ruta de la carpeta 'uploads'

def get_received_messages(user_id, search_term=None, page=1, per_page=10):
    """
    Obtiene la lista de mensajes recibidos por un usuario, con búsqueda y paginación.
    Excluye los mensajes que han sido movidos a la papelera (EstadoReceptor = 'Eliminado').
    """
    conn = get_db_connection()
    if conn is None: return {'messages': [], 'total': 0}

    # Calcula el OFFSET para la paginación
    offset = (page - 1) * per_page

    try:
        cursor = conn.cursor()
        
        # --- Consulta base para obtener los mensajes ---
        base_query = """
            FROM Mensajes m
            JOIN Mensaje_Receptores mr ON m.MensajeID = mr.MensajeID
            JOIN Usuarios u ON m.RemitenteID = u.UsuarioID
            WHERE mr.ReceptorID = ? AND mr.EstadoReceptor NOT IN ('Eliminado', 'Depurado')
        """
        params = [user_id]

        # --- Lógica de búsqueda (si se proporciona un término) ---
        search_query = ""
        if search_term:
            search_term_like = f"%{search_term}%"
            search_query = """
                AND (m.Asunto LIKE ? OR u.Nombre LIKE ? OR u.ApellidoPaterno LIKE ? OR u.CorreoInstitucional LIKE ?)
            """
            params.extend([search_term_like, search_term_like, search_term_like, search_term_like])

        # --- Consulta para contar el total de mensajes (para la paginación) ---
        count_sql = f"SELECT COUNT(*) {base_query} {search_query};"
        cursor.execute(count_sql, params)
        total_messages = cursor.fetchone()[0]

        # --- Consulta final para obtener la página actual de mensajes ---
        messages_sql = f"""
            SELECT 
                m.MensajeID, m.Asunto, m.FechaEnvio, mr.EstadoReceptor,
                u.Nombre AS RemitenteNombre, u.ApellidoPaterno AS RemitenteApellidoPaterno,
                u.CorreoInstitucional AS RemitenteCorreo
            {base_query} {search_query}
            ORDER BY m.FechaEnvio DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """
        params.extend([offset, per_page])
        cursor.execute(messages_sql, params)
        
        messages = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        
        return {'messages': messages, 'total': total_messages}

    except pyodbc.Error as ex:
        print(f"Error al obtener mensajes recibidos: {ex}")
        return {'messages': [], 'total': 0}
    finally:
        if conn: conn.close()

def get_message_details(user_id, message_id):
    """
    Obtiene los detalles completos de un mensaje específico, incluyendo adjuntos.
    Verifica que el user_id sea el remitente o un receptor.
    """
    conn = get_db_connection()
    if conn is None: return None
    try:
        cursor = conn.cursor()
        # Consulta para los detalles del mensaje
        msg_query = """
            SELECT 
                m.MensajeID, m.Asunto, m.Cuerpo, m.FechaEnvio,
                u.Nombre AS RemitenteNombre, u.ApellidoPaterno AS RemitenteApellidoPaterno,
                u.CorreoInstitucional AS RemitenteCorreo
            FROM Mensajes m
            JOIN Usuarios u ON m.RemitenteID = u.UsuarioID
            JOIN Mensaje_Receptores mr ON m.MensajeID = mr.MensajeID
            WHERE m.MensajeID = ? AND (m.RemitenteID = ? OR mr.ReceptorID = ?);
        """
        cursor.execute(msg_query, message_id, user_id, user_id)
        message = cursor.fetchone()

        if not message: return None # No encontrado o sin permiso

        message_details = dict(zip([column[0] for column in cursor.description], message))
        if message_details.get('FechaEnvio'):
            message_details['FechaEnvio'] = message_details['FechaEnvio'].isoformat()
        # Consulta para los adjuntos
        att_query = "SELECT AdjuntoID, NombreArchivoOriginal, RutaArchivo FROM Adjuntos WHERE MensajeID = ?;"
        cursor.execute(att_query, message_id)
        attachments = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        
        message_details['adjuntos'] = attachments
        return message_details
    except pyodbc.Error as ex:
        print(f"Error al obtener detalles del mensaje: {ex}")
        return None
    finally:
        if conn: conn.close()

def send_message(sender_id, recipients_email_str, subject, body, files):
    """
    Guarda un nuevo mensaje, sus destinatarios y sus archivos adjuntos en la BD.
    """
    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión a la base de datos."

    # Validación de correos (esto se queda igual)
    recipients_emails = [email.strip() for email in recipients_email_str.split(',') if email.strip()]
    if not recipients_emails:
        return False, "No se especificaron destinatarios."
    
    recipient_ids = []
    try:
        # Usamos un cursor temporal solo para validar correos antes de la transacción principal
        cursor_validator = conn.cursor()
        for email in recipients_emails:
            cursor_validator.execute("SELECT UsuarioID FROM Usuarios WHERE CorreoInstitucional = ?;", email)
            user = cursor_validator.fetchone()
            if user:
                recipient_ids.append(user.UsuarioID)
            else:
                conn.close() # Cerramos la conexión si un correo no es válido
                return False, f"El correo electrónico '{email}' no fue encontrado. Por favor, revíselo."
    except Exception as e:
        print(f"Error al validar correos: {e}")
        if conn: conn.close()
        return False, "Error al verificar destinatarios."

    # --- INICIA EL BLOQUE DE LA TRANSACCIÓN PRINCIPAL ---
    try:
        cursor = conn.cursor()

        # 1. Insertamos el mensaje y obtenemos el ID en la misma operación con OUTPUT
        msg_query = """
            INSERT INTO Mensajes (RemitenteID, Asunto, Cuerpo) 
            OUTPUT Inserted.MensajeID 
            VALUES (?, ?, ?);
        """
        # La ejecución de la consulta ahora devuelve el ID directamente
        message_id = cursor.execute(msg_query, sender_id, subject, body).fetchone()[0]
        
        # 2. Vinculamos el mensaje con todos los destinatarios
        for recipient_id in recipient_ids:
            cursor.execute("INSERT INTO Mensaje_Receptores (MensajeID, ReceptorID) VALUES (?, ?);", message_id, recipient_id)

        # 3. Procesamos y guardamos los archivos adjuntos (sin cambios)
        for file in files:
            if file and file.filename != '':
                original_filename = file.filename
                # Generamos un nombre de archivo único para guardarlo en el servidor
                unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
                save_path = os.path.join(current_app.root_path, 'uploads', unique_filename)
                file.save(save_path)
                
                # Insertamos la información del adjunto en la base de datos
                att_query = "INSERT INTO Adjuntos (MensajeID, NombreArchivoOriginal, NombreArchivoServidor, RutaArchivo) VALUES (?, ?, ?, ?);"
                cursor.execute(att_query, message_id, original_filename, unique_filename, f"uploads/{unique_filename}")

        # Si todo salió bien, confirmamos todos los cambios en la base de datos
        conn.commit()
        return True, "Mensaje enviado exitosamente."

    except Exception as e:
        # Si ocurre cualquier error, revertimos todos los cambios
        conn.rollback()
        print(f"Error al enviar mensaje: {e}")
        return False, "Ocurrió un error inesperado al intentar guardar el mensaje en la base de datos."
    finally:
        # Nos aseguramos de cerrar la conexión sin importar lo que pase
        if conn:
            conn.close()
    # --- FIN BLOQUE  ---

def get_attachment_if_authorized(user_id, attachment_id):
    """
    Busca un adjunto por su ID y verifica si el usuario solicitante tiene permiso
    para descargarlo (es el remitente o un receptor del mensaje asociado).
    Devuelve la ruta del archivo y su nombre original si está autorizado, si no, None.
    """
    conn = get_db_connection()
    if conn is None: return None

    try:
        cursor = conn.cursor()
        # Esta consulta SQL une las tablas para verificar el permiso
        sql_query = """
            SELECT 
                a.RutaArchivo,
                a.NombreArchivoOriginal
            FROM Adjuntos a
            JOIN Mensajes m ON a.MensajeID = m.MensajeID
            LEFT JOIN Mensaje_Receptores mr ON m.MensajeID = mr.MensajeID
            WHERE a.AdjuntoID = ? 
              AND (m.RemitenteID = ? OR mr.ReceptorID = ?);
        """
        cursor.execute(sql_query, attachment_id, user_id, user_id)
        attachment_data = cursor.fetchone()

        if attachment_data:
            # Si encontramos una coincidencia, el usuario está autorizado
            return {
                "path": attachment_data.RutaArchivo,
                "filename": attachment_data.NombreArchivoOriginal
            }
        return None # Si no hay resultados, no tiene permiso
    except pyodbc.Error as ex:
        print(f"Error al verificar autorización de adjunto: {ex}")
        return None
    finally:
        if conn: conn.close()

def update_message_status_for_recipient(user_id, message_id, new_status):
    """
    Actualiza el estado de un mensaje para un receptor específico.
    Verifica que el usuario sea realmente el receptor del mensaje antes de actualizar.
    """
    conn = get_db_connection()
    if conn is None: return False, "Error de conexión a la base de datos."
    
    # Lista de estados válidos para evitar inyecciones o valores incorrectos
    valid_statuses = ['Leído', 'No Leído', 'Eliminado']
    if new_status not in valid_statuses:
        return False, "Estado no válido."

    try:
        cursor = conn.cursor()
        sql_query = """
            UPDATE Mensaje_Receptores
            SET EstadoReceptor = ?
            WHERE MensajeID = ? AND ReceptorID = ?;
        """
        cursor.execute(sql_query, new_status, message_id, user_id)
        
        # Verificamos si la operación afectó alguna fila.
        # Si rowcount es 0, significa que el usuario no era el receptor de ese mensaje.
        if cursor.rowcount == 0:
            conn.rollback()
            return False, "No tienes permiso para modificar este mensaje o el mensaje no existe."
        
        conn.commit()
        return True, "Estado del mensaje actualizado correctamente."

    except pyodbc.Error as ex:
        conn.rollback()
        print(f"Error al actualizar estado del mensaje: {ex}")
        return False, "Error inesperado en la base de datos."
    finally:
        if conn: conn.close()

def get_sent_messages(user_id, search_term=None, page=1, per_page=10):
    """
    Obtiene la lista de mensajes enviados por un usuario, con búsqueda y paginación.
    """
    conn = get_db_connection()
    if conn is None: return {'messages': [], 'total': 0}

    offset = (page - 1) * per_page
    try:
        cursor = conn.cursor()
        
        # --- CAMBIO IMPORTANTE AQUÍ ---
        # Ahora también filtramos para no mostrar los que están en la papelera del remitente.
        base_query = """
            FROM Mensajes m 
            WHERE m.RemitenteID = ? AND m.EstadoRemitente NOT IN ('Eliminado', 'Depurado')
        """ # <-- LÍNEA MODIFICADA
        params = [user_id]
        
        search_query = ""
        if search_term:
            search_term_like = f"%{search_term}%"
            search_query = " AND m.Asunto LIKE ?"
            params.append(search_term_like)

        count_sql = f"SELECT COUNT(*) {base_query} {search_query};"
        cursor.execute(count_sql, params)
        total_messages = cursor.fetchone()[0]

        messages_sql = f"""
            SELECT m.MensajeID, m.Asunto, m.FechaEnvio, 
            (SELECT STRING_AGG(u.Nombre + ' ' + u.ApellidoPaterno, ', ') 
             FROM Mensaje_Receptores mr JOIN Usuarios u ON mr.ReceptorID = u.UsuarioID 
             WHERE mr.MensajeID = m.MensajeID) AS Receptores
            {base_query} {search_query}
            ORDER BY m.FechaEnvio DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """
        params.extend([offset, per_page])
        cursor.execute(messages_sql, params)
        
        messages = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        return {'messages': messages, 'total': total_messages}
    except pyodbc.Error as ex:
        print(f"Error al obtener mensajes enviados: {ex}")
        return {'messages': [], 'total': 0}
    finally:
        if conn: conn.close()

def get_trashed_messages(user_id, search_term=None, page=1, per_page=10):
    """
    Obtiene los mensajes que un usuario ha movido a la papelera, tanto recibidos como enviados.
    """
    conn = get_db_connection()
    if conn is None: return {'messages': [], 'total': 0}

    offset = (page - 1) * per_page

    # Construimos la parte de la búsqueda
    search_query = ""
    params = []
    if search_term:
        search_term_like = f"%{search_term}%"
        search_query = "AND (m.Asunto LIKE ? OR u.Nombre LIKE ?)"
        params.extend([search_term_like, search_term_like])

    # Consulta principal con UNION
    union_query = f"""
        -- Mensajes RECIBIDOS que el usuario eliminó
        SELECT m.MensajeID, m.Asunto, m.FechaEnvio, u.Nombre AS RemitenteNombre, u.ApellidoPaterno AS RemitenteApellidoPaterno, 'recibido' AS Tipo
        FROM Mensajes m
        JOIN Mensaje_Receptores mr ON m.MensajeID = mr.MensajeID
        JOIN Usuarios u ON m.RemitenteID = u.UsuarioID
        WHERE mr.ReceptorID = ? AND mr.EstadoReceptor = 'Eliminado' {search_query}

        UNION

        -- Mensajes ENVIADOS que el usuario eliminó
        SELECT m.MensajeID, m.Asunto, m.FechaEnvio, 'Para: ' + (SELECT STRING_AGG(us.Nombre, ', ') FROM Mensaje_Receptores mr2 JOIN Usuarios us ON mr2.ReceptorID = us.UsuarioID WHERE mr2.MensajeID = m.MensajeID) AS RemitenteNombre, '' AS RemitenteApellidoPaterno, 'enviado' AS Tipo
        FROM Mensajes m
        JOIN Usuarios u ON m.RemitenteID = u.UsuarioID
        -- --- CAMBIO AQUÍ: IGNORAMOS LOS MENSAJES 'Depurado' ---
        WHERE m.RemitenteID = ? AND m.EstadoRemitente = 'Eliminado' {search_query} 
    """
    # Parámetros para la consulta UNION
    # Nota: El user_id se necesita dos veces, una para cada parte del UNION
    final_params = [user_id] + params + [user_id] + params

    try:
        cursor = conn.cursor()

        # --- Contar el total de mensajes ---
        # Envolver la UNION en un COUNT es más simple para obtener el total
        count_sql = f"SELECT COUNT(*) FROM ({union_query}) AS T;"
        cursor.execute(count_sql, final_params)
        total_messages = cursor.fetchone()[0]

        # --- Obtener la página de mensajes ---
        paginated_sql = f"""
            SELECT * FROM ({union_query}) AS T
            ORDER BY T.FechaEnvio DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """
        final_params.extend([offset, per_page])
        cursor.execute(paginated_sql, final_params)

        messages = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        return {'messages': messages, 'total': total_messages}
    except pyodbc.Error as ex:
        print(f"Error al obtener mensajes en papelera: {ex}")
        return {'messages': [], 'total': 0}
    finally:
        if conn: conn.close()

def update_message_status_for_sender(user_id, message_id, new_status):
    """
    Actualiza el estado de un mensaje para el remitente (ej. 'Enviado' a 'Eliminado').
    Verifica que el usuario sea realmente el remitente del mensaje.
    """
    conn = get_db_connection()
    if conn is None: return False, "Error de conexión."
    
    valid_statuses = ['Enviado', 'Eliminado', 'Depurado'] # Estados válidos para el remitente
    if new_status not in valid_statuses:
        return False, "Estado no válido para el remitente."

    try:
        cursor = conn.cursor()
        sql_query = """
            UPDATE Mensajes
            SET EstadoRemitente = ?
            WHERE MensajeID = ? AND RemitenteID = ?;
        """
        cursor.execute(sql_query, new_status, message_id, user_id)
        
        if cursor.rowcount == 0:
            conn.rollback()
            return False, "No tienes permiso para modificar este mensaje."
        
        conn.commit()
        return True, "Mensaje movido a la papelera."

    except pyodbc.Error as ex:
        conn.rollback()
        print(f"Error al actualizar estado de remitente: {ex}")
        return False, "Error inesperado en la base de datos."
    finally:
        if conn: conn.close()

def permanently_delete_message_for_recipient(user_id, message_id):
    """
    Marca un mensaje recibido como 'Depurado' para un receptor.
    Esto lo oculta permanentemente de su vista sin borrar el historial para el remitente.
    """
    conn = get_db_connection()
    if conn is None: return False, "Error de conexión."

    try:
        cursor = conn.cursor()
        
        # En lugar de DELETE, hacemos un UPDATE a un estado final.
        cursor.execute("""
            UPDATE Mensaje_Receptores 
            SET EstadoReceptor = 'Depurado' 
            WHERE MensajeID = ? AND ReceptorID = ?
        """, message_id, user_id)

        if cursor.rowcount == 0:
            conn.rollback()
            return False, "El mensaje no se encontró en tu papelera."
        
        conn.commit()
        return True, "Mensaje eliminado permanentemente."
    except pyodbc.Error as ex:
        conn.rollback()
        print(f"Error en depurado de receptor: {ex}")
        return False, "Error en la base de datos."
    finally:
        if conn: conn.close()