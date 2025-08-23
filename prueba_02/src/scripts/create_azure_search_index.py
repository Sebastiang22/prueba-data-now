"""
Script para crear índice en Azure AI Search e indexar documentos legales.

Clase organizada con métodos esenciales para:
- Crear índice para casos legales con campos: id, case_code, topic, decision,
  summary y summary_vector (búsqueda vectorial)
- Cargar documentos desde el Excel configurado en variables de entorno
- Generar IDs consistentes basados en hash estable
- Generar embeddings desde la columna `sintesis` (summary)
- Indexar documentos con detección automática de duplicados por id
"""

import asyncio
import logging
import os
import hashlib
from typing import Dict, Any, List
from pathlib import Path
import pandas as pd
from azure.search.documents.indexes.models import (
    SearchIndex,
    SearchField,
    SearchFieldDataType,
    VectorSearch,
    HnswAlgorithmConfiguration,
    VectorSearchProfile
)

# Importar el servicio
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Cargar variables de entorno desde la carpeta raíz
from dotenv import load_dotenv
dotenv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
load_dotenv(dotenv_path)

from services.azure_search import get_azure_search_service
from core.config import settings

# Configurar logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AzureSearchIndexManager:
    """Gestor para crear índices e indexar documentos en Azure AI Search (casos legales)"""
    
    def __init__(self):
        """Inicializa el gestor"""
        self.service = get_azure_search_service()
        self.index_client = self.service.index_client
        self.search_client = self.service.search_client
        self.index_name = self.service.config.index_name
    def index_exists(self) -> bool:
        """Verifica si el índice ya existe"""
        try:
            self.index_client.get_index(self.index_name)
            return True
        except Exception:
            return False
    
    def generate_consistent_id(self, case_code: str, summary: str) -> str:
        """Genera un ID consistente basado en el código del caso y el resumen.

        Usa SHA-256 sobre la concatenación para estabilidad y unicidad.
        """
        raw = f"{case_code}|{summary}"
        content_hash = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        return f"case_{content_hash[:16]}"
    
    def clean_document_data(self, document: Dict[str, Any]) -> Dict[str, Any]:
        """Limpia y valida los datos del documento antes de indexar.

        Normaliza cadenas y asegura presencia de campos críticos.
        """
        cleaned_doc = document.copy()
        
        # Campos obligatorios
        for required in ['case_code', 'summary']:
            if not cleaned_doc.get(required) or str(cleaned_doc[required]).strip() == '':
                raise ValueError(f"El campo '{required}' no puede estar vacío")

        # Normalizar strings
        for field in ['case_code', 'topic', 'decision', 'summary']:
            if field in cleaned_doc and cleaned_doc[field] is not None:
                cleaned_doc[field] = str(cleaned_doc[field]).strip()
        
        # Asegurar formato de fecha correcto si existe
        if 'created_at' in cleaned_doc:
            try:
                if isinstance(cleaned_doc['created_at'], str):
                    from datetime import datetime
                    parsed_date = datetime.fromisoformat(cleaned_doc['created_at'].replace('Z', '+00:00'))
                    cleaned_doc['created_at'] = parsed_date.strftime("%Y-%m-%dT%H:%M:%SZ")
            except:
                from datetime import datetime, timezone
                current_time = datetime.now(timezone.utc)
                cleaned_doc['created_at'] = current_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        
        return cleaned_doc
    
    def test_azure_connection(self) -> bool:
        """Prueba la conectividad con Azure AI Search"""
        try:
            logger.info(f"🔍 Probando conectividad con Azure AI Search...")
            
            # Probar conexión básica con el servicio
            try:
                # Intentar obtener información del índice
                index_info = self.index_client.get_index(self.index_name)
                logger.info(f"✅ Conexión exitosa con Azure AI Search")
                logger.info(f"   - Índice: {index_info.name}")
                logger.info(f"   - Campos: {len(index_info.fields)}")
                return True
            except Exception as e:
                if "No index with the name" in str(e):
                    logger.info(f"ℹ️ Índice '{self.index_name}' no existe (esto es normal en la primera ejecución)")
                    logger.info("   - La conectividad con Azure está funcionando correctamente")
                    logger.info("   - El índice se creará en el siguiente paso")
                    return True
                else:
                    logger.error(f"❌ Error de conectividad con Azure: {str(e)}")
                    return False
            
        except Exception as e:
            logger.error(f"❌ Error general de conectividad: {str(e)}")
            return False
    
    def verify_index_creation(self) -> bool:
        """Verifica que el índice se haya creado correctamente y muestra información detallada"""
        try:
            logger.info(f"🔍 Verificando creación del índice '{self.index_name}'...")
            
            # Obtener información del índice
            index_info = self.index_client.get_index(self.index_name)
            
            logger.info(f"✅ Índice verificado exitosamente")
            logger.info(f"   - Nombre: {index_info.name}")
            logger.info(f"   - Total de campos: {len(index_info.fields)}")
            
            # Mostrar campos del índice
            logger.info("   - Campos del índice:")
            for field in index_info.fields:
                field_type = str(field.type)
                if "Collection" in field_type:
                    field_type = "Collection(Single)"  # Simplificar para campos vectoriales
                logger.info(f"     • {field.name}: {field_type}")
            
            # Verificar configuración vectorial
            if hasattr(index_info, 'vector_search') and index_info.vector_search:
                logger.info("   - Búsqueda vectorial: ✅ Configurada")
                if hasattr(index_info.vector_search, 'profiles'):
                    logger.info(f"     - Perfiles vectoriales: {len(index_info.vector_search.profiles)}")
            else:
                logger.warning("   - Búsqueda vectorial: ⚠️ No configurada")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Error verificando índice: {str(e)}")
            return False
    
    def load_documents_from_excel(self) -> List[Dict[str, Any]]:
        """Carga documentos de casos legales desde el archivo Excel configurado."""
        try:
            # Resolver ruta al Excel desde configuración
            project_root = Path(__file__).resolve().parents[2]
            excel_path = Path(settings.LEGAL_EXCEL_PATH)
            if not excel_path.is_absolute():
                excel_path = project_root / excel_path
            
            if not excel_path.exists():
                logger.error(f"❌ Archivo Excel no encontrado en: {excel_path}")
                return []
            
            logger.info(f"📖 Leyendo archivo Excel: {excel_path}")
            
            # Leer el archivo Excel
            df = pd.read_excel(excel_path)
            
            # Verificar que las columnas requeridas existan
            required_columns = ['Providencia', 'Tema - subtema', 'resuelve', 'sintesis']
            missing_columns = [col for col in required_columns if col not in df.columns]
            
            if missing_columns:
                logger.error(f"❌ Columnas faltantes en el Excel: {missing_columns}")
                logger.info(f"   Columnas disponibles: {list(df.columns)}")
                return []
            
            # Convertir DataFrame a lista de diccionarios
            documents: List[Dict[str, Any]] = []
            for index, row in df.iterrows():
                case_code = str(row['Providencia']).strip()
                summary = str(row['sintesis']).strip()
                topic = str(row['Tema - subtema']).strip() if 'Tema - subtema' in df.columns else ''
                decision = str(row['resuelve']).strip()

                if not summary or summary.lower() == 'nan':
                    logger.warning(f"⚠️ Fila {index + 1}: 'sintesis' vacío, omitiendo")
                    continue
                
                # Generar ID consistente
                doc_id = self.generate_consistent_id(case_code, summary)

                document = {
                    "id": doc_id,
                    "case_code": case_code,
                    "topic": topic,
                    "decision": decision,
                    "summary": summary,
                }

                documents.append(document)
                logger.info(f"   📄 Documento {index + 1}: {doc_id} - {case_code}")

            logger.info(f"✅ {len(documents)} documentos cargados desde Excel")
            return documents

        except Exception as e:
            logger.error(f"❌ Error cargando documentos desde Excel: {str(e)}")
            return []
    
    async def create_index(self) -> bool:
        """Crea el índice básico si no existe"""
        try:
            # Verificar si el índice ya existe
            if self.index_exists():
                logger.info(f"ℹ️ Índice '{self.index_name}' ya existe, omitiendo creación")
                return True
            
            logger.info(f"🔄 Creando índice: {self.index_name}")
            logger.info("   - Configurando campos del índice...")
            
            # Definir campos esenciales
            fields = [
                SearchField(name="id", type=SearchFieldDataType.String, key=True),
                SearchField(name="case_code", type=SearchFieldDataType.String, searchable=True, filterable=True),
                SearchField(name="topic", type=SearchFieldDataType.String, searchable=True, filterable=True),
                SearchField(name="decision", type=SearchFieldDataType.String, searchable=True),
                SearchField(name="summary", type=SearchFieldDataType.String, searchable=True),
                SearchField(name="created_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
                SearchField(
                    name="summary_vector", 
                    type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                    vector_search_dimensions=settings.OPENAI_EMBEDDING_DIM,
                    vector_search_profile_name="default-vector-profile"
                )
            ]
            
            logger.info(f"   - Campos configurados: {len(fields)}")
            logger.info("   - Configurando búsqueda vectorial...")
            
            # Configuración vectorial básica
            vector_search = VectorSearch(
                profiles=[
                    VectorSearchProfile(
                        name="default-vector-profile",
                        algorithm_configuration_name="default-algorithm"
                    )
                ],
                algorithms=[
                    HnswAlgorithmConfiguration(
                        name="default-algorithm",
                        parameters={"m": 4, "efConstruction": 400, "efSearch": 500, "metric": "cosine"}
                    )
                ]
            )
            
            logger.info("   - Búsqueda vectorial configurada")
            logger.info("   - Creando índice en Azure...")
            
            # Crear índice
            index = SearchIndex(name=self.index_name, fields=fields, vector_search=vector_search)
            result = self.index_client.create_index(index)
            
            if result:
                logger.info(f"✅ Índice '{self.index_name}' creado exitosamente")
                logger.info(f"   - Campos: {len(fields)}")
                logger.info(f"   - Búsqueda vectorial: habilitada")
                logger.info(f"   - Campo vectorial: summary_vector")
                return True
            else:
                logger.error("❌ No se pudo crear el índice")
                return False
                
        except Exception as e:
            logger.error(f"❌ Error creando índice: {str(e)}")
            return False
    
    def document_exists(self, doc_id: str) -> bool:
        """Verifica si un documento ya existe en el índice"""
        try:
            # Buscar documento por ID
            result = self.search_client.get_document(doc_id)
            return result is not None
        except Exception:
            return False
    
    async def index_document(self, document: Dict[str, Any]) -> bool:
        """Indexa un documento en el índice"""
        try:
            doc_id = document.get('id', 'N/A')
            logger.info(f"📄 Indexando documento: {doc_id}")
            
            # Limpiar y validar datos del documento
            try:
                cleaned_document = self.clean_document_data(document)
            except ValueError as e:
                logger.error(f"❌ Error validando documento {doc_id}: {str(e)}")
                return False
            
            # Agregar fecha de creación si no existe
            if 'created_at' not in cleaned_document:
                from datetime import datetime, timezone
                # Formato compatible con Azure AI Search: YYYY-MM-DDTHH:MM:SSZ
                current_time = datetime.now(timezone.utc)
                cleaned_document['created_at'] = current_time.strftime("%Y-%m-%dT%H:%M:%SZ")
                logger.info("   ✅ Fecha de creación agregada automáticamente")
            
            # Generar embedding desde 'summary' si OpenAI está configurado
            if getattr(self.service, '_openai_client', None) and cleaned_document.get('summary'):
                try:
                    summary_embedding = await self.service.generate_embedding(cleaned_document['summary'])
                    if summary_embedding:
                        cleaned_document['summary_vector'] = summary_embedding
                        logger.info("   ✅ Embedding de summary generado")
                    else:
                        logger.warning("   ⚠️ No se pudo generar embedding de summary")
                except Exception as e:
                    logger.warning(f"   ⚠️ Error generando embedding de summary: {e}")

            # Indexar documento
            result = self.search_client.upload_documents([cleaned_document])
            
            if result and len(result) > 0:
                logger.info(f"✅ Documento indexado exitosamente")
                return True
            else:
                logger.error("❌ No se pudo indexar el documento")
                return False
                
        except Exception as e:
            logger.error(f"❌ Error indexando documento: {str(e)}")
            return False
    
    async def index_example_documents(self) -> bool:
        """Indexa documentos cargados desde el archivo Excel"""
        try:
            logger.info("🎤 Cargando documentos desde Excel...")
            
            # Cargar documentos desde Excel
            documents = self.load_documents_from_excel()
            
            if not documents:
                logger.error("❌ No se pudieron cargar documentos desde Excel")
                return False
            
            total_docs = len(documents)
            indexed_count = 0
            existing_count = 0
            error_count = 0
            
            logger.info(f"📊 Procesando {total_docs} documentos...")
            
            for doc in documents:
                doc_id = doc.get('id', 'N/A')
                
                # Verificar si ya existe antes de intentar indexar
                if self.document_exists(doc_id):
                    existing_count += 1
                    logger.info(f"ℹ️ Documento '{doc_id}' ya existe, omitiendo indexación")
                else:
                    if await self.index_document(doc):
                        indexed_count += 1
                    else:
                        error_count += 1
            
            # Resumen final
            logger.info(f"📊 Resumen de indexación:")
            logger.info(f"   - Total de documentos: {total_docs}")
            logger.info(f"   - Nuevos indexados: {indexed_count}")
            logger.info(f"   - Ya existentes: {existing_count}")
            logger.info(f"   - Errores: {error_count}")
            
            if documents:
                # Mostrar información del primer documento como ejemplo
                first_doc = documents[0]
                logger.info(f"   - Código de caso: {first_doc.get('case_code', 'N/A')}")
                logger.info(f"   - Campo vectorial: summary_vector")
            
            # Mostrar detalles de errores si los hay
            if error_count > 0:
                logger.warning(f"⚠️ {error_count} documentos fallaron al indexar")
                logger.info("   Revisa los logs anteriores para más detalles")
            
            return True  # Siempre retorna True ya que es exitoso si se procesaron todos
            
        except Exception as e:
            logger.error(f"❌ Error indexando documentos: {str(e)}")
            return False
    
async def main():
    """Función principal"""
    logger.info("🚀 Iniciando Azure Search Index Manager...")
    logger.info("   Este script creará el índice si no existe e indexará documentos desde Excel")
    logger.info("")
    
    try:
        # Crear gestor
        manager = AzureSearchIndexManager()
        
        # 0. Probar conectividad
        logger.info("\n0️⃣ Probando conectividad con Azure...")
        if not manager.test_azure_connection():
            logger.error("❌ No se pudo conectar con Azure AI Search")
            return
        
        # 1. Crear índice
        logger.info("\n1️⃣ Creando índice...")
        if not await manager.create_index():
            logger.error("❌ No se pudo crear el índice")
            return
        
        # 1.5. Verificar creación del índice
        logger.info("\n1️⃣.5️⃣ Verificando creación del índice...")
        if not manager.verify_index_creation():
            logger.warning("⚠️ El índice se creó pero hay problemas en la verificación")
        
        # 2. Indexar documentos de ejemplo
        logger.info("\n2️⃣ Cargando e indexando documentos desde Excel...")
        if not await manager.index_example_documents():
            logger.warning("⚠️ Algunos documentos no se pudieron indexar")
        
        logger.info("\n🎉 Proceso completado exitosamente")
        
    except Exception as e:
        logger.error(f"❌ Error general: {str(e)}")

if __name__ == "__main__":
    asyncio.run(main())

"""
"""
