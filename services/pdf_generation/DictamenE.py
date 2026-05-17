from fpdf import FPDF
from datetime import datetime

class DictamenEquivalenciaPDF(FPDF):
    def __init__(self):
        super().__init__('P', 'mm', 'A4')
        self.set_auto_page_break(auto=True, margin=35)
        self.set_margins(15, 20, 15)

    def header(self):
        # --- LOGOS (Estilo AnalisisE) ---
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
        self.ln(15) 

        # --- TÍTULOS (Ajustados al estilo Oficial) ---
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(0, 0, 0) 
        self.cell(0, 5, 'ANEXO XV. DICTAMEN TÉCNICO DE RESOLUCIÓN DE EQUIVALENCIA DE ESTUDIOS', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 12)
        self.cell(0, 6, 'Instituto: TECNOLÓGICO DE ESTUDIOS SUPERIORES DE COACALCO', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 10)
        self.cell(0, 5, 'Dictamen Técnico de Resolución de Equivalencia de Estudios', align='C', new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def footer(self):
        # Sin pie de página (solicitud usuario)
        pass

    def get_num_lines(self, text, width):
        if not text: return 1
        return len(self.multi_cell(width, 5, str(text), split_only=True))

    def generar_documento(self, datos_generales, lista_materias, firmas):
        self.add_page()
        
        # --- FECHA ---
        meses = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
        hoy = datetime.now()
        try:
            fecha_esp = f"Fecha: {hoy.day} de {meses[hoy.month-1]} de {hoy.year}"
        except:
            fecha_esp = f"Fecha: {hoy.day}/{hoy.month}/{hoy.year}"
        
        self.set_font('helvetica', '', 10)
        self.cell(0, 5, fecha_esp, align='R', new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

        # --- NOMBRE ESTUDIANTE ---
        self.set_font('helvetica', '', 10)
        self.write(5, 'Nombre del estudiante: ')
        self.set_font('helvetica', 'B', 10)
        nombre_al = str(datos_generales.get('nombre_alumno', 'ALUMNO'))
        self.write(5, nombre_al)
        self.ln(6) 

        # --- TABLA 1: DATOS PLANES (Compactada) ---
        w_col = 90
        self.set_font('helvetica', 'B', 8)
        self.cell(w_col, 5, 'De:', 1, align='C')
        self.cell(w_col, 5, 'A:', 1, align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', '', 7)
        y_start = self.get_y()
        
        # ROW 1: NOMBRE DEL PLAN
        text_izq_1 = f"Nombre del Plan de Estudios: {datos_generales.get('carrera_origen', '')}"
        text_der_1 = f"Nombre y clave del Plan de Estudios del Tecnológico Nacional de México:\n{datos_generales.get('carrera_destino', '')}"
        
        lines_izq_1 = len(self.multi_cell(w_col, 4, text_izq_1, split_only=True))
        lines_der_1 = len(self.multi_cell(w_col, 4, text_der_1, split_only=True))
        h_row_1 = max(lines_izq_1, lines_der_1) * 4 + 2
        
        self.set_xy(15, y_start)
        self.multi_cell(w_col, 4, text_izq_1, border=0, align='L')
        self.rect(15, y_start, w_col, h_row_1)
        
        self.set_xy(15 + w_col, y_start)
        self.multi_cell(w_col, 4, text_der_1, border=0, align='L')
        self.rect(15 + w_col, y_start, w_col, h_row_1)
        
        # ROW 2: INSTITUCION
        y_curr = y_start + h_row_1
        
        text_izq_2 = f"Institución de procedencia: {datos_generales.get('institucion_origen', '')}"
        text_der_2 = "Institución receptora: Tecnológico de Estudios Superiores de Coacalco"
        
        lines_izq_2 = len(self.multi_cell(w_col, 4, text_izq_2, split_only=True))
        lines_der_2 = len(self.multi_cell(w_col, 4, text_der_2, split_only=True))
        h_row_2 = max(lines_izq_2, lines_der_2) * 4 + 2
        
        self.set_xy(15, y_curr)
        self.multi_cell(w_col, 4, text_izq_2, border=0, align='L')
        self.rect(15, y_curr, w_col, h_row_2)
        
        self.set_xy(15 + w_col, y_curr)
        self.multi_cell(w_col, 4, text_der_2, border=0, align='L')
        self.rect(15 + w_col, y_curr, w_col, h_row_2)
        
        self.set_xy(15, y_curr + h_row_2 + 2)

        # --- TABLA 2: MATERIAS (4 Columnas - Estilo Dictamen Oficial) ---
        # w = [No., Origen, Destino, Clave]
        w = [10, 75, 75, 20] 
        h_line = 5 # Altura linea simple
        h_header = 10 # Altura total header (2 lineas aprox)
        
        self.set_font('helvetica', 'B', 7)
        # self.set_fill_color(240, 240, 240) # Eliminado fondo gris a solicitud visual

        # Header Row
        y_head = self.get_y()
        x_curr = 15
        
        # 1. No.
        self.set_xy(x_curr, y_head)
        self.cell(w[0], h_header, 'No.', 1, align='C') # No necesita wrap
        
        # 2. Origen (MultiCell)
        x_curr += w[0]
        self.set_xy(x_curr, y_head)
        self.multi_cell(w[1], h_line, 'Asignaturas cursadas de otra institución', border=0, align='C')
        self.set_xy(x_curr, y_head)
        self.rect(x_curr, y_head, w[1], h_header) # Borde caja
        
        # 3. Destino (MultiCell)
        x_curr += w[1]
        self.set_xy(x_curr, y_head)
        self.multi_cell(w[2], h_line, 'Asignaturas equiparables con el plan y programa de estudios del Tecnológico Nacional de México', border=0, align='C')
        self.set_xy(x_curr, y_head)
        self.rect(x_curr, y_head, w[2], h_header) # Borde caja
        
        # 4. Clave (MultiCell)
        x_curr += w[2]
        self.set_xy(x_curr, y_head)
        self.multi_cell(w[3], h_line, 'Clave Asignatura', border=0, align='C')
        self.set_xy(x_curr, y_head)
        self.rect(x_curr, y_head, w[3], h_header) # Borde caja
        
        self.set_xy(15, y_head + h_header)

        # Filas
        self.set_font('helvetica', '', 7)
        contador = 1
        
        # Filtrado (Relaxing threshold to 79.9)
        materias_ok = []
        for m in lista_materias:
            try:
                p_clean = str(m.get('porcentaje', '0')).replace('%','').strip()
                val = float(p_clean)
                if val > 79.9: 
                    materias_ok.append(m)
            except: pass
            
        for m in materias_ok:
            nombres_origen = m.get('nombres_origen', [])
            if isinstance(nombres_origen, str): nombres_origen = [nombres_origen]
            txt_origen = "\n".join([str(n) for n in nombres_origen])
            
            txt_destino = str(m.get('nombre_destino', ''))
            txt_clave = str(m.get('clave_destino', ''))
            
            # Altura dinámica
            lines_or = len(self.multi_cell(w[1], 4, txt_origen, split_only=True))
            lines_dest = len(self.multi_cell(w[2], 4, txt_destino, split_only=True))
            n_lines = max(lines_or, lines_dest, 1)
            h_row = n_lines * 4 + 4 # +4 mm padding (2 arriba, 2 abajo)
            
            # Salto de pagina
            if self.get_y() + h_row > 240:
                self.add_page()
                self.set_y(20)
            
            y_curr = self.get_y()
            x_curr = 15
            
            # Calculo de offsets verticales para centrado
            off_or = (h_row - (lines_or * 4)) / 2
            off_dest = (h_row - (lines_dest * 4)) / 2
            
            # 1. No
            self.rect(x_curr, y_curr, w[0], h_row)
            self.set_xy(x_curr, y_curr)
            self.cell(w[0], h_row, str(contador), 0, align='C')
            
            # 2. Origen
            self.rect(x_curr + w[0], y_curr, w[1], h_row)
            self.set_xy(x_curr + w[0], y_curr + off_or)
            self.multi_cell(w[1], 4, txt_origen, 0, align='L')
            
            # 3. Destino
            self.rect(x_curr + w[0] + w[1], y_curr, w[2], h_row)
            self.set_xy(x_curr + w[0] + w[1], y_curr + off_dest)
            self.multi_cell(w[2], 4, txt_destino, 0, align='L')
            
            # 4. Clave
            self.rect(x_curr + w[0] + w[1] + w[2], y_curr, w[3], h_row)
            self.set_xy(x_curr + w[0] + w[1] + w[2], y_curr)
            self.cell(w[3], h_row, txt_clave, 0, align='C')
            
            self.set_xy(15, y_curr + h_row)
            contador += 1
            
        self.ln(5)
        self.cell(0, 5, 'Nota: Este documento solo contiene las asignaturas aceptadas en la resolución de equivalencia.', 0, align='L')
        self.ln(15)

        # --- FIRMA ---
        if self.get_y() + 40 > 250: self.add_page()
            
        self.set_font('helvetica', 'B', 10)
        self.cell(0, 5, 'Documento autorizado por', 0, align='C', new_x="LMARGIN", new_y="NEXT")
        self.ln(20)
        
        x_center = 105
        self.line(x_center - 40, self.get_y(), x_center + 40, self.get_y())
        self.ln(2)
        
        self.set_font('helvetica', '', 9)
        nom_dest = str(firmas.get('nombre_destinatario', ''))
        cargo_dest = str(firmas.get('cargo_destinatario', 'Jefe de División'))
        self.multi_cell(0, 5, f"{nom_dest}\n{cargo_dest}", 0, align='C')

        return self.output()
