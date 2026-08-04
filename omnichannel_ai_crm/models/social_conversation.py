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

    sibling_conversation_count = fields.Integer(
        compute="_compute_sibling_conversation_count",
        string="Otros canales",
        help="Conversaciones de otros canales fusionadas con el mismo contacto.",
    )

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

    @api.depends("partner_id")
    def _compute_sibling_conversation_count(self):
        for rec in self:
            rec.sibling_conversation_count = (
                self.search_count(
                    [("partner_id", "=", rec.partner_id.id), ("id", "!=", rec.id)]
                )
                if rec.partner_id
                else 0
            )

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
        """Crea un lead en el CRM la primera vez que alguien escribe.

        Si el contacto ya tiene un lead por haber sido fusionado con otra
        conversación de otro canal, reutiliza ese lead en vez de duplicar.
        """
        self.ensure_one()
        if self.lead_id:
            return self.lead_id

        if self.partner_id:
            sibling = self.search(
                [
                    ("partner_id", "=", self.partner_id.id),
                    ("lead_id", "!=", False),
                    ("id", "!=", self.id),
                ],
                limit=1,
            )
            if sibling:
                self.lead_id = sibling.lead_id
                return self.lead_id

        lead = self.env["crm.lead"].create(
            {
                "name": _("Conversación %s") % self.name,
                "contact_name": self.contact_name,
                "partner_id": self.partner_id.id if self.partner_id else False,
                "type": "lead",
                "description": _("Lead generado automáticamente desde %s.")
                % self.channel_id.name,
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

    # ------------------------------------------------------------------
    # Fusión: mismo contacto hablando por distintos canales
    # ------------------------------------------------------------------
    def action_open_merge_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Fusionar conversaciones"),
            "res_model": "social.conversation.merge.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_conversation_id": self.id},
        }

    def _context_conversations(self):
        """Esta conversación más todas las que comparten el mismo contacto
        (fusionadas desde otros canales). Usado para dar contexto a la IA."""
        self.ensure_one()
        if not self.partner_id:
            return self
        return self.search([("partner_id", "=", self.partner_id.id)])

    def action_view_siblings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Otros canales del mismo contacto"),
            "res_model": "social.conversation",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.partner_id.id), ("id", "!=", self.id)],
        }

    def _merge_with(self, other):
        """Une esta conversación con otra que es, en realidad, el mismo
        contacto escribiendo por otro canal (p. ej. WhatsApp e Instagram).

        Unifica el res.partner y el crm.lead entre ambas; cada canal
        conserva su propio hilo de mensajes para poder seguir enviando y
        recibiendo por separado (el envío siempre depende del canal +
        external_user_id específico).
        """
        self.ensure_one()
        other.ensure_one()
        if self == other:
            return

        partner = self.partner_id or other.partner_id
        if not partner:
            partner = self.env["res.partner"].create(
                {"name": self.contact_name or other.contact_name or self.name}
            )

        lead = self.lead_id or other.lead_id
        losing_lead = (self.lead_id | other.lead_id) - lead
        if losing_lead:
            losing_lead.message_post(
                body=_(
                    "Fusionado con el Lead/Oportunidad %s (mismo cliente detectado "
                    "por otro canal)."
                )
                % lead.name
            )
            losing_lead.active = False
            if lead:
                lead.message_post(
                    body=_("Se fusionó con el Lead/Oportunidad %s.") % losing_lead.name
                )

        (self | other).write(
            {"partner_id": partner.id, "lead_id": lead.id if lead else False}
        )

        self.message_post(
            body=_("Conversación fusionada con «%s» (%s).")
            % (other.name, other.channel_id.name)
        )
        other.message_post(
            body=_("Conversación fusionada con «%s» (%s).")
            % (self.name, self.channel_id.name)
        )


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
