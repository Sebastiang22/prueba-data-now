## Prueba 02 – Asesor legal con RAG (Azure AI Search + MCP + WhatsApp + n8n)

Este repositorio implementa una PoC para responder preguntas sobre demandas relacionadas con redes sociales a partir de un Excel de casos y sentencias. La solución usa:

- Indexación en Azure AI Search con embeddings (búsqueda vectorial)
- Un servidor MCP que expone herramientas para recuperar casos
- Un bot de WhatsApp (Baileys) que reenvía preguntas al agente
- Un agente en n8n que consume el MCP y aplica reglas de respuesta

### Requisitos

- Python 3.10+
- Node.js 18+
- Servicio de Azure AI Search
- Clave de OpenAI (para embeddings)
- n8n en local o servidor accesible

### Estructura del proyecto

- `src/` (Python)
  - `core/config.py`: variables de entorno y utilidades de configuración
  - `services/azure_search.py`: servicio Azure AI Search y generación de embeddings
  - `mcp_server.py`: servidor MCP con tools `legal-vector_search` y `health/check`
  - `scripts/create_azure_search_index.py`: crea el índice e indexa desde Excel
  - `scripts/create_report_docx.py`: genera `Informe_PoC_Asesor_Legal.docx`
- `wha_api/` (Node.js)
  - `index.js`: conexión a WhatsApp (Baileys) y POST a webhook de n8n
- `agente_legal_n8n.json`: flujo de n8n (Webhook → Agent → MCP Client)
- `sentencias_pasadas.xlsx`: fuente de datos (Excel)

### Variables de entorno (.env en la raíz)

```
AZURE_SEARCH_ENDPOINT=https://<tu-servicio>.search.windows.net
AZURE_SEARCH_API_KEY=<tu_api_key>
AZURE_SEARCH_INDEX=legal-cases
OPENAI_API_KEY=<tu_openai_key>
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_EMBEDDING_DIM=1536
LEGAL_EXCEL_PATH=sentencias_pasadas.xlsx
```

### Instalación (Python)

```bash
python -m venv .venv
. .venv/Scripts/activate  # En PowerShell: .venv\Scripts\Activate.ps1
pip install -r src/requirements.txt
```

## 1) Indexación en Azure AI Search

1. Coloca `sentencias_pasadas.xlsx` en la raíz (o ajusta `LEGAL_EXCEL_PATH`).
2. Ejecuta:

```bash
python src/scripts/create_azure_search_index.py
```

Se creará un índice con campos `id, case_code, topic, decision, summary, created_at, summary_vector` y se subirán documentos calculando embeddings de `summary`.

## 2) Servidor MCP

Levanta el servidor MCP:

```bash
python src/mcp_server.py
```

Expone:

- `legal-vector_search(query: str, top: int=5)` → `case_code, decision, summary, score` (búsqueda vectorial pura)
- `health/check()` → estado del índice

Endpoint para n8n (MCP Client): `http://0.0.0.0:8050/mcp`

## 3) Agente en n8n

1. Copia y pega el JSON de `agente_legal_n8n.json` en un workflow nuevo de n8n (o impórtalo).
2. Configura en n8n tu OpenAI API Key y la URL del MCP (p. ej. `http://0.0.0.0:8050/mcp`).
3. Verifica el nodo Webhook POST en `/webhook/agente-dataknow`.
4. En “MCP Client”, incluye la herramienta `legal-vector_search`.
5. Prompt del agente: ver `agente_n8n/prompt_agente_n8n.md` (comportamiento clave):

   - Usa SIEMPRE `legal/vector_search`.
   - Si piden SOLO la sentencia, devuelve únicamente `Sentencia: {case_code}`.
   - Si piden detalle/explicación, agrega explicación breve basada en `summary` y usa `decision` como contexto.

   ![1755979727826](image/README/1755979727826.png)

## 4) WhatsApp bot (Baileys)

Instalación y ejecución:

```bash
cd wha_api
npm install
node index.js
```

Vincula la sesión escaneando el QR. El bot realiza POST a `http://localhost:5678/webhook/agente-dataknow` con el texto recibido y reenvía la respuesta al usuario.

Si tu n8n usa `/webhook-test/agente-dataknow` o puerto distinto, ajusta la URL en `wha_api/index.js`.

## Flujo end-to-end

1. Usuario envía un mensaje por WhatsApp.
2. El bot (`wha_api/index.js`) envía el texto al Webhook de n8n (`/webhook/agente-dataknow`).
3. n8n usa el nodo “MCP Client” para invocar `legal-vector_search` y el LLM del agente redacta la respuesta según las reglas (solo sentencia o con detalle).
4. n8n responde al bot con el contenido generado (HTTP response del Webhook).
5. El bot reenvía la respuesta al usuario por WhatsApp.
