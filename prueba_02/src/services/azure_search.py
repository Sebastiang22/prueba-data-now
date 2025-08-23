"""Servicio de Azure AI Search y soporte de embeddings.

Expone una configuración tipada y un servicio que inicializa los
clientes necesarios de Azure Search. También ofrece un método opcional
para generar embeddings usando OpenAI cuando las variables de entorno
están configuradas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Dict, Any

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.models import (
    QueryType,
    QueryCaptionType,
    QueryAnswerType,
    VectorizedQuery,
)


@dataclass
class AzureSearchConfig:
    """Configuración para Azure AI Search.

    Contiene los parámetros mínimos para inicializar los clientes
    de Azure AI Search y el nombre del índice por defecto.
    """

    endpoint: str
    api_key: str
    index_name: str


class AzureSearchService:
    """Servicio de Azure AI Search con soporte opcional de OpenAI.

    Inicializa `SearchIndexClient` y `SearchClient`. Si las variables de
    entorno de OpenAI están presentes, permite generar embeddings y
    realizar búsquedas híbridas, vectoriales y semánticas.
    """

    def __init__(self, config: AzureSearchConfig):
        """Inicializa el servicio con la configuración provista.

        Crea los clientes de índice y búsqueda; intenta inicializar
        el cliente de OpenAI si la configuración está disponible.
        """

        self.config: AzureSearchConfig = config
        self.index_client: SearchIndexClient = SearchIndexClient(
            endpoint=self.config.endpoint,
            credential=AzureKeyCredential(self.config.api_key),
        )
        self.search_client: SearchClient = SearchClient(
            endpoint=self.config.endpoint,
            index_name=self.config.index_name,
            credential=AzureKeyCredential(self.config.api_key),
        )

        # OpenAI opcional
        try:
            # Importación diferida para no requerir paquete si no se usa
            from core.config import settings  # type: ignore

            self._openai_model: Optional[str] = getattr(
                settings, "OPENAI_EMBEDDING_MODEL", None
            )
            api_key: Optional[str] = getattr(settings, "OPENAI_API_KEY", None)
            if api_key and self._openai_model:
                from openai import OpenAI  # type: ignore

                self._openai_client = OpenAI(api_key=api_key)
            else:
                self._openai_client = None
        except Exception:
            # Si falla la carga, se deshabilitan embeddings
            self._openai_client = None
            self._openai_model = None

        # Configuración por defecto para búsquedas
        self.default_semantic_config_name: str = "default-semantic-config"
        self.default_select_fields: List[str] = [
            "id",
            "case_code",
            "topic",
            "decision",
            "summary",
            "created_at",
        ]

    async def generate_embedding(self, text: str) -> Optional[List[float]]:
        """Genera el embedding para el texto dado.

        Retorna una lista de floats cuando OpenAI está configurado,
        o `None` en caso contrario o si hay un error.
        """

        if not text or not self._openai_client or not self._openai_model:
            return None

        try:
            # El cliente de OpenAI actual es síncrono; envolveremos su uso
            # en una llamada directa ya que el método es rápido y el script
            # es principalmente I/O hacia Azure.
            response = self._openai_client.embeddings.create(
                model=self._openai_model,
                input=text,
            )
            vector = response.data[0].embedding  # type: ignore[attr-defined]
            # Convertir a tipo nativo List[float]
            return list(map(float, vector))
        except Exception:
            return None

    async def hybrid_search(
        self,
        query: str,
        top: int = 10,
        filters: Optional[str] = None,
        use_semantic_search: bool = False,
        semantic_captions: bool = False,
        semantic_answers: bool = False,
        vector_weight: float = 1.0,
    ) -> Dict[str, Any]:
        """Realiza una búsqueda híbrida (texto + vector + opcional semántica).

        - Usa `summary_vector` como campo vectorial.
        - La búsqueda semántica requiere que el índice tenga configuración semántica.
        """

        try:
            search_params: Dict[str, Any] = {
                "search_text": query,
                "top": top,
                "select": self.default_select_fields,
            }

            if filters and filters.strip():
                search_params["filter"] = filters

            if use_semantic_search:
                search_params["query_type"] = QueryType.SEMANTIC
                search_params["semantic_configuration_name"] = self.default_semantic_config_name
                if semantic_captions:
                    search_params["query_caption"] = QueryCaptionType.EXTRACTIVE
                if semantic_answers:
                    search_params["query_answer"] = QueryAnswerType.EXTRACTIVE

            # Agregar consulta vectorial si OpenAI está configurado
            vector_queries: List[VectorizedQuery] = []
            query_embedding = await self.generate_embedding(query)
            if query_embedding:
                vector_queries.append(
                    VectorizedQuery(
                        vector=query_embedding,
                        k_nearest_neighbors=max(top, 10),
                        fields="summary_vector",
                        weight=vector_weight,
                    )
                )

            if vector_queries:
                search_params["vector_queries"] = vector_queries

            results_iter = self.search_client.search(**search_params)
            results_list = list(results_iter)
            return await self._process_search_results(results_list, query, "hybrid")
        except Exception as exc:
            return {"documents": [], "total_count": 0, "error": str(exc)}

    async def vector_search(
        self,
        query: str,
        top: int = 10,
        use_hybrid: bool = False,
    ) -> Dict[str, Any]:
        """Realiza búsqueda vectorial pura u opcionalmente híbrida.

        - Usa `summary_vector` como campo vectorial.
        - Si `use_hybrid` es True, combina con búsqueda textual.
        """

        try:
            query_embedding = await self.generate_embedding(query)
            if not query_embedding:
                return {"documents": [], "total_count": 0, "error": "Embeddings no disponibles"}

            vector_query = VectorizedQuery(
                vector=query_embedding,
                k_nearest_neighbors=top,
                fields="summary_vector",
            )

            search_params: Dict[str, Any] = {
                "top": top,
                "vector_queries": [vector_query],
                "select": self.default_select_fields,
                "search_text": query if use_hybrid else "*",
            }

            results_iter = self.search_client.search(**search_params)
            results_list = list(results_iter)
            return await self._process_search_results(
                results_list, query, "hybrid_vector" if use_hybrid else "vector"
            )
        except Exception as exc:
            return {"documents": [], "total_count": 0, "error": str(exc)}


    async def _process_search_results(
        self, results: List[Dict[str, Any]], query: str, search_type: str
    ) -> Dict[str, Any]:
        """Normaliza los resultados de búsqueda a una estructura uniforme."""

        try:
            processed: Dict[str, Any] = {
                "documents": [],
                "total_count": len(results),
                "query": query,
                "search_type": search_type,
            }

            for raw in results:
                # `raw` es un `SearchResult` que se comporta como dict
                processed_doc: Dict[str, Any] = {
                    "id": raw.get("id"),
                    "case_code": raw.get("case_code"),
                    "topic": raw.get("topic"),
                    "decision": raw.get("decision"),
                    "summary": raw.get("summary"),
                    "created_at": raw.get("created_at"),
                    "score": raw.get("@search.score", 0),
                    "highlights": raw.get("@search.highlights", {}),
                }
                processed["documents"].append(processed_doc)

            return processed
        except Exception as exc:
            return {"documents": [], "total_count": 0, "error": str(exc)}


def get_azure_search_service() -> AzureSearchService:
    """Construye y retorna una instancia de `AzureSearchService`.

    La configuración se obtiene desde `src.core.config.settings` para
    centralizar el manejo de variables de entorno.
    """

    from core.config import settings  # import diferido

    azure_config = settings.build_azure_search_config()
    return AzureSearchService(azure_config)


