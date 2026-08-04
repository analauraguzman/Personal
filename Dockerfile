# Imagen de Odoo con la librería 'anthropic' instalada, requerida por
# omnichannel_ai_crm para llamar a la API de Claude.
FROM odoo:18.0
USER root
RUN pip3 install --no-cache-dir anthropic
USER odoo
