# services/user_management_service.py

import pyodbc
from database import get_db_connection
import hashlib # Librería para hashear contraseñas
from .bitacora_service import _log_action # Importación relativa para registrar en bitácora

def create_user(user_data):
    """
    Inserta un nuevo usuario en la base de datos.
    Primero, verifica si el correo o número de empleado ya existen.
    """
    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión a la base de datos."

    try:
        cursor = conn.cursor()

        # --- NUEVA VERIFICACIÓN: Comprobar si el correo o número de empleado ya existen ---
        check_query = "SELECT COUNT(*) FROM Usuarios WHERE CorreoInstitucional = ? OR NumeroEmpleado = ?;"
        cursor.execute(check_query, user_data['correo'], user_data['num_empleado'])
        if cursor.fetchone()[0] > 0:
            # Si el conteo es mayor que 0, significa que ya existe.
            return False, "El correo electrónico o el número de empleado ya se encuentran registrados."
        # --- FIN DE LA VERIFICACIÓN ---

        # Si no existen, continuamos con el proceso de creación...
        password = user_data['password']
        hashed_password = hashlib.sha256(password.encode('utf-8')).hexdigest()

        sql_query = """
            INSERT INTO Usuarios (
                Nombre, ApellidoPaterno, ApellidoMaterno, Telefono, CorreoInstitucional,
                NumeroEmpleado, EscuelaProcedencia, Rol, PasswordHash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """
        
        cursor.execute(sql_query,
                        user_data['nombre'],
                        user_data['apellido_paterno'],
                        user_data['apellido_materno'],
                        user_data['telefono'],
                        user_data['correo'],
                        user_data['num_empleado'],
                        user_data['escuela'],
                        user_data['rol'],
                        hashed_password
                        )
        
        conn.commit()
        return True, "Usuario creado exitosamente."

    except pyodbc.Error as ex:
        sqlstate = ex.args[0]
        print(f"Error al crear usuario: {sqlstate}")
        conn.rollback()
        return False, f"Error inesperado en la base de datos: {sqlstate}"
    finally:
        if conn:
            conn.close()

def get_all_users():
    """
    Obtiene todos los usuarios de la base de datos.
    """
    conn = get_db_connection()
    if conn is None: return []
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT UsuarioID, Nombre, ApellidoPaterno, ApellidoMaterno, CorreoInstitucional, Telefono, Rol, Estado FROM Usuarios;")
        users = []
        for row in cursor.fetchall():
            users.append(dict(zip([column[0] for column in cursor.description], row)))
        return users
    except pyodbc.Error as ex:
        print(f"Error al obtener usuarios: {ex}")
        return []
    finally:
        if conn: conn.close()

def get_user_by_id(user_id):
    """
    Obtiene los detalles de un único usuario por su ID.
    """
    conn = get_db_connection()
    if conn is None: return None
    try:
        cursor = conn.cursor()
        # Pedimos todas las columnas que necesitaremos en la ficha
        cursor.execute("SELECT * FROM Usuarios WHERE UsuarioID = ?;", user_id)
        row = cursor.fetchone()
        if row:
            # Convertimos la fila en un diccionario para que sea más fácil de usar
            user_details = dict(zip([column[0] for column in cursor.description], row))
            return user_details
        return None # Devolvemos None si no se encuentra el usuario
    except pyodbc.Error as ex:
        print(f"Error al obtener usuario por ID: {ex}")
        return None
    finally:
        if conn: conn.close()

# NOTA: Esta es la función duplicada que mencionamos. Se puede eliminar.
def update_user_status(user_id, new_status):
    """
    Actualiza el estado de un usuario (Aceptado, Bloqueado, etc.).
    """
    conn = get_db_connection()
    if conn is None: return False
    try:
        cursor = conn.cursor()
        # Verificamos que el estado sea uno de los válidos para evitar inyección
        valid_statuses = ['Aceptado', 'Pendiente', 'Rechazado', 'Bloqueado', 'De Baja']

        if new_status not in valid_statuses:
            return False
            
        cursor.execute("UPDATE Usuarios SET Estado = ? WHERE UsuarioID = ?;", (new_status, user_id))
        conn.commit()
        return True
    except pyodbc.Error as ex:
        print(f"Error al actualizar estado de usuario: {ex}")
        conn.rollback()
        return False
    finally:
        if conn: conn.close()

# Esta es la versión correcta que incluye la bitácora
def update_user_status(user_id, new_status, admin_id):
    """
    Actualiza el estado de un usuario y registra la acción en la bitácora.
    """
    conn = get_db_connection()
    if conn is None: return False
    
    # Obtenemos el estado actual para guardarlo en los detalles de la bitácora
    old_status = ''
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT Estado FROM Usuarios WHERE UsuarioID = ?;", user_id)
        result = cursor.fetchone()
        if result:
            old_status = result[0]
    except pyodbc.Error as ex:
        print(f"Error al obtener estado anterior: {ex}")
        return False # No continuar si no podemos obtener el estado anterior

    # No hacemos nada si el estado ya es el que se quiere poner
    if old_status == new_status:
        return True # La operación es "exitosa" porque el estado ya es el deseado

    try:
        cursor = conn.cursor()
        
        valid_statuses = ['Aceptado', 'Pendiente', 'Rechazado', 'Bloqueado', 'De Baja']
        if new_status not in valid_statuses:
            return False
            
        # 1. Actualizamos el estado del usuario
        cursor.execute("UPDATE Usuarios SET Estado = ? WHERE UsuarioID = ?;", (new_status, user_id))
        
        # 2. Registramos la acción en la Bitácora
        accion_desc = "Cambio de Estado de Usuario"
        detalles_desc = f"El estado del usuario ID {user_id} cambió de '{old_status.strip()}' a '{new_status}'."
        _log_action(cursor, admin_id, user_id, accion_desc, detalles_desc)

        conn.commit() # Confirmamos ambas operaciones (UPDATE y INSERT) a la vez
        return True

    except pyodbc.Error as ex:
        print(f"Error al actualizar estado de usuario: {ex}")
        conn.rollback()
        return False
    finally:
        if conn: conn.close()

def validate_emails_exist(emails_str):
    """
    Verifica si una lista de correos (separados por coma) existen en la tabla Usuarios.
    Devuelve False y un mensaje de error si alguno no existe.
    """
    conn = get_db_connection()
    if conn is None:
        return False, "Error de conexión a la base de datos."

    emails = [email.strip() for email in emails_str.split(',') if email.strip()]
    if not emails:
        return False, "No se especificaron destinatarios."

    try:
        cursor = conn.cursor()
        for email in emails:
            cursor.execute("SELECT COUNT(1) FROM Usuarios WHERE CorreoInstitucional = ?;", email)
            if cursor.fetchone()[0] == 0:
                return False, f"El correo electrónico '{email}' no fue encontrado en la base de datos. Por favor, revíselo."
        return True, "Todos los destinatarios son válidos."
    except pyodbc.Error as ex:
        print(f"Error al validar correos: {ex}")
        return False, "Error al consultar la base de datos."
    finally:
        if conn: conn.close()