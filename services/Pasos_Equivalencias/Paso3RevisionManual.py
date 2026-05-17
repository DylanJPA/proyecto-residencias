import pyodbc
from database import get_db_connection

def obtener_asignaturas_destino(plan_id=None, equivalencia_id=None):
    """
    Obtiene todas las asignaturas del plan de estudios destino (TESCO).
    Si se pasa equivalencia_id, buscamos el Plan ID destino asociado.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        real_plan_id = plan_id

        # Si nos dan equivalencia_id, buscamos el Plan Destino real (ISIC-210-224 etc)
        if equivalencia_id:
            # Obtenemos Clave y también el Nombre de la Carrera Solicitada por si acaso
            cursor.execute("SELECT ClavePlanSolicitado, CarreraSolicitada FROM EquivalenciaProcesos WHERE EquivalenciaID = ?", (equivalencia_id,))
            row = cursor.fetchone()
            
            if row:
                clave_plan = row[0].strip() if row[0] else None
                nombre_carrera = row[1].strip() if row[1] else None
                
                # ESTRATEGIA 1: Búsqueda Exacta (Normalizando espacios)
                if clave_plan:
                    cursor.execute("SELECT PlanID FROM PlanesDeEstudio WHERE LTRIM(RTRIM(ClavePlan)) = ?", (clave_plan,))
                    plan_row = cursor.fetchone()
                    if plan_row:
                        real_plan_id = plan_row[0]

                # ESTRATEGIA 2: Búsqueda Parcial Simple
                if not real_plan_id and clave_plan:
                    cursor.execute("SELECT PlanID FROM PlanesDeEstudio WHERE ClavePlan LIKE ?", (f"%{clave_plan}%",))
                    plan_row = cursor.fetchone()
                    if plan_row:
                        real_plan_id = plan_row[0]

                # ESTRATEGIA 3: Búsqueda por Componentes de Clave
                if not real_plan_id and clave_plan and '-' in clave_plan:
                    parts = clave_plan.split('-')
                    if len(parts) >= 2:
                        prefix = parts[0] # ISIC
                        suffix = parts[-1] # 224
                        
                        cursor.execute("SELECT PlanID, ClavePlan FROM PlanesDeEstudio WHERE ClavePlan LIKE ? AND ClavePlan LIKE ?", (f"%{prefix}%", f"%{suffix}%"))
                        rows = cursor.fetchall()
                        if rows:
                            real_plan_id = rows[0][0]

                # ESTRATEGIA 4: Búsqueda por Palabras Clave del Nombre (Tokenizado)
                if not real_plan_id and nombre_carrera:
                    words = [w for w in nombre_carrera.split() if len(w) > 3]
                    if words:
                        conditions = " AND ".join(["NombreCarrera LIKE ?"] * len(words))
                        params = [f"%{w}%" for w in words]
                        
                        cursor.execute(f"SELECT PlanID FROM PlanesDeEstudio WHERE {conditions}", params)
                        plan_row = cursor.fetchone()
                        if plan_row:
                            real_plan_id = plan_row[0]

            else:
                 print("DEBUG: No se encontro registro en EquivalenciaProcesos")

        if not real_plan_id:
            print(f"ERROR: Fallo resolucion para ID {equivalencia_id}.")
            
            # DEBUG FINAL: Imprimir qué planes existen para entender por qué falla
            try:
                cursor.execute("SELECT PlanID, ClavePlan FROM PlanesDeEstudio")
                all_plans = cursor.fetchall()
                print("--- DUMP PLANES DISPONIBLES ---")
                for p in all_plans:
                    print(f"ID: {p[0]} | Clave: {repr(p[1])}")
                print("-------------------------------")
            except:
                pass

            return {'success': False, 'error': 'No se pudo determinar el Plan Destino (Revise logs servidor)'}


            return {'success': False, 'error': 'No se pudo determinar el Plan Destino'}
        
        print(f"FINAL PLAN ID: {real_plan_id}")

        # CORRECCION: Usar Reticula para enlazar Plan con Asignaturas
        cursor.execute("""
            SELECT A.AsignaturaID, A.ClaveAsignatura, A.NombreAsignatura 
            FROM Asignaturas A
            JOIN Reticula R ON A.AsignaturaID = R.AsignaturaID
            WHERE R.PlanID = ? 
            ORDER BY A.NombreAsignatura ASC
        """, (real_plan_id,))
        
        rows = cursor.fetchall()
        asignaturas = []
        for r in rows:
            asignaturas.append({
                'id': r[0],
                'clave': r[1],
                'nombre': r[2]
            })
        return {'success': True, 'asignaturas': asignaturas}
    except Exception as e:
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()

def obtener_temario_destino(asignatura_id):
    """
    Obtiene los temas de una asignatura destino.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # CORRECCION: Tabla es 'Temario' (singular) y ordenamos por NumeroTema si existe, sino default
        temas = []
        try:
            # Intento 1: Con NumeroTema
            cursor.execute("SELECT TemaID, NombreTema, NumeroTema FROM Temario WHERE AsignaturaID = ? ORDER BY NumeroTema ASC", (asignatura_id,))
            rows = cursor.fetchall()
            temas = [{'id': r[0], 'nombre': r[1], 'numero': r[2]} for r in rows]
        except:
             # Fallback si NumeroTema no existe
            cursor.execute("SELECT TemaID, NombreTema FROM Temario WHERE AsignaturaID = ?", (asignatura_id,))
            rows = cursor.fetchall()
            temas = [{'id': r[0], 'nombre': r[1], 'numero': None} for r in rows]
            
        return {'success': True, 'temas': temas}

    except Exception as e:
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()


def obtener_temario_origen(materia_id):
    """
    Obtiene los temas de una asignatura de origen.
    Prioridad:
    1. TemariosExternos (Tabla nueva).
    2. Extracción Directa de PDF (fallback para datos antiguos).
    """
    conn = get_db_connection()
    try:
        print(f"--- DEBUG TEMARIO ORIGEN ID: {materia_id} ---")
        cursor = conn.cursor()
        temas = []

        # 1. Obtener datos de la Materia Origen (EquivalenciaMaterias)
        cursor.execute("SELECT ClaveMateria, NombreMateria FROM EquivalenciaMaterias WHERE MateriaID = ?", (materia_id,))
        row_materia = cursor.fetchone()
        
        if not row_materia:
            return {'success': False, 'error': 'Materia no encontrada'}
            
        clave_materia = row_materia[0]
        nombre_materia = row_materia[1]
        
        # 2. Buscar ID en AsignaturasExternas
        ae_id = None
        
        # Estrategia A: Por Clave
        cursor.execute("SELECT AsignaturaExternaID FROM AsignaturasExternas WHERE ClaveAsignatura = ?", (clave_materia,))
        ae_row = cursor.fetchone()
        
        if ae_row:
             ae_id = ae_row[0]
        else:
             # Estrategia B: Por Nombre
             cursor.execute("SELECT AsignaturaExternaID FROM AsignaturasExternas WHERE NombreAsignatura = ?", (nombre_materia,))
             ae_row = cursor.fetchone()
             if ae_row:
                 ae_id = ae_row[0]

        if not ae_id:
            print(f"No match in AsignaturasExternas for {nombre_materia}")
            # Fallback: Return empty to trigger Frontend Cache (which has the PDF parsed data)
            return {'success': True, 'temas': []}

        # 3. Intentar TemariosExternos (Esquema nuevo)
        try:
            print(f"Strat 1: Checking TemariosExternos for AE_ID {ae_id}...")
            cursor.execute("SELECT NombreTema FROM TemariosExternos WHERE AsignaturaExternaID = ? ORDER BY NumeroTema ASC", (ae_id,))
            rows = cursor.fetchall()
            if rows:
                temas = [r[0] for r in rows]
                print(f"Strat 1 Found: {len(temas)} topics.")
        except Exception as e: 
            print(f"Strat 1 Error: {e}")

        if not temas:
            print("Strat 1: No rows found. Returning empty to trigger Frontend Cache.")

        return {'success': True, 'temas': temas}
    except Exception as e:
        print(f"Error in obtener_temario_origen: {e}")
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()

def limpiar_analisis_previo(materia_origen_id):
    """
    Elimina cualquier registro en EquivalenciaDetalles para esta materia origen
    y resetea su estatus en EquivalenciaMaterias.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Borrar detalles previos (el análisis granular automático)
        cursor.execute("DELETE FROM EquivalenciaDetalles WHERE MateriaID = ?", (materia_origen_id,))
        
        # 2. Resetear campos de resultado en la tabla principal
        # IMPORTANTE: No borramos la MateriaID, solo limpiamos su 'match'
        cursor.execute("""
            UPDATE EquivalenciaMaterias
            SET AsignaturaID_Oficial = NULL,
                PropuestaID = NULL,
                PorcentajeEquivalencia = 0,
                Estatus = 'Pendiente',
                MetodoAnalisis = 'Manual'
            WHERE MateriaID = ?
        """, (materia_origen_id,))
        
        conn.commit()
        return {'success': True}
    except Exception as e:
        conn.rollback()
        return {'success': False, 'error': str(e)}
        conn.close()


def verificar_y_separar_fusion(materia_id_que_se_va, equivalencia_id, cursor):
    """
    Detecta si la materia pertenece a un grupo, la remueve y recalcula el score de los sobrevivientes.
    """
    try:
        # 1. Buscar grupos donde esté esta materia
        cursor.execute("SELECT AsignaturaDestinoID, MateriasOrigenIDs, ScoreGrupal FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ?", (equivalencia_id,))
        grupos = cursor.fetchall()
        
        for row in grupos:
            dest_id = row[0]
            ids_str = row[1]
            
            member_ids = [int(x) for x in ids_str.split(',') if x.strip()]
            target_id = int(materia_id_que_se_va)
            
            if target_id in member_ids:
                # ENCONTRADO!
                new_members = [m for m in member_ids if m != target_id]
                
                # A. CASO: YA NO HAY NADIE (O era el unico)
                if not new_members:
                    cursor.execute("DELETE FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ? AND AsignaturaDestinoID = ?", (equivalencia_id, dest_id))
                    continue

                # B. CASO: SOBREVIVIENTES
                # Recalcular Score
                placeholders = ','.join('?' for _ in new_members)
                
                # Sumar porcentajes de temas DE LOS SOBREVIVIENTES
                # Solo detalles con TemaDestinoID != NULL (evitar headers/meta)
                # REGLA DE ORO: No sumar doble si dos materias cubren el MISMO tema.
                # Tomamos el MAX coverage para cada TemaDestinoID
                query_sum = f"""
                    SELECT SUM(T.MaxP) 
                    FROM (
                        SELECT MAX(Porcentaje) as MaxP
                        FROM EquivalenciaManualDetalles 
                        WHERE MateriaID IN ({placeholders}) 
                        AND TemaDestinoID IS NOT NULL
                        GROUP BY TemaDestinoID
                    ) AS T
                """
                cursor.execute(query_sum, new_members)
                result_sum = cursor.fetchone()
                total_percent_raw = result_sum[0] if result_sum and result_sum[0] else 0
                
                # Contar temas destino para promediar
                cursor.execute("SELECT COUNT(*) FROM Temario WHERE AsignaturaID = ?", (dest_id,))
                total_temas_dest = cursor.fetchone()[0]
                
                new_score = 0
                if total_temas_dest > 0:
                    raw_calc = total_percent_raw / total_temas_dest
                    new_score = round(min(raw_calc, 100.0), 1)
                
                # Determinar Estatus de Sobrevivientes
                new_status = 'Aceptado' if new_score >= 80 else 'Pendiente'
                
                # CASO B.1: Solo queda 1 sobreviviente -> DISOLVER GRUPO
                if len(new_members) == 1:
                    survivor = new_members[0]
                    cursor.execute("DELETE FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ? AND AsignaturaDestinoID = ?", (equivalencia_id, dest_id))
                    
                    cursor.execute("""
                        UPDATE EquivalenciaMaterias
                        SET PorcentajeEquivalencia = ?,
                            Estatus = ?,
                            MetodoAnalisis = 'Manual', -- Ya no es fusion
                            Comentarios = 'Ex-Fusion (Separado)'
                        WHERE MateriaID = ?
                    """, (new_score, new_status, survivor))
                    
                # CASO B.2: Quedan > 1 -> MANTENER GRUPO
                else:
                    new_ids_str = ",".join(map(str, new_members))
                    # Actualizar Grupo
                    cursor.execute("""
                        UPDATE EquivalenciaAnalisisGrupos
                        SET ScoreGrupal = ?,
                            MateriasOrigenIDs = ?
                        WHERE EquivalenciaID = ? AND AsignaturaDestinoID = ?
                    """, (new_score, new_ids_str, equivalencia_id, dest_id))
                    
                    # Actualizar Miembros
                    params_members = [new_score] + new_members
                    cursor.execute(f"""
                        UPDATE EquivalenciaMaterias
                        SET PorcentajeEquivalencia = ?,
                            Estatus = 'Fusionada'
                        WHERE MateriaID IN ({placeholders})
                    """, params_members)

    except Exception as e:
        print(f"Error en verificar_y_separar_fusion: {e}")
        # No bloquear flujo principal

def guardar_mapeo_manual_service(data):
    """
    Guarda el mapeo manual realizado en el frontend.
    Maneja:
    1. Asignacion de materia destino oficial.
    2. Score total y Estatus.
    3. Detalle de mapeo (EquivalenciaDetalles).
    4. Fusion de materias (marcar extras como 'Fusionada').
    """
    equivalencia_id = data.get('equivalencia_id')
    materia_origen_id = data.get('materia_origen_id')
    asignatura_destino_id = data.get('asignatura_destino_id')
    materias_extra_ids = data.get('materias_extra_ids', []) # Lista de IDs fusionados
    
    es_global = data.get('es_global', False)
    score_total = float(data.get('score_total', 0))
    mapeo = data.get('mapeo', []) # Lista de {tema_destino_id, tema_origen, score}

    # Validaciones basicas
    if not materia_origen_id or not asignatura_destino_id:
         return {'success': False, 'error': 'Faltan IDs de materia origen o destino'}

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # --- NUEVO: Verificar si esta materia era parte de un grupo y separarla ---
        # Esto asegura que si editamos un miembro de un grupo, el grupo restante se recalcule
        verificar_y_separar_fusion(materia_origen_id, equivalencia_id, cursor)

        # ADICIONAL: Verificar también las materias EXTRAS que estamos robando/uniendo
        # Si 'Derecho' estaba fusionada con 'Civil', y ahora la unimos a 'Etica',
        # 'Derecho' debe salir de su grupo anterior.
        if materias_extra_ids:
            for extra_id in materias_extra_ids:
                # Evitar llamar 2 veces si el frontend mandó el mismo ID (raro pero posible)
                if str(extra_id) != str(materia_origen_id):
                     verificar_y_separar_fusion(extra_id, equivalencia_id, cursor)

        # 1. Limpiar historial previo de la materia PRINCIPAL
        cursor.execute("DELETE FROM EquivalenciaManualDetalles WHERE MateriaID = ?", (materia_origen_id,))

        # 1.1. Limpiar historial previo de las materias EXTRAS (si las hay)
        # MOVIDO: Hacemos esto antes de insertar los nuevos detalles en el paso 3
        if materias_extra_ids:
             for extra_id in materias_extra_ids:
                 cursor.execute("DELETE FROM EquivalenciaManualDetalles WHERE MateriaID = ?", (extra_id,))

        # 2. Actualizar Materia PRINCIPAL (EquivalenciaMaterias)
        estatus = 'Pendiente'
        if score_total >= 80.0: estatus = 'Aceptado'
        elif score_total < 80.0: estatus = 'Rechazado' # O 'Pendiente' si prefieres

        cursor.execute("""
            UPDATE EquivalenciaMaterias
            SET AsignaturaID_Oficial = ?,
                PropuestaID = ?, 
                PorcentajeEquivalencia = ?,
                Estatus = ?,
                MetodoAnalisis = 'Manual',
                Comentarios = 'Revisión Manual'
            WHERE MateriaID = ?
        """, (asignatura_destino_id, asignatura_destino_id, score_total, estatus, materia_origen_id))

        # 3. Guardar Detalles (Solo si no es global y hay mapeo)
        scores_por_materia = {} # Accumulator: { materia_id: total_score }

        if not es_global and mapeo:
            for m in mapeo:
                t_dest_id = m.get('tema_destino_id')
                t_orig_txt = m.get('tema_origen')
                score_item = m.get('score', 0)
                
                # CORRECCION: Usar el ID de la fuente real (si viene del frontend) o el default
                real_materia_id = m.get('source_materia_id', materia_origen_id) 
                
                # Acumular score (Asegurar que sea float-safe)
                try: 
                    sc_val = float(score_item) 
                except: 
                    sc_val = 0
                
                # El score_item es el porcentaje RAW (0-100) que se asignó. 
                # Pero para saber la contribución al promedio FINAL, necesitamos saber el total de temas del destino?
                # No necesariamente. `score_total` ya viene calculado como PROMEDIO del frontend.
                # PERO, el frontend calcula promedioGlobal = Sum(scores) / TotalTemas.
                # Nosotros aqui recibimos los scores individuales.
                # Si sumamos los scores raw, tenemos el numerador.
                # Para tener el % contribution, necesitamos dividir por N_Temas_Destino.
                # N_Temas_Destino no lo tenemos facil aqui sin query.
                
                # Estrategia Alternativa:
                # El frontend manda `score_total` que es el promedio final correcto.
                # Podemos distribuir ese `score_total` proporcionalmente a la suma de scores raw de cada uno.
                # TotalRaw = Sum(All Scores). EticaRaw = 100. DerechoRaw = 40.
                # EticaContrib = (100 / 140) * score_total.
                # Esto es preciso.
                
                real_mid_int = int(real_materia_id) if real_materia_id else int(materia_origen_id)
                scores_por_materia[real_mid_int] = scores_por_materia.get(real_mid_int, 0) + sc_val

                # Insertar en la NUEVA tabla
                cursor.execute("""
                    INSERT INTO EquivalenciaManualDetalles (MateriaID, TemaDestinoID, Porcentaje, TemaOrigen, Justificacion)
                    VALUES (?, ?, ?, ?, ?)
                """, (real_materia_id, t_dest_id, score_item, t_orig_txt, 'Mapeo Manual'))

        # Calcular contribuciones normalizadas
        total_raw_sum = sum(scores_por_materia.values())
        
        # 4. Manejar FUSION (Materias Extras)
        if materias_extra_ids:
            for extra_id in materias_extra_ids:
                extra_id_int = int(extra_id)
                
                # Calcular contribucion individual
                my_raw = scores_por_materia.get(extra_id_int, 0)
                my_final_score = 0
                if total_raw_sum > 0:
                    my_final_score = (my_raw / total_raw_sum) * score_total
                
                # A. (ELIMINADO - MOVIDO AL INICIO)
                
                # B. Marcar como FUSIONADA con su score parcial
                cursor.execute("""
                    UPDATE EquivalenciaMaterias
                    SET Estatus = 'Fusionada',
                        AsignaturaID_Oficial = ?,    -- FIX: Set Official ID
                        PorcentajeEquivalencia = ?,  -- FIX: Save Partial Score
                        MetodoAnalisis = 'Fusion',
                        PropuestaID = ?, 
                        Comentarios = ?
                    WHERE MateriaID = ?
                """, (asignatura_destino_id, my_final_score, asignatura_destino_id, f"Fusionada Manualmente con Materia ID {materia_origen_id}", extra_id))

        # 5. REGISTRAR GRUPO (Crucial para que el frontend sepa que es una fusion)
        if materias_extra_ids:
            todos_miembros = [int(materia_origen_id)] + [int(mid) for mid in materias_extra_ids]
            ids_str = ",".join(map(str, todos_miembros))
            
            # Borrar grupo previo si existia para esta propuesta/lider
            # (Limpieza simple para evitar duplicados erroneos)
            cursor.execute("DELETE FROM EquivalenciaAnalisisGrupos WHERE EquivalenciaID = ? AND AsignaturaDestinoID = ? AND MateriasOrigenIDs LIKE ?", 
                           (equivalencia_id, asignatura_destino_id, f"%{materia_origen_id}%"))
                           
            cursor.execute("""
                INSERT INTO EquivalenciaAnalisisGrupos (EquivalenciaID, AsignaturaDestinoID, ScoreGrupal, MateriasOrigenIDs, Justificacion)
                VALUES (?, ?, ?, ?, ?)
            """, (equivalencia_id, asignatura_destino_id, score_total, ids_str, 'Fusion Manual'))


        conn.commit()
        return {'success': True, 'estatus_final': estatus}

    except Exception as e:
        conn.rollback()
        print(f"Error guardar_mapeo_manual: {e}")
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()

def actualizar_estatus_materia(materia_id, nuevo_estatus):
    """
    Actualiza el estatus de una materia.
    Si pertenece a un grupo fusionado, actualiza a TODOS los miembros del grupo.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # 1. Verificar si es parte de un grupo
        cursor.execute("SELECT EquivalenciaID, AsignaturaDestinoID, MateriasOrigenIDs FROM EquivalenciaAnalisisGrupos WHERE MateriasOrigenIDs LIKE ?", (f"%{materia_id}%",))
        grupos = cursor.fetchall()
        
        target_ids = [str(materia_id)]
        found_group = False
        
        for g in grupos:
            # Verificar con split exacto
            members = g[2].split(',')
            members = [m.strip() for m in members]
            
            if str(materia_id) in members:
                # Es el grupo correcto
                target_ids = members
                found_group = True
                break
        
        # 2. Actualizar Estatus
        id_placeholders = ','.join('?' for _ in target_ids)
        query = f"UPDATE EquivalenciaMaterias SET Estatus = ? WHERE MateriaID IN ({id_placeholders})"
        params = [nuevo_estatus] + target_ids
        
        cursor.execute(query, params)
        conn.commit()
        
        return {'success': True, 'updated_ids': target_ids, 'is_group': found_group}

    except Exception as e:
        conn.rollback()
        print(f"Error actualizando estatus: {e}")
        return {'success': False, 'error': str(e)}
    finally:
        conn.close()
