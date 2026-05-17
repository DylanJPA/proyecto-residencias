# services/external_extractor.py

import pdfplumber
import io

# La lógica que antes estaba en app.py ahora vive aquí, en su propio módulo.
def process_external_pdf(file):
    try:
        text = ""
        with pdfplumber.open(io.BytesIO(file.read())) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"

        lines = text.split('\n')
        extracted_name = "Palabra clave 'Nombre:' no encontrada en el PDF."
        raw_name = ""
        
        for i, line in enumerate(lines):
            if "nombre" in line.lower():
                parts = line.split(':', 1)
                value_on_same_line = ""
                if len(parts) > 1:
                    value_on_same_line = parts[1].strip()

                if value_on_same_line.isdigit():
                    if i + 1 < len(lines):
                        raw_name = lines[i + 1].strip()
                else:
                    if value_on_same_line:
                        raw_name = value_on_same_line
                    elif i + 1 < len(lines):
                        raw_name = lines[i + 1].strip()
                
                final_name_parts = []
                for word in raw_name.split():
                    if word.isdigit():
                        break
                    final_name_parts.append(word)
                
                extracted_name = " ".join(final_name_parts)
                return {'extracted_name': extracted_name} # Devolvemos un diccionario con el resultado
        
        return {'extracted_name': extracted_name}

    except Exception as e:
        print(f"Ocurrió un error: {e}")
        return {'error': 'No se pudo procesar el archivo PDF.'}