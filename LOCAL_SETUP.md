# Ver el módulo en tu máquina local

Requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado.

## 1. Clonar y entrar al repo

```bash
git clone <URL-de-tu-repo> Personal
cd Personal
git checkout claude/odoo-multicanal-ia-crm-xdht8d
```

## 2. Levantar Odoo + Postgres

```bash
docker compose up
```

La primera vez construye la imagen (instala la librería `anthropic`) y
levanta Postgres — puede tardar 1–2 minutos. El comando ya incluye
`--update=omnichannel_ai_crm`, así que el módulo se instala/actualiza solo.

## 3. Entrar a Odoo

Abre **http://localhost:8069**

- Si es la primera vez, Odoo te pedirá crear una base de datos: nombre
  cualquiera, usuario/contraseña admin a tu gusto, y marca la casilla de
  datos demo si quieres (no es necesaria).
- Instala el módulo **CRM** si no viene ya instalado (el módulo depende de él).
- Ve a **Ajustes > Omnicanal IA CRM** para pegar tu `ANTHROPIC_API_KEY`.
- Ve al menú **Omnicanal IA > Canales** para crear un canal (WhatsApp,
  Instagram, Messenger o TikTok) — ver `omnichannel_ai_crm/README.md` para
  el detalle de qué credenciales pide cada uno.

## 4. Probar sin webhooks reales (opcional)

Puedes simular un mensaje entrante desde el shell de Odoo sin necesidad de
tener los webhooks de Meta configurados todavía:

```bash
docker compose exec odoo odoo shell -d <nombre-de-tu-bd> --no-http
```

```python
channel = env["social.channel"].search([], limit=1)
env["social.conversation"].process_incoming(channel, "5215512345678", "Hola, quiero información")
env.cr.commit()
```

Esto crea la conversación, el lead en el CRM, y (si ya cargaste la API key)
dispara la respuesta de la IA — visible en **Omnicanal IA > Conversaciones**.

## 5. Detener / reiniciar

```bash
docker compose down        # detener (conserva los datos)
docker compose down -v     # detener y borrar la base de datos también
```

Los webhooks reales de Meta/TikTok necesitan una URL pública (por ejemplo
con `ngrok http 8069`) apuntando a tu `localhost:8069` — para desarrollo
local basta con el paso 4.
