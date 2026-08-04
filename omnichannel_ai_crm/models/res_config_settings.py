# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config_settings"

    omnichannel_anthropic_api_key = fields.Char(
        string="Anthropic API Key",
        config_parameter="omnichannel_ai_crm.anthropic_api_key",
    )
    omnichannel_anthropic_model = fields.Char(
        string="Modelo de Claude",
        config_parameter="omnichannel_ai_crm.anthropic_model",
        default="claude-opus-5",
    )
