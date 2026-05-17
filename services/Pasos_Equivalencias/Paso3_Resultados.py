from database import get_db_connection

def obtener_resultados_analisis(equivalencia_id):
    """
    Recupera los resultados del análisis guardados en BD sin recalcular.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Obtener Clave Plan Solicitado
        cursor.execute("SELECT ClavePlanSolicitado FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
        row_plan = cursor.fetchone()
        clave_plan_solicitado = row_plan[0] if row_plan else "---"

        # 2. Obtener Materias y sus Resultados
        cursor.execute("""
            SELECT 
                em.MateriaID, em.ClaveMateria, em.NombreMateria, em.Calificacion,
                em.AsignaturaID_Oficial, em.PorcentajeEquivalencia, em.Estatus, em.Comentarios,
                re.NombreAsignatura as PropuestaNombre, re.ClaveAsignatura as PropuestaClave
            FROM EquivalenciaMaterias em
            LEFT JOIN Asignaturas re ON em.AsignaturaID_Oficial = re.AsignaturaID
            WHERE em.EquivalenciaID = ?
        """, (equivalencia_id,))
        
        resultados = cursor.fetchall()

        # FETCH GRUPOS DE FUSIÓN (Si existen)
        # Dictionary: PropuestaID (AsignaturaDestinoID) -> { score, members: [id1, id2] }
        groups_map = {} 
        try:
            cursor.execute("SELECT AsignaturaDestinoID, ScoreGrupal, MateriasOrigenIDs FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ?", (equivalencia_id,))
            for g in cursor.fetchall():
                # g = (DestinoID, Score, "id1,id2")
                dest_id = g[0]
                if g[2]:
                    member_ids = [int(x) for x in g[2].split(',') if x.strip()]
                    groups_map[dest_id] = {
                        'score': g[1],
                        'members': member_ids
                    }
        except Exception as e:
            print(f"Warning: Could not fetch groups: {e}")

        lista_resultados = []
        
        # PRE-FETCH NAMES FOR MEMBER IDS (To build header)
        materia_names = {}
        try:
            cursor.execute("SELECT MateriaID, NombreMateria FROM EquivalenciaMaterias WHERE EquivalenciaID = ?", (equivalencia_id,))
            for r in cursor.fetchall():
                materia_names[r[0]] = r[1]
        except: pass

        for r in resultados:
            # r = (MateriaID, Clave, Nombre, Calif, PropuestaID, Porcentaje, Estatus, Nota, PropuestaOficial, ClavePropuesta)
            m_id = r[0]
            propuesta_id = r[4]
            estatus = r[6]
            
            # Detectar si es parte de un grupo
            group_data = groups_map.get(propuesta_id)
            
            detalles_rows = []
            score_grupal = 0
            is_group_member = False
            
            # NUEVO: Tratamos a TODOS los miembros (lideres y fusionados) como parte del grupo
            if group_data and m_id in group_data['members']:
                is_group_member = True
                score_grupal = group_data['score']
                members = group_data['members']
                
                # Fetch detalles de TODOS los miembros del grupo para mostrar el contexto completo
                # AUNQUE sea un miembro fusionado, queremos ver el panorama general
                placeholders = ','.join('?' for _ in members)
                query = f"SELECT TemaOrigen, TemaDestinoID, Porcentaje, Justificacion, MateriaID FROM EquivalenciaManualDetalles WHERE MateriaID IN ({placeholders})"
                cursor.execute(query, members)
                detalles_rows = cursor.fetchall()

            else:
                 # Si NO es parte de un grupo, cargar sus propios detalles normales
                 cursor.execute("SELECT TemaOrigen, TemaDestinoID, Porcentaje, Justificacion, MateriaID FROM EquivalenciaManualDetalles WHERE MateriaID = ?", (m_id,))
                 detalles_rows = cursor.fetchall()
            
            detalles = []
            
            # --- INJECT FUSION HEADER if it is part of a group ---
            if is_group_member:
                # Calcular scores individuales para el header
                member_scores = {}
                
                # Iterar detalles para sumar score por fuente
                for d in detalles_rows:
                    # d = (Origen, DestID, Score, Justif, FuenteID)
                    fid = d[4] # FuenteID (MateriaID original)
                    sc = d[2]
                    member_scores[fid] = member_scores.get(fid, 0) + sc
                    
                sum_total_score = sum(member_scores.values())
                
                header_parts = []
                for mid in group_data['members']:
                    m_name = materia_names.get(mid, str(mid))
                    m_sum = member_scores.get(mid, 0)
                    
                    # Contribution %
                    if sum_total_score > 0:
                        contrib = (m_sum / sum_total_score) * score_grupal
                    else:
                        contrib = 0
                        
                    header_parts.append(f"{m_name} ({contrib:.1f}%)")

                header_text = "Fusión: " + ", ".join(header_parts)
                
                detalles.append({
                    'src': header_text,
                    'tgt':  r[8] if r[8] else "Materia Destino", # Nombre Propuesta
                    'score': score_grupal
                })
            # --------------------------------------

            for dr in detalles_rows:
                # dr = (Origen, DestID, Score, Justif, FuenteID)
                
                # Nombre tema destino
                tgt_name = "---"
                if dr[1]:
                    cursor.execute("SELECT NombreTema FROM Temario WHERE TemaID = ?", (dr[1],))
                    t_row = cursor.fetchone()
                    if t_row: tgt_name = t_row[0]
                
                # Fallback: Usar justificacion si es Fusion Header o similar
                justificacion = dr[3]
                if tgt_name == "---" and justificacion and justificacion != 'Automatico':
                    tgt_name = justificacion
                
                # NUEVO: Indicar fuente si es un grupo
                src_txt = dr[0]
                
                # FILTER: Omitir filas redundantes generadas por el análisis automático
                # "Fusión de:" (Legacy) o "Fusión:" (Nuevo format)
                if "APORTE INDIVIDUAL AJUSTADO" in src_txt or src_txt.startswith("Fusión"):
                    continue

                # OPCION 2 (LIMPIA): Si es grupo, SOLO mostrar los detalles de ESTA materia (m_id)
                # El header ya da el resumen completo. Evitamos ruido.
                # dr[4] es el MateriaID de la fila de detalle.
                if is_group_member and dr[4] != m_id:
                    continue
                
                # PREFIJO ELIMINADO: Ya no es necesario porque filtramos por materia.

                detalles.append({
                    'src': src_txt,
                    'tgt': tgt_name,
                    'score': dr[2]
                })

            lista_resultados.append({
                'MateriaID': r[0],
                'ClaveMateria': r[1],
                'NombreMateria': r[2],
                'Calificacion': r[3],
                'PropuestaID': r[4], # AsignaturaID_Oficial
                'PropuestaClave': r[9] if r[9] else "",
                'Propuesta': r[8] if r[8] else ("Sin Coincidencia" if r[6] == 'Rechazado' else ""),     
                'TemarioOrigen': "", 
                'TemarioDestino': "",
                'Detalles': detalles,
                'Porcentaje': r[5] if r[5] else 0,
                'ScoreGrupal': score_grupal, # Inyectado correctamente
                'Estatus': r[6],
                'Nota': r[7]
            })

        # Ordenar resultados: Pendientes primero, luego por propuesta
        lista_resultados.sort(key=lambda x: (
            0 if x['Estatus'] == 'Pendiente' else 1, 
            x['Propuesta'] if x['Propuesta'] else "ZZZZ", 
            x['NombreMateria']
        ))

        return {
            'success': True, 
            'message': 'Datos recuperados.', 
            'resultados': lista_resultados,
            'ClavePlanSolicitado': clave_plan_solicitado
        }

    except Exception as e:
        return {'success': False, 'error': f"Error recuperando datos: {str(e)}"}
    finally:
        conn.close()
