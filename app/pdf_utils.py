from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from flask import send_file
import io
from app.models import CashSession, User

def generar_pdf_cierre_caja(session_id):
    session = CashSession.query.get(session_id)
    cajero = User.query.get(session.user_id)
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Función para formato guaraníes
    def formato_guaranies(valor):
        try:
            return "₲ {:,.0f}".format(float(valor)).replace(",", ".")
        except:
            return str(valor)

    # Encabezado
    c.setFont("Helvetica-Bold", 18)
    c.setFillColorRGB(0.15, 0.35, 0.15)
    c.drawCentredString(width/2, height-40, "REPORTE DE CIERRE Y ARQUEO DE CAJA")
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica", 12)
    c.drawString(30, height-80, f"Fecha: {session.closing_time.strftime('%d/%m/%Y %H:%M') if session.closing_time else '-'}")
    c.drawString(30, height-100, f"Cajero: {cajero.first_name} {cajero.last_name}")

    # Datos de caja con fondo y bordes
    c.setFont("Helvetica-Bold", 14)
    c.setFillColorRGB(0.9, 0.9, 0.9)
    c.rect(25, height-240, width-50, 110, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)
    c.drawString(30, height-140, "Resumen de Caja:")
    c.setFont("Helvetica", 12)
    c.drawString(50, height-160, f"Monto inicial: {formato_guaranies(session.opening_amount)}")
    c.drawString(50, height-180, f"Total esperado según sistema: {formato_guaranies(session.expected_amount)}")
    c.drawString(50, height-200, f"Total físico en caja: {formato_guaranies(session.closing_amount)}")
    c.drawString(50, height-220, f"Diferencia: {formato_guaranies(session.difference)}")

    # Pie de página
    c.setFont("Helvetica-Oblique", 10)
    c.setFillColorRGB(0.15, 0.35, 0.15)
    c.drawCentredString(width/2, 30, "Ferretería - Sistema de Gestión de Caja")

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer
import pdfkit

def render_pdf_from_template(html):
    options = {
        'enable-local-file-access': '',
        'encoding': "UTF-8",
        'page-size': 'A4',
        'margin-top': '10mm',
        'margin-bottom': '10mm',
        'margin-left': '10mm',
        'margin-right': '10mm',
    }
    return pdfkit.from_string(html, False, options=options)
