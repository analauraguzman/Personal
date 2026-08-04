# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import UserError


class SocialConversationMergeWizard(models.TransientModel):
    """Fusiona dos conversaciones (de distinto canal) que pertenecen al
    mismo contacto real, unificando su res.partner y su crm.lead."""

    _name = "social.conversation.merge.wizard"
    _description = "Fusionar conversaciones del mismo contacto"

    conversation_id = fields.Many2one(
        "social.conversation", required=True, readonly=True
    )
    target_conversation_id = fields.Many2one(
        "social.conversation",
        string="Fusionar con",
        required=True,
        domain="[('id', '!=', conversation_id)]",
        help="Elige la conversación de otro canal que corresponde al mismo contacto.",
    )

    def action_confirm(self):
        self.ensure_one()
        if self.conversation_id == self.target_conversation_id:
            raise UserError(_("No puedes fusionar una conversación consigo misma."))
        self.conversation_id._merge_with(self.target_conversation_id)
        return {"type": "ir.actions.act_window_close"}
