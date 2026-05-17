from fpdf import FPDF
from datetime import datetime

class AnalisisPDF(FPDF):
    def __init__(self):
        super().__init__('P', 'mm', 'A4')
        # --- CORRECCIÓN CLAVE ---
        # Aumentamos el margen inferior a 40mm para que la tabla NO toque el pie de página
        self.set_auto_page_break(auto=True, margin=40)
        self.set_margins(15, 20, 15) # Margen sup un poco más amplio

    def header(self):
        # --- LOGOS ---
        self.set_draw_color(200, 200, 200)
        self.rect(15, 10, 50, 20) 
        self.set_xy(15, 15)
        self.set_font('helvetica', 'I', 8)
        self.cell(50, 10, '[AQUÍ IRÁ LOGO SEP]', align='C', border=0)

        # --- CORRECCIÓN: Solo "Tecnológico Nacional..." a la derecha ---
        self.set_xy(110, 18) # Ajusté un poco la altura
        self.set_font('helvetica', 'B', 11) 
        self.set_text_color(180, 180, 180) # Gris claro (como marca de agua)
        self.cell(85, 5, 'TECNOLÓGICO NACIONAL DE MÉXICO', align='R', border=0)
        
        self.set_draw_color(0, 0, 0)
        self.set_text_color(0, 0, 0)
        self.ln(20) # Espacio para bajar del área de logos a los títulos

        # --- TÍTULOS CENTRADOS (Orden Correcto) ---
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(120, 120, 120) # Gris oscuro
        self.cell(0, 5, 'ANEXO VI. ANÁLISIS ACADÉMICO DE CONVALIDACIÓN DE ESTUDIOS', align='C', new_x="LMARGIN", new_y="NEXT")
        
        # AQUÍ ES DONDE DEBE IR EL NOMBRE DE LA ESCUELA (Centrado y destacado)
        self.set_font('helvetica', 'B', 12)
        self.set_text_color(100, 100, 100) # Gris un poco más fuerte
        self.cell(0, 6, 'Instituto Tecnológico de Estudios Superiores de Coacalco', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, 'Análisis Académico de Resolución de Convalidación de Estudios', align='C', new_x="LMARGIN", new_y="NEXT")
        self.ln(5)


    def footer(self):
        # --- PIE DE PÁGINA CORREGIDO ---
        # Nos colocamos a 35mm del final de la hoja
        self.set_y(-35) 
        self.set_font('helvetica', '', 7)
        self.set_text_color(0) # Negro puro
        
        # Línea c.c.p.
        self.cell(0, 4, 'c.c.p. Departamento de Servicios Escolares o su equivalente en los Institutos Tecnológicos Descentralizados.', align='L', new_x="LMARGIN", new_y="NEXT")
        
        # Notas adicionales (incisos c y d)
        self.ln(2)
        # Nota principal
        self.cell(0, 3, '2 Para el porcentaje se considera lo siguiente:', new_x="LMARGIN", new_y="NEXT")
        
        # Incisos con sangría
        self.set_x(25) 
        self.cell(0, 3, 'c)  El contenido programado es menor al 80%.', new_x="LMARGIN", new_y="NEXT")
        
        self.set_x(25) 
        self.cell(0, 3, 'd)  Estas (dos o más) asignaturas cumplen, conjuntamente, con el contenido de la asignatura.', new_x="LMARGIN", new_y="NEXT")
        
        # Número de página al final derecha (opcional, se ve pro)
        self.set_y(-15)
        self.set_font('helvetica', 'I', 7)
        self.cell(0, 10, f'Pág {self.page_no()}/{{nb}}', align='R')

    def generar_documento(self, datos_generales, lista_materias, firmas):
        self.add_page()
        
        # --- FECHA ---
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        hoy = datetime.now()
        fecha_esp = f"{hoy.day} de {meses[hoy.month-1]} de {hoy.year}"
        
        self.set_font('helvetica', '', 10)
        self.cell(0, 5, f'Fecha: {fecha_esp}', align='R', new_x="LMARGIN", new_y="NEXT")
        self.ln(5)

        # --- NOMBRE DEL ESTUDIANTE ---
        self.set_font('helvetica', '', 10)
        self.cell(40, 5, 'Nombre del estudiante:') 
        self.set_font('helvetica', 'B', 10)
        # Aseguramos string
        self.cell(0, 5, str(datos_generales.get('nombre_alumno', '')), new_x="LMARGIN", new_y="NEXT")
        self.ln(5)

        # --- TABLA COMPARATIVA (DE / A) ---
        w_col = 90
        h_row = 6
        
        self.set_font('helvetica', 'B', 8)
        # Borde superior grueso simulado o normal
        self.cell(w_col, h_row, 'De:', 1, align='C')
        self.cell(w_col, h_row, 'A:', 1, align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', '', 7)
        
        # Datos Tabla Encabezado
        self.cell(w_col, h_row, f"Nombre del Plan de Estudios: {datos_generales.get('carrera_origen', '')}", 1)
        self.cell(w_col, h_row, f"Nombre y clave del Plan de Estudios: {datos_generales.get('carrera_destino', '')}", 1, new_x="LMARGIN", new_y="NEXT")
        
        self.cell(w_col, h_row, f"Clave del plan de Estudios: {datos_generales.get('plan_origen', '')}", 1)
        self.cell(w_col, h_row, f"Clave del plan de Estudios: {datos_generales.get('plan_destino', '')}", 1, new_x="LMARGIN", new_y="NEXT")
        
        inst_origen = str(datos_generales.get('institucion_origen', ''))
        # Recorte seguro
        if len(inst_origen) > 55: inst_origen = inst_origen[:52] + "..."
        
        self.cell(w_col, h_row, f"Institución: {inst_origen}", 1)
        self.cell(w_col, h_row, "Institución receptora: Tecnológico de Estudios Superiores de Coacalco", 1, new_x="LMARGIN", new_y="NEXT")
        
        self.ln(5)

        # --- TABLA DE MATERIAS ---
        w = [10, 60, 20, 10, 55, 15, 10] # Ajusté anchos para que sumen ~180 y quepa mejor
        h = 8
        
        self.set_font('helvetica', 'B', 7)
        self.set_fill_color(240, 240, 240) # Fondo grisecito encabezado
        self.cell(w[0], h, 'No.', 1, align='C', fill=True)
        self.cell(w[1], h, 'Asignaturas cursadas', 1, align='C', fill=True)
        self.cell(w[2], h, 'Clave', 1, align='C', fill=True)
        self.cell(w[3], h, 'Calif.', 1, align='C', fill=True)
        self.cell(w[4], h, 'Asignatura a convalidar', 1, align='C', fill=True)
        self.cell(w[5], h, 'Clave', 1, align='C', fill=True)
        self.cell(w[6], h, '%', 1, align='C', fill=True, new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', '', 7)
        
        contador = 1
        for materia in lista_materias:
            # Recuperar datos con seguridad (si viene None pone cadena vacía)
            nombre_origen = str(materia.get('nombre_origen') or '')
            clave_origen = str(materia.get('clave_origen') or '')
            calif_origen = str(materia.get('calificacion_origen') or '')

            # Lógica Estatus
            es_aceptada = materia.get('estatus') in ['Aceptada', 'Pre-Aceptada']
            
            if es_aceptada:
                nombre_destino = str(materia.get('nombre_destino') or '')
                clave_destino = str(materia.get('clave_destino') or '')
                porcentaje = f"{materia.get('porcentaje', 100)}%"
            else:
                nombre_destino = "-----------------------"
                clave_destino = "-------"
                porcentaje = "0%"

            # IMPORTANTE: Recortar nombres largos para que no rompan la fila
            if len(nombre_origen) > 35: nombre_origen = nombre_origen[:32] + "..."
            if len(nombre_destino) > 35: nombre_destino = nombre_destino[:32] + "..."

            # Dibujar Fila
            self.cell(w[0], h, str(contador), 1, align='C')
            self.cell(w[1], h, nombre_origen, 1)
            self.cell(w[2], h, clave_origen, 1, align='C')
            self.cell(w[3], h, calif_origen, 1, align='C') 
            
            self.cell(w[4], h, nombre_destino, 1)
            self.cell(w[5], h, clave_destino, 1, align='C')
            self.cell(w[6], h, porcentaje, 1, align='C', new_x="LMARGIN", new_y="NEXT")
            
            contador += 1
            
        self.ln(3)
        self.set_font('helvetica', '', 7)
        self.cell(0, 5, 'Nota: Este formato contiene todas las asignaturas analizadas que ampara el certificado parcial o el kárdex presentado.', new_x="LMARGIN", new_y="NEXT")
        
        self.ln(15) # Espacio para firmas

        # ... (código anterior de la tabla) ...
        self.ln(15) 

        # --- FIRMAS ---
        if self.get_y() > 230:
            self.add_page()
            
        y_start = self.get_y()
        
        # === COLUMNA IZQUIERDA (Presidente) ===
        self.set_xy(20, y_start)
        self.set_font('helvetica', 'B', 9)
        self.cell(70, 5, 'Documento analizado', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_xy(20, y_start + 20) 
        self.cell(70, 0, '', 'T') # Línea de firma
        self.set_xy(20, y_start + 21)
        self.cell(70, 4, str(firmas.get('nombre_presidente', '')), align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_xy(20, y_start + 25)
        self.set_font('helvetica', '', 8)
        # USA EL CARGO DINÁMICO AQUÍ
        self.cell(70, 4, str(firmas.get('cargo_presidente', 'Presidente de Academia')), align='C', new_x="LMARGIN", new_y="NEXT")
        
        # === COLUMNA DERECHA (Jefe de División) ===
        self.set_xy(110, y_start)
        self.set_font('helvetica', 'B', 9)
        self.cell(70, 5, 'por Vo. Bo.', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_xy(110, y_start + 20)
        self.cell(70, 0, '', 'T') # Línea de firma
        self.set_xy(110, y_start + 21)
        
        nombre_dest = str(firmas.get('nombre_destinatario') or 'PENDIENTE')
        self.cell(70, 4, nombre_dest, align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_xy(110, y_start + 25)
        self.set_font('helvetica', '', 8)
        # USA EL CARGO DINÁMICO AQUÍ
        self.cell(70, 4, str(firmas.get('cargo_destinatario', 'Jefe de División')), align='C', new_x="LMARGIN", new_y="NEXT")

        return self.output()