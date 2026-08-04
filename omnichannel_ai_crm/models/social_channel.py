# -*- coding: utf-8 -*-
import logging
import secrets

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

META_GRAPH_URL = "https://graph.facebook.com/v21.0"


class SocialChannel(models.Model):
    """Un conector por canal de mensajería (WhatsApp, Instagram, Messenger, TikTok).

    Guarda las credenciales y sabe enviar mensajes salientes por su canal.
    Los mensajes entrantes llegan por webhook (ver controllers/webhooks.py).
    """

    _name = "social.channel"
    _description = "Canal de mensajería social"

    name = fields.Char(required=True)
    channel_type = fields.Selection(
        [
            ("whatsapp", "WhatsApp (Cloud API)"),
            ("instagram", "Instagram Messaging"),
            ("messenger", "Facebook Messenger"),
            ("tiktok", "TikTok Business"),
        ],
        required=True,
        string="Tipo de canal",
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, required=True
    )

    # Credenciales Meta (WhatsApp / Instagram / Messenger)
    access_token = fields.Char(
        string="Access token",
        help="Token de acceso permanente de la app de Meta (o token de TikTok Business).",
        groups="omnichannel_ai_crm.group_omnichannel_manager",
    )
    phone_number_id = fields.Char(
        string="Phone Number ID (WhatsApp)",
        help="ID del número de teléfono en WhatsApp Business Cloud API.",
    )
    page_id = fields.Char(
        string="Page ID / IG Business ID",
        help="ID de la página de Facebook o de la cuenta de Instagram Business.",
    )
    webhook_verify_token = fields.Char(
        string="Verify token del webhook",
        default=lambda self: secrets.token_urlsafe(24),
        help="Token que se configura en la app de Meta para verificar el webhook.",
    )

    # IA
    ai_enabled = fields.Boolean(
        string="Responder con IA",
        default=True,
        help="Si está activo, la IA responde automáticamente los mensajes entrantes.",
    )
    ai_system_prompt = fields.Text(
        string="Instrucciones de la IA",
        default=(
            "Eres un asistente de ventas amable y conciso. Respondes en el idioma "
            "del cliente, resuelves dudas sobre productos y, cuando detectas interés "
            "de compra, pides nombre y correo para dar seguimiento."
        ),
    )
    ai_handoff_keywords = fields.Char(
        string="Palabras de escalamiento",
        default="humano,agente,asesor",
        help="Si el cliente escribe alguna de estas palabras, la IA deja de responder "
        "y la conversación queda pendiente para un agente humano.",
    )

    conversation_count = fields.Integer(compute="_compute_conversation_count")

    def _compute_conversation_count(self):
        counts = dict(
            self.env["social.conversation"]._read_group(
                [("channel_id", "in", self.ids)], ["channel_id"], ["__count"]
            )
        )
        for rec in self:
            rec.conversation_count = counts.get(rec, 0)

    def action_view_conversations(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Conversaciones"),
            "res_model": "social.conversation",
            "view_mode": "list,form",
            "domain": [("channel_id", "=", self.id)],
        }

    # ------------------------------------------------------------------
    # Envío saliente
    # ------------------------------------------------------------------
    def send_message(self, recipient_id, text):
        """Envía un mensaje de texto al destinatario según el tipo de canal."""
        self.ensure_one()
        if self.channel_type == "whatsapp":
            return self._send_whatsapp(recipient_id, text)
        if self.channel_type in ("instagram", "messenger"):
            return self._send_meta_messaging(recipient_id, text)
        if self.channel_type == "tiktok":
            return self._send_tiktok(recipient_id, text)
        raise UserError(_("Tipo de canal no soportado: %s") % self.channel_type)

    def _meta_headers(self):
        return {"Authorization": f"Bearer {self.sudo().access_token}"}

    def _send_whatsapp(self, wa_id, text):
        url = f"{META_GRAPH_URL}/{self.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": wa_id,
            "type": "text",
            "text": {"body": text},
        }
        return self._post(url, payload)

    def _send_meta_messaging(self, psid, text):
        # Messenger e Instagram usan el mismo endpoint de la Send API.
        url = f"{META_GRAPH_URL}/{self.page_id}/messages"
        payload = {
            "recipient": {"id": psid},
            "message": {"text": text},
            "messaging_type": "RESPONSE",
        }
        return self._post(url, payload)

    def _send_tiktok(self, recipient_id, text):
        # La mensajería directa vía API de TikTok solo está disponible para
        # cuentas Business aprobadas en el programa de TikTok Business Messaging.
        _logger.warning(
            "Envío TikTok no implementado (requiere acceso aprobado a "
            "TikTok Business Messaging API). Mensaje para %s: %s",
            recipient_id,
            text,
        )
        return False

    def _post(self, url, payload):
        try:
            response = requests.post(
                url, json=payload, headers=self._meta_headers(), timeout=15
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            _logger.exception("Error enviando mensaje por %s", self.channel_type)
            return False
