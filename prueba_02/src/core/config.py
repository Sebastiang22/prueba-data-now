import os
from typing import Optional

# Carga automática de .env desde ubicaciones comunes
try:
    from dotenv import load_dotenv  # type: ignore
    from pathlib import Path

    _base_dir = Path(__file__).resolve().parent  # src/core
    _candidates = [
        _base_dir.parent / ".env",          # src/.env
        _base_dir.parent.parent / ".env",   # proyecto/.env
    ]
    _loaded = False
    for _path in _candidates:
        if _path.exists():
            load_dotenv(str(_path), override=False)
            _loaded = True
            break
    if not _loaded:
        # Fallback: carga por defecto (si ya están en entorno, no cambia nada)
        load_dotenv(override=False)
except Exception:
    # Si dotenv no está disponible o falla, continuar con variables del entorno del proceso
    pass


def get_environment() -> str:
    """Obtiene el entorno actual de ejecución.

    Lee `ENVIRONMENT` o `ENV` desde variables de entorno y retorna
    "development" por defecto cuando no está definido.
    """

    return os.getenv("ENVIRONMENT", os.getenv("ENV", "development")).lower()


def get_env_bool(name: str, default: bool = False) -> bool:
    """Convierte una variable de entorno en booleano.

    Acepta valores típicos como "1", "true", "yes" y "on" para verdadero.
    """

    raw = os.getenv(name)
    if raw is None:
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def get_env_int(name: str, default: int) -> int:
    """Convierte una variable de entorno en entero, con valor por defecto."""

    raw = os.getenv(name)
    try:
        return int(str(raw)) if raw is not None else default
    except ValueError:
        return default


class Settings:
    """Configuración de la aplicación sin pydantic.

    Carga valores desde variables de entorno y aplica valores por defecto.
    También expone ayudantes para construir configuraciones derivadas.
    """

    def __init__(self) -> None:
        """Inicializa la configuración leyendo variables de entorno.

        Este constructor centraliza todas las lecturas de entorno para evitar
        dependencias dispersas en el código.
        """

        # Entorno
        self.ENVIRONMENT: str = get_environment()

        # Azure AI Search
        self.AZURE_SEARCH_ENDPOINT: str = os.getenv("AZURE_SEARCH_ENDPOINT", "")
        self.AZURE_SEARCH_API_KEY: str = os.getenv("AZURE_SEARCH_API_KEY", "")
        self.AZURE_SEARCH_INDEX: str = os.getenv("AZURE_SEARCH_INDEX", "legal-cases")

        # OpenAI Embeddings
        self.OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
        # Model por defecto con dimensión 1536; configurable por entorno
        self.OPENAI_EMBEDDING_MODEL: str = os.getenv(
            "OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"
        )
        # Dimensión del vector de embeddings; debe coincidir con el índice
        self.OPENAI_EMBEDDING_DIM: int = get_env_int("OPENAI_EMBEDDING_DIM", 1536)

        # Datos de casos legales
        # Ruta al Excel con las sentencias; puede ser relativa al repo
        self.LEGAL_EXCEL_PATH: str = os.getenv(
            "LEGAL_EXCEL_PATH", "sentencias_pasadas.xlsx"
        )

    def build_azure_search_config(self):
        """Construye y retorna `AzureSearchConfig` para Azure AI Search.

        Realiza la importación de forma diferida para evitar dependencias
        circulares cuando el módulo de servicios se importa por separado.
        """

        from services.azure_search import AzureSearchConfig  # import diferido

        return AzureSearchConfig(
            endpoint=self.AZURE_SEARCH_ENDPOINT,
            api_key=self.AZURE_SEARCH_API_KEY,
            index_name=self.AZURE_SEARCH_INDEX,
        )


# Instancia lista para usar en cualquier parte de la app
settings = Settings()


