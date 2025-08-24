import json
import os
from datetime import datetime

from docx import Document
from docx.shared import Pt


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def load_n8n_agent_summary(agent_path: str) -> dict:
    if not os.path.exists(agent_path):
        return {}
    try:
        with open(agent_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Extract minimal, human-readable summary
        name = data.get("name")
        nodes = data.get("nodes", [])
        tools = []
        model = None
        webhook_path = None
        for node in nodes:
            ntype = node.get("type", "")
            if ntype.endswith("mcpClientTool"):
                inc = node.get("parameters", {}).get("includeTools") or []
                tools.extend(inc)
            if ntype.endswith("lmChatOpenAi"):
                model = node.get("parameters", {}).get("model", {}).get("value")
            if ntype == "n8n-nodes-base.webhook":
                webhook_path = node.get("parameters", {}).get("path")
        return {"name": name, "tools": tools, "model": model, "webhook_path": webhook_path}
    except Exception:
        return {}


def add_heading(document: Document, text: str, level: int = 1):
    document.add_heading(text, level=level)


def add_paragraph(document: Document, text: str, bold: bool = False):
    p = document.add_paragraph()
    run = p.add_run(text)
    if bold:
        run.bold = True
    run.font.size = Pt(11)


def add_bullets(document: Document, items: list[str]):
    for item in items:
        p = document.add_paragraph(style="List Bullet")
        p.add_run(item)


def build_report(output_path: str):
    document = Document()

    # Title
    document.add_heading("Informe PoC – Asesor legal para consulta historia de demandas", 0)
    add_paragraph(document, f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")

    # Case Explanation
    add_heading(document, "Explicación del caso", 2)
    add_paragraph(document, (
        "Se desarrolló una Prueba de Concepto (PoC) para automatizar la consulta de "
        "sentencias y resúmenes de demandas relacionadas con redes sociales. "
        "Los abogados actualmente consultan un Excel con casos históricos; la PoC "
        "usa un índice vectorial en Azure AI Search y un agente conectado por MCP "
        "para responder preguntas en lenguaje coloquial, también accesible desde WhatsApp."
    ))

    # Assumptions
    add_heading(document, "Supuestos", 2)
    add_bullets(document, [
        "El Excel fuente se estructuró con campos: case_code (sentencia), summary (resumen) y decision (decisión/fallo).",
        "El índice vectorial se creó con Azure AI Search usando embeddings y búsqueda densa.",
        "El agente n8n invoca una tool MCP para recuperar contexto antes de responder.",
        "Las respuestas se limitan a la evidencia encontrada; si no hay evidencia, se informa al usuario.",
    ])

    # Approach
    add_heading(document, "Formas para resolver el caso y la opción tomada", 2)
    add_paragraph(document, (
        "Se consideraron dos enfoques: (1) consultas directas sobre Excel con filtros, "
        "y (2) recuperación aumentada por búsqueda vectorial (RAG) con un agente. "
        "Se adoptó RAG: n8n orquesta un agente que llama a la tool MCP `legal-vector_search` "
        "expuesta por el servidor en `src/mcp_server.py`. La tool retorna {case_code, decision, summary, score}. "
        "Un bot WhatsApp (Baileys) en `wha_api/` envía preguntas al webhook de n8n y reenvía la respuesta al usuario."
    ))

    # Architecture
    add_heading(document, "Arquitectura implementada", 2)
    add_bullets(document, [
        "MCP Server (`src/mcp_server.py`): tool `legal-vector_search(query, top)` y `health/check`. Devuelve case_code, decision, summary, score.",
        "Servicios (`src/services/`): integración con Azure AI Search y perfiles desde Excel.",
        "Scripts (`src/scripts/`): creación del índice vectorial y utilidades.",
        "Agente n8n (`agente_legal_n8n.json`): nodo Webhook → AI Agent → MCP Client → Responder.",
        "Bot WhatsApp (`wha_api/`): recibe mensajes entrantes, llama al webhook n8n, entrega respuesta al chat."
    ])

    # n8n agent brief
    agent_info = load_n8n_agent_summary(os.path.join(PROJECT_ROOT, "agente_legal_n8n.json"))
    if agent_info:
        add_heading(document, "Detalle del agente n8n", 2)
        add_bullets(document, [
            f"Nombre del flujo: {agent_info.get('name')}",
            f"Modelo: {agent_info.get('model')}",
            f"Webhook: /webhook/{agent_info.get('webhook_path')}" if agent_info.get("webhook_path") else "Webhook configurado en n8n",
            f"Tools MCP incluidas: {', '.join(agent_info.get('tools') or []) or 'legal-vector_search'}",
            "Política: si la consulta pide solo 'sentencia', el agente devuelve únicamente los códigos de sentencia (case_code)."
        ])

    # Questions
    add_heading(document, "Preguntas de evaluación y criterios de respuesta", 2)
    add_bullets(document, [
        "¿Cuáles son las sentencias de 3 demandas? → responder solo 'Sentencia: {case_code}'.",
        "¿De qué se trataron las 3 demandas anteriores? → explicar en lenguaje simple usando summary/decision.",
        "¿Cuál fue la sentencia del caso de acoso escolar? → solo 'Sentencia: {case_code}'.",
        "Detalle de la demanda relacionada con acoso escolar → explicación breve y detalle basado en summary.",
        "Casos sobre PIAR → listar sentencias y, si se pide, incluir explicaciones sintetizadas."
    ])

    # Results
    add_heading(document, "Resultados del análisis de los datos y los modelos", 2)
    add_paragraph(document, (
        "El índice vectorial recupera los casos relevantes por similitud semántica. "
        "Las respuestas del agente se fundamentan únicamente en los documentos recuperados, "
        "priorizando mayor score y evitando duplicados por case_code. Con la regla de salida, "
        "las consultas de 'solo sentencia' retornan una lista limpia de códigos, y las consultas de detalle "
        "incluyen explicaciones breves y comprensibles."
    ))

    # Future work
    add_heading(document, "Futuros ajustes o mejoras", 2)
    add_bullets(document, [
        "Afinar prompts y sinónimos de búsqueda (PIAR, bullying/acoso, etc.).",
        "Agregar evaluación automática con conjuntos de preguntas/esperados.",
        "Desambiguación multi-turno con memoria de conversación por contacto.",
        "Trazabilidad completa: logging de consultas, documentos y decisiones del agente.",
        "Hardening de despliegue: contenedores, secretos, y health-checks."
    ])

    # Comments
    add_heading(document, "Apreciaciones y comentarios", 2)
    add_paragraph(document, (
        "La integración n8n + MCP permite modularidad y trazabilidad del RAG. "
        "El canal WhatsApp facilita adopción al integrarse con flujos actuales del consultorio."
    ))

    # Save
    document.save(output_path)


if __name__ == "__main__":
    out = os.path.join(PROJECT_ROOT, "Informe_PoC_Asesor_Legal.docx")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    build_report(out)
    print(f"Reporte generado en: {out}")



