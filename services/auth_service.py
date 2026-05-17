# services/auth_service.py

import pyodbc
from database import get_db_connection
import hashlib # Librería para hashear contraseñas

def verify_user_login(email, password, role):
    conn = get_db_connection()
    if conn is None:
        return False, "DB_CONNECTION_ERROR"

    try:
        cursor = conn.cursor()
        # --- CAMBIO: Ahora también pedimos los campos del nombre ---
        sql_query = "SELECT UsuarioID, Nombre, ApellidoPaterno, ApellidoMaterno, Rol, Estado, PasswordHash FROM Usuarios WHERE CorreoInstitucional = ?;"
        cursor.execute(sql_query, email)
        user_record = cursor.fetchone()

        if user_record is None:
            return False, "INVALID_CREDENTIALS"

        # Construimos el nombre completo
        full_name = f"{user_record.Nombre} {user_record.ApellidoPaterno} {user_record.ApellidoMaterno}"
        
        db_rol = user_record.Rol.strip()
        db_estado = user_record.Estado.strip()
        db_password_hash = user_record.PasswordHash.strip()

        password_hash_to_check = hashlib.sha256(password.encode('utf-8')).hexdigest()

        if db_password_hash != password_hash_to_check or db_rol != role:
            return False, "INVALID_CREDENTIALS"

        if db_estado == 'Aceptado':
            # --- CAMBIO: Devolvemos un diccionario con más datos del usuario ---
            user_info = {
                'user_id': user_record.UsuarioID, 
                'role': db_rol,
                'full_name': full_name
            }
            return True, user_info
        elif db_estado == 'Pendiente':
            return False, "PENDING"
        elif db_estado == 'Rechazado':
            return False, "REJECTED"
        else:
            return False, "UNKNOWN_STATUS"
    except pyodbc.Error as ex:
        print(f"Error al verificar usuario: {ex}")
        return False, "DB_QUERY_ERROR"
    finally:
        if conn:
            conn.close()