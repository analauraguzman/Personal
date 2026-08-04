# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class SocialConversation(models.Model):
    """Hilo de conversación con un contacto en un canal social.

    Se identifica por (canal, external_user_id). Cada conversación puede
    generar/vincular un lead del CRM y un contacto (res.partner).
    """

    _name = "social.conversation"
    _description = "Conversación social"
    _inherit = ["mail.thread"]
    _order = "last_message_date desc"

    name = fields.Char(compute="_compute_name", store=True)
    channel_id = fields.Many2one("social.channel", required=True, ondelete="cascade")
    channel_type = fields.Selection(related="channel_id.channel_type", store=True)
    external_user_id = fields.Char(
        required=True,
        index=True,
        help="Identificador del usuario en la plataforma (wa_id, PSID, IGSID...).",
    )
    contact_name = fields.Char(string="Nombre del contacto")
    partner_id = fields.Many2one("res.partner", string="Contacto")
    lead_id = fields.Many2one("crm.lead", string="Lead / Oportunidad")
    state = fields.Selection(
        [
            ("bot", "Atendida por IA"),
            ("human", "Requiere agente"),
            ("closed", "Cerrada"),
        ],
        default="bot",
        tracking=True,
    )
    message_ids = fields.One2many("social.message", "conversation_id")
    last_message_date = fields.Datetime(default=fields.Datetime.now)

    _sql_constraints = [
        (
            "channel_user_uniq",
            "unique(channel_id, external_user_id)",
            "Ya existe una conversación para este usuario en este canal.",
        )
    ]

    @api.depends("contact_name", "external_user_id", "channel_id.name")
    def _compute_name(self):
        for rec in self:
            who = rec.contact_name or rec.external_user_id
            rec.name = f"{who} ({rec.channel_id.name})"

    # ------------------------------------------------------------------
    # Entrada de mensajes (llamado desde el controlador de webhooks)
    # ------------------------------------------------------------------
    @api.model
    def process_incoming(self, channel, external_user_id, text, contact_name=None):
        """Registra un mensaje entrante, asegura lead en CRM y dispara la IA."""
        conversation = self.search(
            [
                ("channel_id", "=", channel.id),
                ("external_user_id", "=", external_user_id),
            ],
            limit=1,
        )
        if not conversation:
            conversation = self.create(
                {
                    "channel_id": channel.id,
                    "external_user_id": external_user_id,
                    "contact_name": contact_name,
                }
            )
        elif contact_name and not conversation.contact_name:
            conversation.contact_name = contact_name

        conversation._append_message("in", text)
        conversation._ensure_lead()
        conversation._maybe_reply_with_ai(text)
        return conversation

    def _append_message(self, direction, text, is_ai=False):
        self.ensure_one()
        self.env["social.message"].create(
            {
                "conversation_id": self.id,
                "direction": direction,
                "body": text,
                "is_ai": is_ai,
            }
        )
        self.last_message_date = fields.Datetime.now()

    def _ensure_lead(self):
        """Crea un lead en el CRM la primera vez que alguien escribe."""
        self.ensure_one()
        if self.lead_id:
            return self.lead_id
        lead = self.env["crm.lead"].create(
            {
                "name": _("Conversación %s") % self.name,
                "contact_name": self.contact_name,
                "type": "lead",
                "description": _("Lead generado automáticamente desde %s.")
                % self.channel_id.name,
                "social_conversation_id": self.id,
            }
        )
        self.lead_id = lead
        return lead

    # ------------------------------------------------------------------
    # IA
    # ------------------------------------------------------------------
    def _maybe_reply_with_ai(self, incoming_text):
        self.ensure_one()
        channel = self.channel_id
        if not channel.ai_enabled or self.state != "bot":
            return

        # Escalamiento a humano por palabra clave
        keywords = [
            k.strip().lower()
            for k in (channel.ai_handoff_keywords or "").split(",")
            if k.strip()
        ]
        if any(k in incoming_text.lower() for k in keywords):
            self.state = "human"
            self.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=_("Cliente pidió hablar con un agente"),
                user_id=self.env.user.id,
            )
            return

        reply = self.env["omnichannel.ai.service"].generate_reply(self)
        if not reply:
            return
        sent = channel.send_message(self.external_user_id, reply)
        if sent is not False:
            self._append_message("out", reply, is_ai=True)

    def action_send_manual(self, text):
        """Envío manual desde Odoo por un agente humano."""
        self.ensure_one()
        sent = self.channel_id.send_message(self.external_user_id, text)
        if sent is not False:
            self._append_message("out", text)
        return bool(sent)


class SocialMessage(models.Model):
    _name = "social.message"
    _description = "Mensaje social"
    _order = "create_date"

    conversation_id = fields.Many2one(
        "social.conversation", required=True, ondelete="cascade"
    )
    direction = fields.Selection(
        [("in", "Entrante"), ("out", "Saliente")], required=True
    )
    body = fields.Text(required=True)
    is_ai = fields.Boolean(string="Generado por IA")
