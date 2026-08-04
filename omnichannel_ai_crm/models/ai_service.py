# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

try:
    import anthropic
except ImportError:  # pragma: no cover
    anthropic = None

DEFAULT_MODEL = "claude-opus-5"
HISTORY_LIMIT = 20


class OmnichannelAiService(models.AbstractModel):
    """Genera respuestas de IA para las conversaciones de social.conversation.

    Usa la API de Claude (Anthropic). La clave se configura en Ajustes >
    Omnicanal IA (ir.config_parameter: omnichannel_ai_crm.anthropic_api_key).
    """

    _name = "omnichannel.ai.service"
    _description = "Servicio de IA para conversaciones omnicanal"

    def _get_api_key(self):
        return (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("omnichannel_ai_crm.anthropic_api_key")
        )

    def _get_model(self):
        return (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("omnichannel_ai_crm.anthropic_model", DEFAULT_MODEL)
        )

    def generate_reply(self, conversation):
        """Devuelve el texto de respuesta de la IA para una social.conversation, o None."""
        if anthropic is None:
            _logger.error(
                "El paquete 'anthropic' no está instalado. Ejecuta: pip install anthropic"
            )
            return None

        api_key = self._get_api_key()
        if not api_key:
            _logger.warning(
                "No hay API key de Anthropic configurada; la IA no puede responder."
            )
            return None

        history = self._build_history(conversation)
        client = anthropic.Anthropic(api_key=api_key)
        try:
            response = client.messages.create(
                model=self._get_model(),
                max_tokens=1024,
                system=conversation.channel_id.ai_system_prompt or "",
                messages=history,
            )
        except Exception:  # noqa: BLE001 - queremos degradar sin romper el flujo
            _logger.exception("Error llamando a la API de Claude")
            return None

        if response.stop_reason == "refusal":
            _logger.warning("La IA rechazó responder este mensaje (política de seguridad).")
            return None

        text_parts = [b.text for b in response.content if b.type == "text"]
        return "\n".join(text_parts).strip() or None

    def _build_history(self, conversation):
        """Arma el historial para la IA. Si la conversación fue fusionada con
        otras del mismo contacto (otro canal), combina los mensajes de todas
        para que la IA tenga memoria de lo hablado en cualquier canal."""
        conversations = conversation._context_conversations()
        multi_channel = len(conversations) > 1

        messages = self.env["social.message"].search(
            [("conversation_id", "in", conversations.ids)],
            order="create_date desc",
            limit=HISTORY_LIMIT,
        )
        messages = messages.sorted("create_date")

        history = []
        for msg in messages:
            role = "assistant" if msg.direction == "out" else "user"
            body = msg.body
            if multi_channel and role == "user":
                body = f"[{msg.conversation_id.channel_id.name}] {body}"
            history.append({"role": role, "content": body})
        return history
