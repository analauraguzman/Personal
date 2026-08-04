# -*- coding: utf-8 -*-
from odoo import fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    social_conversation_id = fields.Many2one(
        "social.conversation",
        string="Conversación origen",
        help="Conversación de WhatsApp/Instagram/Messenger/TikTok que originó este lead.",
    )
    social_channel_type = fields.Selection(
        related="social_conversation_id.channel_type",
        string="Canal de origen",
        store=True,
    )
