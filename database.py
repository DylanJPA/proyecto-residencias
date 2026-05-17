# database.py
# Este módulo se encarga de gestionar la conexión con la base de datos.

import pyodbc
from config import DB_CONFIG # Importamos nuestra configuración

def get_db_connection():
    """
    Crea y devuelve un objeto de conexión a la base de datos SQL Server.
    """
    try:
        # Construimos la cadena de conexión a partir de nuestra configuración
        conn_str = (
            f"DRIVER={DB_CONFIG['driver']};"
            f"SERVER={DB_CONFIG['server']};"
            f"DATABASE={DB_CONFIG['database']};"
            f"UID={DB_CONFIG['username']};"
            f"PWD={DB_CONFIG['password']};"
            f"Encrypt=no;" # Similar al 'encrypt=false' que tenías en Java
        )
        conn = pyodbc.connect(conn_str)
        print("¡Conexión a la base de datos exitosa!") # Mensaje para confirmar que funcionó
        return conn
    except pyodbc.Error as ex:
        # Si algo sale mal, imprimimos el error y devolvemos None
        sqlstate = ex.args[0]
        print(f"Error de conexión a la base de datos: {sqlstate}")
        return None

# --- Pequeña prueba para verificar la conexión ---
# Puedes ejecutar este archivo directamente para probar si la conexión funciona.
# Si todo está bien, deberías ver el mensaje "¡Conexión a la base de datos exitosa!".
if __name__ == '__main__':
    conn = get_db_connection()
    if conn:
        conn.close() # Cerramos la conexión de prueba