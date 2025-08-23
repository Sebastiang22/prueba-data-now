"""Servidor MCP para consultas vectoriales sobre casos legales.

Provee una herramienta para consultar Azure AI Search usando búsqueda
vectorial pura y retornar la sentencia (case_code), la decisión
(`decision`) y el contenido resumen (`summary`) para que un agente
responda preguntas.
"""

import asyncio
import logging
from typing import Any, Dict, List

from mcp.server.fastmcp import FastMCP

# Configurar logging básico a stderr
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("legal-mcp")

# Importar configuración centralizada
from core.config import settings  # noqa: E402

# Instanciar servidor MCP
server = FastMCP(
    name="Legal Cases MCP",
    instructions=(
        "Servidor MCP con herramienta para realizar búsqueda vectorial en Azure AI Search "
        "sobre un índice de casos legales. Devuelve la sentencia (case_code), la decisión (decision) "
        "y el resumen (summary)."
    ),
    host="0.0.0.0",
    port=8050,
    stateless_http=True,
)

logger.info(
    f"Azure Search index configurado: {settings.AZURE_SEARCH_INDEX} | endpoint definido: {'sí' if bool(settings.AZURE_SEARCH_ENDPOINT) else 'no'}"
)

# Importación diferida para evitar problemas de carga antes de config
from services.azure_search import get_azure_search_service  # noqa: E402


@server.tool("legal-vector_search")
async def vector_search_tool(query: str, top: int = 5) -> Dict[str, Any]:
    """Ejecuta búsqueda vectorial pura en Azure AI Search.

    Parámetros:
    - query: Texto de consulta en español para recuperar casos similares.
    - top: Número máximo de documentos a retornar (por defecto 5).

    Retorno:
    - status: Cadena con el estado de la operación ("ok" | "error").
    - query: La consulta recibida.
    - total: Número de documentos devueltos en `documents`.
    - documents: Lista de objetos con campos normalizados por documento:
        - case_code: Identificador de la sentencia o código del caso.
        - decision: Texto breve con la decisión/fallo principal del caso.
        - summary: Resumen descriptivo del caso en lenguaje natural.
        - score: Puntaje de similitud de Azure Search (float, mayor es más relevante).

    Notas:
    - Se realiza búsqueda vectorial pura (embeddings) contra el campo `summary_vector` del índice.
    - Si ocurre un error en el servicio subyacente, `status` será "error" y `documents` estará vacío.
    """

    service = get_azure_search_service()

    # Ejecutar búsqueda vectorial pura
    results = await service.vector_search(query=query, top=top, use_hybrid=False)

    # Manejo de error de servicio
    if results.get("error"):
        return {"status": "error", "message": results.get("error", "unknown error"), "documents": []}

    documents: List[Dict[str, Any]] = []
    for doc in results.get("documents", []):
        documents.append(
            {
                "case_code": doc.get("case_code"),
                "decision": doc.get("decision"),
                "summary": doc.get("summary"),
                "score": doc.get("score", 0),
            }
        )

    return {
        "status": "ok",
        "query": query,
        "total": len(documents),
        "documents": documents,
    }


@server.tool("health/check")
async def health_check() -> Dict[str, Any]:
    """Verifica la salud básica del servicio MCP y de Azure Search."""

    try:
        service = get_azure_search_service()
        # Chequeo ligero: intento obtener descripción del índice
        try:
            index_info = service.index_client.get_index(service.config.index_name)
            vector_fields = [f.name for f in index_info.fields if "Collection(Single)" in str(f.type)]
            return {
                "status": "healthy",
                "index_name": service.config.index_name,
                "total_fields": len(index_info.fields),
                "vector_fields": vector_fields,
            }
        except Exception as exc:  # pragma: no cover
            return {"status": "degraded", "error": str(exc)}
    except Exception as exc:  # pragma: no cover
        return {"status": "unhealthy", "error": str(exc)}


if __name__ == "__main__":
    # Ejecutar servidor; usar transporte HTTP streamable para pruebas locales/inspector
    server.run(transport="streamable-http")
