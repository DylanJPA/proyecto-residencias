# services/internal_extractor.py

import pdfplumber
import io
import re # Importamos la librería de expresiones regulares para búsquedas más flexibles


def process_internal_pdf(file):
    try:
        data = {
            "alumno": "",
            "carrera": "",
            "institucion": "",
            "materias": []
        }
        status = {
            "alumno": False,
            "carrera": False,
            "institucion": False,
            "materias": False
        }

        with pdfplumber.open(io.BytesIO(file.read())) as pdf:
            page1_text = pdf.pages[0].extract_text()
            
            if "tesco" in page1_text.lower():
                data["institucion"] = "Tecnológico de Estudios Superiores de Coacalco"
                status["institucion"] = True

            for line in page1_text.split('\n'):
                if re.search(r'ALUMNO:\s*(.*)', line) and not status["alumno"]:
                    alumno_bruto = re.search(r'ALUMNO:\s*(.*)', line).group(1).strip()
                    data["alumno"] = alumno_bruto.split("HOJA")[0].strip()
                    status["alumno"] = True

                # === CAMBIO 1: REGLA MÁS PRECISA PARA LA CARRERA ===
                elif re.search(r'CARRERA:\s*([A-Z\s]+)', line) and not status["carrera"]:
                    # Esta regla solo captura letras mayúsculas y espacios, ignorando el "0"
                    data["carrera"] = re.search(r'CARRERA:\s*([A-Z\s]+)', line).group(1).strip()
                    status["carrera"] = True
            
            all_subjects = []
            for page in pdf.pages:
                tables = page.extract_tables()
                if tables:
                    for table in tables:
                        for row in table:
                            # === CAMBIO 2: FILTRO MÁS ESTRICTO PARA LAS MATERIAS ===
                            # Ahora verificamos que la calificación (row[3]) sea un número.
                            if len(row) >= 8 and row[0] and row[3] and row[3].isdigit():
                                subject = {
                                    "clave": row[0].replace('\n', '') if row[0] else "",
                                    "nombre": row[2].replace('\n', ' ') if row[2] else "",
                                    "calif": row[3] if row[3] else ""
                                }
                                all_subjects.append(subject)
            
            if all_subjects:
                data["materias"] = all_subjects
                status["materias"] = True

        return {"status": status, "data": data}

    except Exception as e:
        print(f"Error en internal_extractor: {e}")
        return {"error": "Ocurrió un error al procesar el PDF interno."}