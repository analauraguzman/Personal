# -*- coding: utf-8 -*-
{
    "name": "Omnicanal IA CRM",
    "summary": "Conecta WhatsApp, Instagram, Facebook Messenger y TikTok con el CRM, con respuestas automáticas por IA (Claude).",
    "version": "18.0.1.0.0",
    "category": "Sales/CRM",
    "author": "Ana Laura Guzmán",
    "license": "LGPL-3",
    "depends": ["crm", "mail"],
    "external_dependencies": {
        "python": ["anthropic", "requests"],
    },
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "wizard/social_conversation_merge_wizard_views.xml",
        "views/social_channel_views.xml",
        "views/social_conversation_views.xml",
        "views/crm_lead_views.xml",
        "views/res_config_settings_views.xml",
        "views/menu_views.xml",
    ],
    "application": True,
    "installable": True,
}
