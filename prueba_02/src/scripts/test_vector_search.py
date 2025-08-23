import asyncio
import os
import sys
from typing import List, Dict, Any

from dotenv import load_dotenv

# Asegurar que el directorio raíz (src) esté en sys.path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(CURRENT_DIR)
if SRC_DIR not in sys.path:
    sys.path.append(SRC_DIR)

# Cargar variables de entorno desde .env si existe (por ejemplo, OPENAI_API_KEY)
load_dotenv()

from services.azure_search import get_azure_search_service


def format_result(doc: Dict[str, Any]) -> str:
    """Da formato breve a un documento de búsqueda para impresión.

    Muestra campos clave del caso para revisión rápida en consola.
    """
    case_code = doc.get("case_code") or "N/A"
    summary = (doc.get("summary") or "").strip().replace("\n", " ")
    decision = (doc.get("decision") or "").strip().replace("\n", " ")
    summary_snippet = summary[:240] + ("..." if len(summary) > 240 else "")
    decision_snippet = decision[:240] + ("..." if len(decision) > 240 else "")
    return f"- case_code={case_code}\n  summary={summary_snippet}\n  decision={decision_snippet}\n"


async def run_queries():
    """Ejecuta búsquedas vectoriales puras con las preguntas solicitadas."""
    service = get_azure_search_service()

    queries: List[str] = [
        "¿Cuál fue la sentencia del caso que habla de acoso escolar?",
        "¿existen casos que hablan sobre el PIAR, indique de que trataron los casos y cuáles fueron sus sentencias?",
    ]

    for idx, q in enumerate(queries, start=1):
        print(f"\n=== Consulta {idx}: {q}")
        # Búsqueda vectorial pura
        result = await service.vector_search(q, top=5, use_hybrid=False)
        if result.get("error"):
            print(f"Error: {result['error']}")
            continue
        docs = result.get("documents", [])
        if not docs:
            print("Sin resultados")
            continue
        for doc in docs:
            print(format_result(doc))


if __name__ == "__main__":
    asyncio.run(run_queries())
