# Omnicanal IA CRM (Odoo 18 / 19)

Módulo de Odoo que conecta **WhatsApp (Cloud API nativa de Meta)**, **Instagram
Messaging**, **Facebook Messenger** y **TikTok Business Messaging** al CRM,
con respuestas automáticas generadas por IA (Claude / Anthropic) y **fusión
de contactos** cuando el mismo cliente escribe por más de un canal.

Compatible con **Odoo 18.0 y 19.0** (sintaxis de vistas `<list>`/`<chatter/>`).

## Arquitectura

```
WhatsApp / Instagram / Messenger  --webhook-->  /omnichannel/webhook/meta/<channel_id>
TikTok Business                   --webhook-->  /omnichannel/webhook/tiktok/<channel_id>
                                        |
                                        v
                              social.conversation  (hilo por canal+contacto)
                                        |
                        +---------------+----------------+
                        v                                v
                 crm.lead (auto)              omnichannel.ai.service
          (compartido si se fusionan          (Claude responde con el
           canales del mismo cliente)          historial de todos los
                                                 canales fusionados)
```

- **social.channel**: un registro por canal conectado (token, IDs de la app,
  prompt de IA). Sabe enviar mensajes salientes (`send_message`).
- **social.conversation / social.message**: historial de la charla con cada
  contacto **por canal**. Cada canal necesita su propio hilo porque el envío
  depende de su `external_user_id` específico (wa_id, PSID, IGSID...), pero
  varias conversaciones pueden compartir el mismo `partner_id`/`lead_id`
  cuando se fusionan (ver abajo).
- **social.conversation.merge.wizard**: fusiona dos conversaciones de
  distinto canal que son el mismo contacto.
- **omnichannel.ai.service**: arma el historial (de todos los canales
  fusionados con ese contacto) y llama a la API de Claude; si el cliente
  escribe una palabra de escalamiento ("humano", "agente"...) la IA se
  detiene y se crea una actividad para un agente.
- **controllers/webhooks.py**: recibe los eventos entrantes de Meta (formato
  compartido por WhatsApp/Instagram/Messenger) y de TikTok.

## Fusionar el mismo contacto entre canales

Es común que un cliente escriba primero por WhatsApp y luego por Instagram —
sin fusión, Odoo crearía dos conversaciones y dos leads separados. Para
unificarlos:

1. Abre cualquiera de las dos conversaciones (**Omnicanal IA >
   Conversaciones**).
2. Botón **"Fusionar con otro canal"** (en la cabecera del formulario) →
   busca y selecciona la otra conversación (por nombre de contacto, canal,
   etc.).
3. Al confirmar:
   - Ambas conversaciones quedan ligadas al mismo `res.partner` (se crea uno
     si ninguna tenía contacto asignado).
   - Si ambas ya tenían un `crm.lead` distinto, el más reciente se archiva y
     se deja una nota en el chatter de los dos apuntando al que queda activo
     — así no hay oportunidades duplicadas en el pipeline.
   - Cada canal **sigue enviando y recibiendo por separado** (no se puede
     "unificar" el envío porque cada plataforma tiene su propio ID de
     usuario), pero:
     - El botón inteligente **"Otros canales"** en cada conversación muestra
       las demás fusionadas con el mismo contacto.
     - La IA arma su contexto combinando los mensajes de **todos** los
       canales fusionados (marcando `[WhatsApp] ...`, `[Instagram] ...` en
       cada uno), así que recuerda lo hablado sin importar por dónde escriba
       el cliente.
   - El lead del CRM también muestra un botón inteligente **"Canales"** con
     todas las conversaciones vinculadas.

Nuevas conversaciones creadas después de fusionar automáticamente heredan el
lead ya existente si detectan el mismo `partner_id` (útil si en el futuro
agregas detección automática por teléfono/email antes de crear la
conversación).

## Configuración

1. **Instalar dependencias Python** en el servidor de Odoo:
   ```bash
   pip install anthropic requests
   ```
2. **Ajustes > Omnicanal IA CRM**: cargar tu `ANTHROPIC_API_KEY` y el modelo
   (por defecto `claude-opus-5`).
3. **Crear un canal** (Omnicanal IA > Canales): elegir tipo, pegar el
   `access_token` de la app de Meta y (para WhatsApp) el `phone_number_id`, o
   (para Instagram/Messenger) el `page_id`.
4. **Configurar el webhook en Meta for Developers** (una app cubre WhatsApp,
   Instagram y Messenger):
   - URL de callback: `https://TU-DOMINIO/omnichannel/webhook/meta/<ID del canal>`
   - Verify token: el que se generó automáticamente en el campo
     `webhook_verify_token` del canal (o el que tú definas).
   - Suscribir los campos `messages` (WhatsApp) o `messages`/`messaging`
     (Instagram/Messenger).
5. **TikTok**: requiere que tu cuenta esté aprobada en el programa de
   *TikTok Business Messaging API* (acceso restringido/por solicitud). Una
   vez aprobado, configura su webhook hacia
   `/omnichannel/webhook/tiktok/<ID del canal>`; el envío saliente
   (`_send_tiktok`) queda como punto de extensión porque la API varía según
   el partner autorizado.

## Flujo de un mensaje entrante

1. Meta/TikTok hace POST al webhook del canal.
2. `social.conversation.process_incoming` crea o recupera la conversación,
   guarda el mensaje, y si es la primera vez, crea el `crm.lead`.
3. Si el canal tiene `ai_enabled` y la conversación está en estado `bot`,
   se llama a Claude con el prompt del canal + historial reciente.
4. La respuesta se envía de vuelta por el mismo canal y se registra como
   mensaje saliente (`is_ai=True`).
5. Si el cliente pide un humano, la conversación pasa a `state=human` y se
   crea una actividad para que un agente la atienda manualmente desde Odoo
   (`action_send_manual`).

## Seguridad

- Los tokens de acceso están en el grupo `group_omnichannel_manager`
  (no visibles para agentes normales).
- El webhook de Meta valida el `verify_token` con comparación de tiempo
  constante (`hmac.compare_digest`).
- Para producción, considera además validar la firma `X-Hub-Signature-256`
  de Meta con el App Secret (no incluido aquí para mantener el ejemplo
  simple; se puede añadir en `meta_receive`).

## Próximos pasos sugeridos

- Soporte de adjuntos (imágenes, audio, documentos) en `social.message`.
- Vista tipo "inbox" (kanban) para atención en vivo por agentes.
- Cola de reintentos para envíos fallidos (`_post` devuelve `False` en error).
- Firma HMAC del payload de Meta (`X-Hub-Signature-256`) para verificar
  autenticidad, no solo el verify_token.
- Sugerencia automática de fusión (por nombre/teléfono coincidente) en vez de
  búsqueda manual en el wizard.
