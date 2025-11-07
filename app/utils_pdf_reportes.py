import pdfkit
from flask import render_template, make_response
import os
import logging

logger = logging.getLogger(__name__)

# Intentar configurar pdfkit apuntando al ejecutable conocido.
# Si wkhtmltopdf no está instalado, no queremos que la importación del
# módulo falle (por ejemplo al ejecutar comandos de flask/migrate).
PDFKIT_CONFIG = None
try:
    wkpath = r'C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe'
    if os.path.exists(wkpath):
        PDFKIT_CONFIG = pdfkit.configuration(wkhtmltopdf=wkpath)
    else:
        # Intentar con variable de entorno si el path por defecto no existe
        wkenv = os.environ.get('WKHTMLTOPDF_PATH')
        if wkenv and os.path.exists(wkenv):
            PDFKIT_CONFIG = pdfkit.configuration(wkhtmltopdf=wkenv)
        else:
            logger.warning('wkhtmltopdf no encontrado en "%s" ni en WKHTMLTOPDF_PATH', wkpath)
except Exception as e:
    # No interrumpir la carga de la app por falta del binario; registrar y
    # dejar PDFKIT_CONFIG en None para manejarlo al momento de generar PDF.
    logger.exception('Error configurando pdfkit: %s', e)


def render_pdf_template(template_name, **context):
    """
    Renderiza una plantilla HTML como PDF y devuelve un response Flask para descarga.
    Si no hay wkhtmltopdf configurado, raise RuntimeError con mensaje claro.
    """
    if PDFKIT_CONFIG is None:
        raise RuntimeError(
            'wkhtmltopdf no está instalado o su ruta no está configurada. '
            'Instala wkhtmltopdf y/o configura la variable de entorno WKHTMLTOPDF_PATH.'
        )

    html = render_template(template_name, **context)
    pdf = pdfkit.from_string(html, False, configuration=PDFKIT_CONFIG)

    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = 'attachment; filename=report.pdf'

    return response
