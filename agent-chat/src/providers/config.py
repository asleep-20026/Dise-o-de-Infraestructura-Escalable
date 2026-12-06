import os
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Cargamos el .env explícitamente para que os.getenv lo lea
load_dotenv()
load_dotenv("../../.env")


class Settings(BaseSettings):
    environment: str = os.getenv("ENVIRONMENT", "prod")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    dynamodb_local_endpoint: str = os.getenv("DYNAMODB_LOCAL_ENDPOINT", "http://localhost:8000")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3-vl:8b")

    azure_openai_api_key: str = os.getenv("AZURE_OPENAI_API_KEY", "")
    azure_openai_endpoint: str = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    azure_openai_api_version: str = os.getenv("AZURE_OPENAI_API_VERSION", "2023-05-15")
    azure_openai_deployment_name: str = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "")
    azure_openai_small_deployment_name: str = os.getenv("AZURE_OPENAI_SMALL_DEPLOYMENT_NAME", "")

    # Serverless Tools & Durable Functions (Azure)
    azure_functions_base_url: str = os.getenv("AZURE_FUNCTIONS_BASE_URL", "")
    azure_functions_key: str = os.getenv("AZURE_FUNCTIONS_KEY", "")
    serverless_mode: str = os.getenv("SERVERLESS_MODE", "auto")
    tool_cache_ttl_seconds: int = int(os.getenv("TOOL_CACHE_TTL_SECONDS", "120"))

    # Observabilidad, Seguridad y Control del Agente
    applicationinsights_connection_string: str = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "")
    agent_max_react_steps: int = int(os.getenv("AGENT_MAX_REACT_STEPS", "8"))
    agent_context_window_messages: int = int(os.getenv("AGENT_CONTEXT_WINDOW_MESSAGES", "16"))
    api_access_key: str = os.getenv("API_ACCESS_KEY", "")
    use_memory_checkpointer: bool = os.getenv("USE_MEMORY_CHECKPOINTER", "false").lower() == "true"

    # Persistencia Hexagonal: auto | azure_cosmos | aws_dynamodb | memory
    persistence_provider: str = os.getenv("PERSISTENCE_PROVIDER", "auto")

    # Azure Cosmos DB (NoSQL Serverless)
    azure_cosmos_endpoint: str = os.getenv("AZURE_COSMOS_ENDPOINT", "") or os.getenv("COSMOSDB_ENDPOINT", "")
    azure_cosmos_key: str = os.getenv("AZURE_COSMOS_KEY", "") or os.getenv("COSMOSDB_KEY", "")
    azure_cosmos_database: str = os.getenv("AZURE_COSMOS_DATABASE", "khronos-db")
    azure_cosmos_container_memory: str = os.getenv("AZURE_COSMOS_CONTAINER_MEMORY", "TazasChatHistory")
    azure_cosmos_container_contacts: str = os.getenv("AZURE_COSMOS_CONTAINER_CONTACTS", "TazasContacts")
    azure_cosmos_container_products: str = os.getenv("AZURE_COSMOS_CONTAINER_PRODUCTS", "TazasProducts")

    # AWS DynamoDB (Compatibilidad / Local)
    aws_access_key_id: str = os.getenv("AWS_ACCESS_KEY_ID", "")
    aws_secret_access_key: str = os.getenv("AWS_SECRET_ACCESS_KEY", "")
    aws_default_region: str = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    dynamodb_table_products: str = os.getenv("DYNAMODB_TABLE_PRODUCTS", "TazasProducts")
    dynamodb_table_faq: str = os.getenv("DYNAMODB_TABLE_FAQ", "TazasFAQ")
    dynamodb_table_memory: str = os.getenv("DYNAMODB_TABLE_MEMORY", "TazasChatHistory")
    dynamodb_table_contacts: str = os.getenv("DYNAMODB_TABLE_CONTACTS", "TazasContacts")

    whatsapp_token: str = os.getenv("WHATSAPP_TOKEN", "")
    whatsapp_verify_token: str = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    whatsapp_phone_number_id: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    inventory_api_url: str = os.getenv("INVENTORY_API_URL", "http://localhost:8001/api/v1")

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


def get_settings() -> Settings:
    return Settings()
