
import os
from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from PIL import Image
import io

def procesar_firma_transparente(img_path):
    """
    Carga la imagen, convierte el fondo blanco a transparente y retorna un objeto ImageReader.
    """
    try:
        img = Image.open(img_path).convert("RGBA")
        datas = img.getdata()
        
        new_data = []
        for item in datas:
            # Tolerancia para el blanco (0-255). Si R,G,B > 200 -> Transparente
            if item[0] > 200 and item[1] > 200 and item[2] > 200:
                new_data.append((255, 255, 255, 0))
            else:
                new_data.append(item)
        
        img.putdata(new_data)
        return ImageReader(img)
    except Exception as e:
        print(f"Error procesando transparencia: {e}")
        return img_path # Fallback a ruta original

def estampar_firma(pdf_input_path, firma_img_path, pdf_output_path, manual_coords=None, page_index=None, return_single_page=False):
    """
    Estampa la firma.
    Args:
        manual_coords (dict): Coordenadas y modo (pct o pts).
        page_index (int): Índice de página.
        return_single_page (bool): Si True, guarda solo la página firmada en el PDF de salida.
    """

    try:
        if not os.path.exists(pdf_input_path): return False, "PDF no existe."
        if not os.path.exists(firma_img_path): return False, "Firma no existe."

        reader = PdfReader(pdf_input_path)
        total_pages = len(reader.pages)
        
        target_page_idx = total_pages - 1
        if page_index is not None and 0 <= page_index < total_pages:
            target_page_idx = page_index
            
        target_page = reader.pages[target_page_idx]
        
        # Default Config (Ajustado más pequeño)
        sig_x, sig_y = 100, 50
        sig_w, sig_h = 100, 50 
        
        found = False

        # Usamos dimensiones reales de la página destino para cálculos
        page_w = float(target_page.mediabox.width)
        page_h = float(target_page.mediabox.height)

        # --- CASO 1: COORDENADAS MANUALES ---
        if manual_coords:
            if manual_coords.get('is_percent'):
                # Modo Porcentaje (Resolución independiente)
                x_pct = float(manual_coords.get('x_pct', 0))
                y_pct = float(manual_coords.get('y_pct', 0))
                w_pct = float(manual_coords.get('width_pct', 0.2)) # Fallback size
                h_pct = float(manual_coords.get('height_pct', 0.1))

                sig_x = page_w * x_pct
                # Invertir eje Y: 0% es Arriba en frontend, Abajo en PDF.
                # coordinate = Height * (1 - y_pct) -> Esto pone 0 en 100% height (Top)
                # Frontend Y=0 (Top) -> Back Y=H (Top).
                # Frontend Y=1 (Bottom) -> Back Y=0 (Bottom).
                # Correcto: sig_y = page_h * (1.0 - y_pct)
                sig_y = page_h * (1.0 - y_pct)

                # Tamano relativo
                sig_w = page_w * w_pct
                sig_h = page_h * h_pct
                
                print(f"Usando coordenadas PCT: {x_pct:.2f}, {y_pct:.2f} -> {sig_x:.1f}, {sig_y:.1f}")
            else:
                # Modo Puntos (Legacy / Fallback)
                sig_x = float(manual_coords.get('x', sig_x))
                sig_y = float(manual_coords.get('y', sig_y))
                sig_w = float(manual_coords.get('width', sig_w))
                sig_h = float(manual_coords.get('height', sig_h))
            
            found = True

        # --- CASO 2: AUTO-DETECT (Smart Placement) ---
        else:
            def visitor_body(text, cm, tm, fontDict, fontSize):
                nonlocal sig_x, sig_y, found
                if found: return
                
                txt = text.strip()
                
                # Regla 1: "Documento analizado" -> Firma ABAJO
                if "Documento analizado" in txt or "Documento Analizado" in txt:
                     if len(tm) == 6:
                        # tm[4]=x, tm[5]=y. El texto está en Y.
                        # Queremos firmar DEBAJO en X centrado.
                        # Asumimos que la firma tiene 100 de ancho.
                        # Centramos respecto al texto si es posible, o usamos identacion fija.
                        sig_x = tm[4] + 10 
                        sig_y = tm[5] - 60 # 60pts abajo
                        found = True
                        return

                # Regla 2: Cargos (Presidente, Jefe) -> Firma ARRIBA (Fallback)
                keywords_cargo = ["Presidente de la Academia", "Jefe de la División", "Jefe de Departamento", "Vo. Bo."]
                if any(k in txt for k in keywords_cargo):
                    if len(tm) == 6:
                        # Queremos firmar ARRIBA.
                        sig_x = tm[4] - 5
                        sig_y = tm[5] + 20 
                        found = True
                        return

            try:
                target_page.extract_text(visitor_text=visitor_body)
            except Exception as e:
                print(f"Error auto-detect: {e}")

        packet = io.BytesIO()
        
        c = canvas.Canvas(packet, pagesize=(page_w, page_h))
        
        # Procesar imagen para transparencia
        firma_obj = procesar_firma_transparente(firma_img_path)
        
        # Dibujar imagen
        c.drawImage(firma_obj, sig_x, sig_y, width=sig_w, height=sig_h, mask='auto', preserveAspectRatio=True)
        c.save()
        packet.seek(0)
        
        signature_pdf = PdfReader(packet)
        signature_page = signature_pdf.pages[0]

        output = PdfWriter()
        
        if return_single_page:
            # Opción PREVIEW: Solo retornar la página firmada
            # (Esto hace la vista previa más rapida y enfocada)
            page = reader.pages[target_page_idx]
            page.merge_page(signature_page)
            output.add_page(page)
        else:
            # Opción FINAL: Reconstruir todo el documento
            for i in range(total_pages):
                page = reader.pages[i]
                if i == target_page_idx:
                    page.merge_page(signature_page)
                output.add_page(page)

        with open(pdf_output_path, "wb") as f:
            output.write(f)
            
        return True, "Firma estampada."

    except Exception as e:
        print(f"Error estampar_firma: {e}")
        return False, str(e)
