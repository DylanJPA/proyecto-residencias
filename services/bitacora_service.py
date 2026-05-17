# services/bitacora_service.py

import pyodbc
from database import get_db_connection

def _log_action(cursor, admin_id, afectado_id, accion, detalles):
    """
    Función auxiliar privada para insertar registros en la bitácora.
    Reutiliza el cursor de la transacción principal.
    """
    log_query = """
        INSERT INTO Bitacora (UsuarioID_Admin, UsuarioID_Afectado, Accion, Detalles)
        VALUES (?, ?, ?, ?);
    """
    cursor.execute(log_query, admin_id, afectado_id, accion, detalles)

def get_bitacora_logs():
    """
    Obtiene todos los registros de la bitácora, uniendo la tabla Usuarios
    para obtener los nombres del administrador y del usuario afectado.
    """
    conn = get_db_connection()
    if conn is None: return []
    try:
        cursor = conn.cursor()
        # Esta consulta SQL es la clave: usa JOIN para cruzar la información
        sql_query = """
            SELECT 
                b.BitacoraID,
                b.FechaAccion,
                b.Accion,
                b.Detalles,
                admin.NumeroEmpleado AS AdminNumeroEmpleado,
                admin.Nombre AS AdminNombre,
                admin.ApellidoPaterno AS AdminApellidoPaterno,
                afectado.Nombre AS AfectadoNombre,
                afectado.ApellidoPaterno AS AfectadoApellidoPaterno,
                afectado.Rol AS AfectadoRol
            FROM Bitacora b
            JOIN Usuarios admin ON b.UsuarioID_Admin = admin.UsuarioID
            JOIN Usuarios afectado ON b.UsuarioID_Afectado = afectado.UsuarioID
            ORDER BY b.FechaAccion DESC;
        """
        cursor.execute(sql_query)
        logs = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        return logs
    except pyodbc.Error as ex:
        print(f"Error al obtener la bitácora: {ex}")
        return []
    finally:
        if conn: conn.close()

def get_bitacora_log_by_id(log_id):
    """
    Obtiene un registro específico de la bitácora por su ID, con nombres completos.
    """
    conn = get_db_connection()
    if conn is None: return None
    try:
        cursor = conn.cursor()
        # --- CAMBIO: Añadimos los Apellidos Maternos a la consulta ---
        sql_query = """
            SELECT 
                b.BitacoraID, b.FechaAccion, b.Accion, b.Detalles,
                admin.Nombre AS AdminNombre, admin.ApellidoPaterno AS AdminApellidoPaterno, admin.ApellidoMaterno AS AdminApellidoMaterno,
                afectado.Nombre AS AfectadoNombre, afectado.ApellidoPaterno AS AfectadoApellidoPaterno, afectado.ApellidoMaterno AS AfectadoApellidoMaterno,
                afectado.Rol AS AfectadoRol
            FROM Bitacora b
            JOIN Usuarios admin ON b.UsuarioID_Admin = admin.UsuarioID
            JOIN Usuarios afectado ON b.UsuarioID_Afectado = afectado.UsuarioID
            WHERE b.BitacoraID = ?;
        """
        cursor.execute(sql_query, log_id)
        row = cursor.fetchone()
        if row:
            return dict(zip([column[0] for column in cursor.description], row))
        return None
    except pyodbc.Error as ex:
        print(f"Error al obtener detalle de bitácora: {ex}")
        return None
    finally:
        if conn: conn.close()