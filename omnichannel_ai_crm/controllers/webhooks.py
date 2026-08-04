# -*- coding: utf-8 -*-
import hashlib
import hmac
import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class OmnichannelWebhookController(http.Controller):
    """Recibe eventos entrantes de Meta (WhatsApp/Instagram/Messenger) y TikTok.

    Meta usa el mismo patrón de verificación (GET) y payload (POST) para
    WhatsApp Cloud API, Instagram Messaging y Messenger — todos vía la
    Graph API de Facebook con webhooks de la app.
    """

    # ------------------------------------------------------------------
    # Meta: WhatsApp / Instagram / Messenger comparten el mismo esquema
    # ------------------------------------------------------------------
    @http.route(
        "/omnichannel/webhook/meta/<int:channel_id>",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
    )
    def meta_verify(self, channel_id, **params):
        channel = request.env["social.channel"].sudo().browse(channel_id).exists()
        mode = params.get("hub.mode")
        token = params.get("hub.verify_token")
        challenge = params.get("hub.challenge")
        if (
            channel
            and mode == "subscribe"
            and token
            and channel.webhook_verify_token
            and hmac.compare_digest(token, channel.webhook_verify_token)
        ):
            return request.make_response(challenge)
        return request.make_response("Forbidden", status=403)

    @http.route(
        "/omnichannel/webhook/meta/<int:channel_id>",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def meta_receive(self, channel_id, **kwargs):
        channel = request.env["social.channel"].sudo().browse(channel_id).exists()
        if not channel:
            return request.make_response("Not found", status=404)

        try:
            payload = json.loads(request.httprequest.data)
        except ValueError:
            return request.make_response("Bad request", status=400)

        if channel.channel_type == "whatsapp":
            self._process_whatsapp(channel, payload)
        else:
            self._process_meta_messaging(channel, payload)

        return request.make_response("EVENT_RECEIVED")

    def _process_whatsapp(self, channel, payload):
        Conversation = request.env["social.conversation"].sudo()
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                contacts = {
                    c["wa_id"]: c.get("profile", {}).get("name")
                    for c in value.get("contacts", [])
                }
                for message in value.get("messages", []):
                    if message.get("type") != "text":
                        continue
                    wa_id = message.get("from")
                    text = message.get("text", {}).get("body", "")
                    Conversation.process_incoming(
                        channel, wa_id, text, contact_name=contacts.get(wa_id)
                    )

    def _process_meta_messaging(self, channel, payload):
        # Formato compartido por Messenger e Instagram Messaging.
        Conversation = request.env["social.conversation"].sudo()
        for entry in payload.get("entry", []):
            for event in entry.get("messaging", []):
                message = event.get("message") or {}
                text = message.get("text")
                if not text or message.get("is_echo"):
                    continue
                sender_id = event.get("sender", {}).get("id")
                if not sender_id:
                    continue
                Conversation.process_incoming(channel, sender_id, text)

    # ------------------------------------------------------------------
    # TikTok Business Messaging (requiere aprobación de la plataforma)
    # ------------------------------------------------------------------
    @http.route(
        "/omnichannel/webhook/tiktok/<int:channel_id>",
        type="json",
        auth="public",
        csrf=False,
    )
    def tiktok_receive(self, channel_id, **kwargs):
        channel = request.env["social.channel"].sudo().browse(channel_id).exists()
        if not channel:
            return {"status": "not_found"}

        payload = request.get_json_data()
        sender_id = payload.get("sender_id")
        text = payload.get("text")
        if sender_id and text:
            request.env["social.conversation"].sudo().process_incoming(
                channel, sender_id, text
            )
        return {"status": "ok"}
