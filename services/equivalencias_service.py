import pyodbc
from database import get_db_connection

def get_all_equivalencias(presidente_id, page=1, per_page=8, status='all', search='', month=None, year=None):
    """
    Obtiene equivalencias con filtros de estado, búsqueda, fecha y paginación.
    Apuntando a la tabla: EquivalenciaProcesos
    """
    conn = get_db_connection()
    if conn is None:
        return {'procesos': [], 'total': 0}

    offset = (page - 1) * per_page
    
    try:
        cursor = conn.cursor()
        
        # --- CONSTRUCCIÓN DINÁMICA DE LA CONSULTA ---
        base_query = " FROM EquivalenciaProcesos WHERE UsuarioID_Presidente = ?"
        params = [presidente_id]

        # 1. Filtro de Estado
        if status != 'all':
            base_query += " AND EstadoGeneral = ?"
            params.append(status)

        # 2. Filtro de Búsqueda (Nombre o Matrícula)
        if search:
            base_query += " AND (NombreAlumno LIKE ? OR NumeroControl LIKE ?)"
            search_term = f"%{search}%"
            params.extend([search_term, search_term])
            
        # 3. Filtro de Fecha (Mes y Año) - Prioridad Veredicto
        if month and str(month).isdigit() and int(month) > 0:
            base_query += " AND MONTH(ISNULL(FechaVeredicto, FechaCreacion)) = ?"
            params.append(int(month))
            
        if year and str(year).isdigit() and int(year) > 0:
            base_query += " AND YEAR(ISNULL(FechaVeredicto, FechaCreacion)) = ?"
            params.append(int(year))

        # --- EJECUCIÓN: CONTAR TOTAL ---
        count_query = f"SELECT COUNT(*) {base_query}"
        cursor.execute(count_query, params)
        total_procesos = cursor.fetchone()[0]

        # --- EJECUCIÓN: OBTENER DATOS PAGINADOS ---
        # Nota: EquivalenciaID es la llave primaria aquí
        data_query = f"""
            SELECT 
                EquivalenciaID, 
                NombreAlumno, 
                NumeroControl,
                FechaCreacion, 
                FechaVeredicto,
                EstadoGeneral, 
                PasoCompletado
            {base_query}
            ORDER BY FechaCreacion DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """
        # Añadimos offset y limit a los parámetros
        params.extend([offset, per_page])
        
        cursor.execute(data_query, params)
        procesos = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
        
        return {'procesos': procesos, 'total': total_procesos}

    except pyodbc.Error as ex:
        print(f"Error SQL Equivalencias: {ex}")
        return {'procesos': [], 'total': 0}
    finally:
        if conn: conn.close()

def create_new_equivalencia(presidente_id):
    """
    Crea un registro vacío en EquivalenciaProcesos y devuelve el ID.
    """
    conn = get_db_connection()
    if not conn: return None, "Error BD"

    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO EquivalenciaProcesos (UsuarioID_Presidente)
            OUTPUT Inserted.EquivalenciaID
            VALUES (?);
        """
        new_id = cursor.execute(sql, (presidente_id,)).fetchone()[0]
        conn.commit()
        return new_id, "Creado"
    except Exception as e:
        conn.rollback()
        return None, str(e)
    finally:
        conn.close()

def delete_equivalencia(equivalencia_id):
    """
    Elimina un proceso de equivalencia (Cascada borrará documentos y materias).
    """
    conn = get_db_connection()
    if not conn: return False
    try:
        cursor = conn.cursor()
        
        # 1. Eliminar Grupos de Fusión (EquivalenciaAnalisisGrupos)
        cursor.execute("DELETE FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ?", (equivalencia_id,))
        
        # 2. Eliminar Detalles Manuales (EquivalenciaManualDetalles)
        # Debemos borrar los detalles de las materias que pertenecen a esta equivalencia
        cursor.execute("""
            DELETE FROM EquivalenciaManualDetalles 
            WHERE MateriaID IN (
                SELECT MateriaID FROM EquivalenciaMaterias WHERE EquivalenciaID = ?
            )
        """, (equivalencia_id,))
        
        # 3. Eliminar Proceso Principal (Cascada borrará Documentos y Materias)
        cursor.execute("DELETE FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
        
        conn.commit()
        return True
    except:
        conn.rollback()
        return False
    finally:
        conn.close()