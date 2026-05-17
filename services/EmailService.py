import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import random
import string
import logging

class EmailService:
        def __init__(self, smtp_server='smtp.gmail.com', smtp_port=587, sender_email='TU_CORREO_AQUI@gmail.com', sender_password='TU_CONTRASEÑA_AQUI'):        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.sender_password = sender_password # Nota: Debería ser App Password si 2FA está activo

    def generar_codigo(self, length=6):
        """Genera un código numérico aleatorio de 6 dígitos."""
        return ''.join(random.choices(string.digits, k=length))

    def enviar_correo(self, destinatario, asunto, mensaje_html):
        """Envía un correo electrónico usando SMTP."""
        try:
            # Crear el mensaje
            msg = MIMEMultipart()
            msg['From'] = self.sender_email
            msg['To'] = destinatario
            msg['Subject'] = asunto

            msg.attach(MIMEText(mensaje_html, 'html'))

            # Conectar al servidor SMTP
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()  # Encriptación TLS
            server.login(self.sender_email, self.sender_password)
            
            # Enviar
            text = msg.as_string()
            server.sendmail(self.sender_email, destinatario, text)
            
            server.quit()
            logging.info(f"Correo enviado a {destinatario}")
            return True, "Correo enviado exitosamente"
        except Exception as e:
            logging.error(f"Error enviando correo: {e}")
            return False, str(e)
