# -*- coding: utf-8 -*-
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    social_conversation_ids = fields.One2many(
        "social.conversation",
        "lead_id",
        string="Conversaciones",
        help="Un lead puede tener varias conversaciones si el mismo contacto "
        "escribió por distintos canales y se fusionaron.",
    )
    social_conversation_count = fields.Integer(
        compute="_compute_social_conversation_count"
    )
    social_channel_summary = fields.Char(
        string="Canales de origen", compute="_compute_social_channel_summary"
    )

    @api.depends("social_conversation_ids")
    def _compute_social_conversation_count(self):
        for lead in self:
            lead.social_conversation_count = len(lead.social_conversation_ids)

    @api.depends("social_conversation_ids.channel_id.name")
    def _compute_social_channel_summary(self):
        for lead in self:
            names = lead.social_conversation_ids.channel_id.mapped("name")
            lead.social_channel_summary = ", ".join(sorted(set(names))) or False

    def action_view_social_conversations(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Conversaciones",
            "res_model": "social.conversation",
            "view_mode": "list,form",
            "domain": [("lead_id", "=", self.id)],
        }
