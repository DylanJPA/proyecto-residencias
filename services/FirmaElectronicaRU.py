
import os
import base64
import time
from database import get_db_connection

UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploadsFirmas')

def guardar_firma_digital(user_id, base64_data):
    """
    Decodifica una imagen en Base64, la guarda en el sistema de archivos
    y registra la ruta en la base de datos.
    """
    if not os.path.exists(UPLOAD_FOLDER):
        os.makedirs(UPLOAD_FOLDER)

    try:
        # 1. Verificar si ya existe una firma (Regla de inmutabilidad)
        conn = get_db_connection()
        if not conn:
            return False, "Error de conexión a la base de datos."
            
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM FirmaElectronica WHERE IDUsuario = ?", user_id)
        if cursor.fetchone()[0] > 0:
            conn.close()
            return False, "Ya existe una firma registrada para este usuario. No se puede sobrescribir."

        # 2. Procesar la imagen Base64
        # El formato suele ser "data:image/png;base64,iVBORw0KGgo..."
        if ',' in base64_data:
            header, encoded = base64_data.split(',', 1)
        else:
            encoded = base64_data

        image_data = base64.b64decode(encoded)
        
        # 3. Generar nombre de archivo único
        timestamp = int(time.time())
        filename = f"firma_{user_id}_{timestamp}.png"
        file_path = os.path.join(UPLOAD_FOLDER, filename)

        # 4. Guardar archivo
        with open(file_path, 'wb') as f:
            f.write(image_data)

        # 5. Guardar en Base de Datos
        # Guardamos la ruta relativa o nombre de archivo para portabilidad
        db_path = filename 
        cursor.execute("INSERT INTO FirmaElectronica (IDUsuario, Firma, FechaSubida) VALUES (?, ?, GETDATE())", (user_id, db_path))
        conn.commit()
        conn.close()

        return True, "Firma registrada exitosamente."

    except Exception as e:
        print(f"Error en guardar_firma_digital: {e}")
        return False, f"Error al procesar la firma: {str(e)}"
