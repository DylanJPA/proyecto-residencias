from fpdf import FPDF
from datetime import datetime

class DictamenPDF(FPDF):
    def __init__(self):
        super().__init__('P', 'mm', 'A4')
        self.set_auto_page_break(auto=True, margin=45)
        self.set_margins(15, 20, 15)

    def header(self):
        # --- LOGOS ---
        self.set_draw_color(200, 200, 200)
        self.rect(15, 10, 50, 20) 
        self.set_xy(15, 15)
        self.set_font('helvetica', 'I', 8)
        self.cell(50, 10, '[AQUÍ IRÁ LOGO SEP]', align='C', border=0)

        self.set_xy(110, 18)
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(150, 150, 150)
        self.cell(85, 5, 'TECNOLÓGICO NACIONAL DE MÉXICO', align='R', border=0)
        
        self.set_draw_color(0, 0, 0)
        self.set_text_color(0, 0, 0)
        self.ln(20)

        # --- TÍTULOS (ANEXO VII) ---
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(80, 80, 80)
        self.cell(0, 5, 'ANEXO VII. DICTAMEN TÉCNICO DE CONVALIDACIÓN DE ESTUDIOS', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 12)
        self.set_text_color(0, 0, 0)
        self.cell(0, 6, 'Instituto Tecnológico de Estudios Superiores de Coacalco', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', 'B', 10)
        self.set_text_color(80, 80, 80)
        self.cell(0, 5, 'Dictamen Técnico de Convalidación de Estudios', align='C', new_x="LMARGIN", new_y="NEXT")
        self.ln(8)

    def footer(self):
        self.set_y(-25) 
        self.set_font('helvetica', '', 7)
        self.set_text_color(0)
        self.cell(0, 4, 'c.c.p. Departamento de Servicios Escolares o su equivalente en los Institutos Tecnológicos Descentralizados.', align='L', new_x="LMARGIN", new_y="NEXT")
        
        # Paginación
        self.set_y(-15)
        self.set_font('helvetica', 'I', 7)
        self.set_text_color(128)
        self.cell(0, 10, f'Pág {self.page_no()}/{{nb}}', align='R')

    def generar_documento(self, datos_generales, lista_materias, firmas):
        self.add_page()
        
        # --- FECHA ---
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        hoy = datetime.now()
        fecha_esp = f"{hoy.day} de {meses[hoy.month-1]} de {hoy.year}"
        
        self.set_font('helvetica', '', 9)
        self.cell(0, 5, f'Fecha: {fecha_esp}', align='R', new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

        # --- DATOS DEL ESTUDIANTE ---
        self.set_font('helvetica', '', 9)
        self.write(5, 'Nombre del estudiante: ')
        self.set_font('helvetica', 'B', 9)
        self.write(5, str(datos_generales.get('nombre_alumno', '')))
        self.ln(8)

        # --- TABLA COMPARATIVA (DE / A) ---
        w_col = 90
        h_row = 5
        
        self.set_font('helvetica', 'B', 8)
        self.cell(w_col, h_row, 'De:', 1, align='C')
        self.cell(w_col, h_row, 'A:', 1, align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', '', 7)
        self.cell(w_col, h_row, f"Nombre del Plan: {datos_generales.get('carrera_origen', '')}", 1)
        self.cell(w_col, h_row, f"Nombre y clave del Plan: {datos_generales.get('carrera_destino', '')}", 1, new_x="LMARGIN", new_y="NEXT")
        
        self.cell(w_col, h_row, f"Clave del plan: {datos_generales.get('plan_origen', '')}", 1)
        self.cell(w_col, h_row, f"Clave del plan: {datos_generales.get('plan_destino', '')}", 1, new_x="LMARGIN", new_y="NEXT")
        
        inst_origen = str(datos_generales.get('institucion_origen', ''))
        if len(inst_origen) > 60: inst_origen = inst_origen[:57] + "..."
        
        self.cell(w_col, h_row, f"Institución: {inst_origen}", 1)
        self.cell(w_col, h_row, "Institución receptora: Tecnológico de Estudios Superiores de Coacalco", 1, new_x="LMARGIN", new_y="NEXT")
        
        self.ln(5)

        # --- TABLA DE MATERIAS (FILTRADA) ---
        # Columnas: No | Asig Cursada | Calif | Asig Convalidación | Créditos
        w = [10, 65, 20, 65, 20] # Suma 180
        h = 7
        
        self.set_font('helvetica', 'B', 7)
        self.set_fill_color(240, 240, 240)
        
        self.cell(w[0], h, 'No.', 1, align='C', fill=True)
        self.cell(w[1], h, 'Asignaturas cursadas', 1, align='C', fill=True)
        self.cell(w[2], h, 'Calificación', 1, align='C', fill=True)
        self.cell(w[3], h, 'Asignatura convalidación', 1, align='C', fill=True)
        self.cell(w[4], h, 'Créditos', 1, align='C', fill=True, new_x="LMARGIN", new_y="NEXT")
        
        self.set_font('helvetica', '', 7)
        
        total_creditos = 0
        contador = 1
        
        for materia in lista_materias:
            # En app.py ya filtraremos para mandar SOLO las aceptadas, pero por seguridad:
            creditos = 0
            try:
                creditos = int(float(materia.get('creditos', 0)))
            except:
                creditos = 0
            
            total_creditos += creditos

            nombre_origen = str(materia.get('nombre_origen') or '')[:40]
            nombre_destino = str(materia.get('nombre_destino') or '')[:40]
            calif = str(materia.get('calificacion_origen') or '')

            self.cell(w[0], h, str(contador), 1, align='C')
            self.cell(w[1], h, nombre_origen, 1)
            self.cell(w[2], h, calif, 1, align='C')
            self.cell(w[3], h, nombre_destino, 1)
            self.cell(w[4], h, str(creditos), 1, align='C', new_x="LMARGIN", new_y="NEXT")
            
            contador += 1

        # --- FILA DE TOTALES ---
        self.set_font('helvetica', 'B', 7)
        self.cell(w[0] + w[1] + w[2] + w[3], h, 'Total de créditos convalidados:', 1, align='R')
        self.cell(w[4], h, str(total_creditos), 1, align='C', new_x="LMARGIN", new_y="NEXT")

        self.ln(2)
        # Nota legal específica del Anexo 7
        self.set_font('helvetica', '', 7)
        self.multi_cell(0, 4, 'Nota: Este documento solo contiene las asignaturas aceptadas en la convalidación. En el caso que para convalidar una asignatura, se consideren dos o más asignaturas de procedencia, se asignará como calificación el promedio de las mismas.')
        
        self.ln(15)

        # --- FIRMAS (SOLO JEFE DE DIVISIÓN) ---
        if self.get_y() > 230:
            self.add_page()
            
        self.set_font('helvetica', 'B', 9)
        self.cell(0, 5, 'Documento autorizado por', align='C', new_x="LMARGIN", new_y="NEXT")
        
        self.ln(20) # Espacio para firma
        
        # Línea centrada
        x_center = (210 - 80) / 2 # A4 width es 210, linea de 80
        self.set_x(x_center)
        self.cell(80, 0, '', 'T')
        
        self.ln(1)
        # Nombre
        self.cell(0, 4, str(firmas.get('nombre_destinatario') or 'PENDIENTE'), align='C', new_x="LMARGIN", new_y="NEXT")
        
        # Cargo Dinámico
        self.set_font('helvetica', '', 8)
        cargo = str(firmas.get('cargo_destinatario') or 'Jefe de División')
        self.cell(0, 4, cargo, align='C', new_x="LMARGIN", new_y="NEXT")

        return self.output()