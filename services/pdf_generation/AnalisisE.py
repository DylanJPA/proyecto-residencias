from fpdf import FPDF
from datetime import datetime

class AnalisisEquivalenciaPDF(FPDF):
    def __init__(self):
        super().__init__('P', 'mm', 'A4')
        self.set_auto_page_break(auto=True, margin=35)
        self.set_margins(15, 20, 15)

    def header(self):
        # --- LOGOS ---
        self.set_draw_color(200, 200, 200)
        self.rect(15, 10, 50, 20) 
        self.set_xy(15, 16)
        self.set_font('helvetica', 'I', 8)
        self.cell(50, 10, '[AQUÍ IRÁ LOGO SEP]', align='C', border=0)

        self.set_xy(110, 18) 
        self.set_font('helvetica', 'B', 11) 
        self.set_text_color(180, 180, 180) 
        self.cell(85, 5, 'TECNOLÓGICO NACIONAL DE MÉXICO', align='R', border=0)
        
        self.set_draw_color(0, 0, 0)
        self.set_text_color(0, 0, 0)
        self.ln(22) 

        # --- TÍTULOS ---
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(100, 100, 100) 
        self.cell(0, 5, 'ANEXO XIV. ANÁLISIS ACADÉMICO DE RESOLUCIÓN DE EQUIVALENCIA DE ESTUDIOS', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 12)
        self.set_text_color(50, 50, 50)
        self.cell(0, 8, 'Instituto Tecnológico de Estudios Superiores de Coacalco', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 5, 'Análisis académico de Resolución de Equivalencia de Estudios', align='C', new_x="LMARGIN", new_y="NEXT")
        self.ln(5)

    def footer(self):
        self.set_y(-45) 
        self.set_font('helvetica', '', 7)
        self.set_text_color(0) 
        
        # C.C.P
        self.cell(0, 4, 'c.c.p. Departamento de Servicios Escolares o su equivalente en los Institutos Tecnológicos Descentralizados.', align='L', new_x="LMARGIN", new_y="NEXT")
        
        # Notas
        self.ln(2)
        
        self.set_font('helvetica', '', 6)
        # 3
        self.cell(5, 4, '3', align='R') 
        self.cell(0, 4, 'Para el porcentaje se considera lo siguiente:', align='L', new_x="LMARGIN", new_y="NEXT")
        
        self.set_x(25) # Indentation
        self.cell(5, 4, 'c)', align='R')
        self.cell(0, 4, 'El contenido programado es menor al 80%.', align='L', new_x="LMARGIN", new_y="NEXT")
        
        self.set_x(25)
        self.cell(5, 4, 'd)', align='R')
        self.multi_cell(0, 4, 'Estas (dos o más) asignaturas cumplen, conjuntamente, con el contenido de la asignatura.', align='L')
        
        self.set_y(-15)
        self.set_font('helvetica', 'I', 7)
        self.cell(0, 10, f'Pág {self.page_no()}/{{nb}}', align='R')

    def generar_documento(self, datos_generales, lista_materias, firmas):
        self.add_page()
        
        # --- DATOS ALUMNO Y FECHA ---
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        hoy = datetime.now()
        fecha_esp = f"Fecha: {hoy.day} de {meses[hoy.month-1]} de {hoy.year}"
        
        self.set_font('helvetica', '', 10)
        self.cell(0, 5, fecha_esp, align='R', new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

        # Nombre Alumno
        self.set_font('helvetica', 'B', 10)
        self.cell(40, 5, 'Nombre del estudiante:', align='L') 
        self.set_font('helvetica', '', 10)
        self.cell(0, 5, str(datos_generales.get('nombre_alumno', '')), new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

        # --- TABLA COMPARATIVA (Encabezados Instituciones) ---
        w_col = 90
        h_row = 6
        
        self.set_font('helvetica', 'B', 8)
        self.cell(w_col, h_row, 'De:', 1, align='C')
        self.cell(w_col, h_row, 'A:', 1, align='C', new_x="LMARGIN", new_y="NEXT")
        
        # Contenido Tabla Comparativa
        self.set_font('helvetica', '', 7)
        
        # Fila 1: Planes
        x_start = self.get_x()
        y_start = self.get_y()
        
        # Celda Izq 
        self.cell(w_col, h_row, f"Nombre del Plan de Estudios: {datos_generales.get('carrera_origen', '')}", 1, align='L')
        
        # Celda Der 
        self.set_xy(x_start + w_col, y_start)
        self.multi_cell(w_col, h_row/2, f"Nombre y clave del Plan de Estudios del Tecnológico Nacional de México:\n{datos_generales.get('carrera_destino', '')}", 1, align='L')
        
        # Fila 2: Instituciones
        self.set_xy(15, self.get_y()) 
        inst_origen = str(datos_generales.get('institucion_origen', ''))
        if len(inst_origen) > 60: inst_origen = inst_origen[:57] + "..."
        
        self.cell(w_col, h_row, f"Institución de procedencia: {inst_origen}", 1, align='L')
        self.cell(w_col, h_row, f"Institución receptora: {datos_generales.get('institucion_destino', 'Tecnológico de Estudios Superiores de Coacalco')}", 1, align='L', new_x="LMARGIN", new_y="NEXT")
        
        self.ln(5)

        # --- TABLA DE MATERIAS (Diseño Anexo XIV) ---
        # Total Width 180mm (A4 210 - 15 - 15)
        # [8, 66, 66, 25, 15]
        w = [8, 66, 66, 25, 15] 
        h = 6
        
        self.set_font('helvetica', 'B', 7)
        self.set_fill_color(240, 240, 240) 

        # Header Row
        x_head_start = self.get_x()
        y_head_start = self.get_y()
        
        # 1. No
        self.cell(w[0], h*2, 'No.', 1, align='C', fill=True)
        # 2. Origen
        self.cell(w[1], h*2, 'Asignaturas cursadas de otra institución', 1, align='C', fill=True)
        
        # 3. Destino (MultiLine)
        x_head = self.get_x() 
        self.multi_cell(w[2], h, 'Asignaturas equiparables con el plan y programa de estudios del Tecnológico Nacional de México', 1, align='C', fill=True)
        self.set_xy(x_head + w[2], y_head_start) 
        
        # 4. Clave
        self.cell(w[3], h*2, 'Clave Asignatura', 1, align='C', fill=True)
        
        # 5. Porcentaje
        x_pct = self.get_x()
        self.multi_cell(w[4], h, '%3\nporcentaje', 1, align='C', fill=True)
        self.set_xy(x_pct + w[4], y_head_start) 
        
        self.set_xy(15, y_head_start + h*2) 
        
        self.set_font('helvetica', '', 7)
        
        contador = 1
        for item in lista_materias:
            
            nombre_destino = str(item.get('nombre_destino', ''))
            clave_destino = str(item.get('clave_destino', ''))
            porcentaje = str(item.get('porcentaje', '0%'))
            
            nombres_origen_list = item.get('nombres_origen', []) 
            if isinstance(nombres_origen_list, str): nombres_origen_list = [nombres_origen_list]
            if not nombres_origen_list: nombres_origen_list = ["(Sin Nombre)"]

            line_height = 5
            
            # Calcular líneas necesarias para Origen
            total_lines_origen = 0
            for nom in nombres_origen_list:
                # w=66mm, ~2.5mm per char -> ~26 chars conservative -> use 30
                lines = (len(str(nom)) // 30) + 1 
                total_lines_origen += lines
            
            # Calcular líneas para Destino
            lines_dest = (len(nombre_destino) // 30) + 1
            
            lines_max = max(total_lines_origen, lines_dest)
            if lines_max < 1: lines_max = 1
            h_cell_total = lines_max * line_height
            
            # Verificar salto de página
            if self.get_y() + h_cell_total > 230: # Margin bottom safety for larger footer
                self.add_page()
            
            # --- DIBUJAR CELDAS ---
            x_curr = self.get_x()
            y_curr = self.get_y()
            
            # 1. No.
            self.rect(x_curr, y_curr, w[0], h_cell_total)
            self.cell(w[0], h_cell_total, str(contador), 0, align='C')
            x_curr += w[0]
            
            # 2. Origen (Puede ser multilinea o varias materias)
            self.set_xy(x_curr, y_curr)
            self.rect(x_curr, y_curr, w[1], h_cell_total)
            
            y_txt = y_curr + 1 # padding top
            for nom in nombres_origen_list:
                self.set_xy(x_curr, y_txt)
                self.multi_cell(w[1], line_height, str(nom), 0, align='L')
                lines_this = (len(str(nom)) // 30) + 1
                y_txt += (lines_this * line_height)
                
            x_curr += w[1]
            self.set_y(y_curr) 

            # 3. Destino
            self.set_xy(x_curr, y_curr)
            self.rect(x_curr, y_curr, w[2], h_cell_total)
            self.multi_cell(w[2], line_height, nombre_destino, 0, align='L')
            x_curr += w[2]
            self.set_y(y_curr)

            # 4. Clave
            self.set_xy(x_curr, y_curr)
            self.rect(x_curr, y_curr, w[3], h_cell_total)
            self.cell(w[3], h_cell_total, clave_destino, 0, align='C')
            x_curr += w[3]

            # 5. Porcentaje
            self.set_xy(x_curr, y_curr)
            self.rect(x_curr, y_curr, w[4], h_cell_total)
            self.cell(w[4], h_cell_total, porcentaje, 0, align='C')
            
            self.set_xy(15, y_curr + h_cell_total)
            
            contador += 1

        self.ln(10)

        # --- FIRMAS ---
        if self.get_y() > 200: self.add_page()
            
        y_sig = self.get_y() + 15
        self.set_xy(15, y_sig)
        
        # Títulos
        self.set_font('helvetica', 'B', 9)
        self.cell(90, 5, 'Documento analizado', align='C')
        self.cell(90, 5, 'por Vo. Bo.', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.ln(20) # Espacio firma
        
        # Líneas
        x_sig_1 = 30
        x_sig_2 = 120
        self.line(x_sig_1, self.get_y(), x_sig_1 + 60, self.get_y())
        self.line(x_sig_2, self.get_y(), x_sig_2 + 60, self.get_y())
        
        self.ln(2)
        
        # Nombres y Cargos
        self.set_font('helvetica', '', 8)
        
        # Izquierda
        y_name = self.get_y()
        self.set_xy(x_sig_1, y_name)
        
        # Nombre (Negrita)
        self.set_font('helvetica', 'B', 8)
        self.multi_cell(60, 4, f"{firmas.get('nombre_presidente', '')}", 0, align='C')
        
        # Cargo (Normal)
        self.set_font('helvetica', '', 8)
        self.set_xy(x_sig_1, self.get_y()) # Continue below name
        self.multi_cell(60, 4, f"{firmas.get('cargo_presidente', 'Presidente de Academia')}", 0, align='C')
        
        # Derecha
        self.set_xy(x_sig_2, y_name) # Same Y as Left Name
        
        # Nombre (Negrita)
        self.set_font('helvetica', 'B', 8)
        self.multi_cell(60, 4, f"{firmas.get('nombre_destinatario', '')}", 0, align='C')
        
        # Cargo (Normal)
        self.set_font('helvetica', '', 8)
        self.set_xy(x_sig_2, self.get_y()) 
        self.multi_cell(60, 4, f"{firmas.get('cargo_destinatario', 'Jefe de División')}", 0, align='C')

        return self.output()
