from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama
from langchain_openai import AzureChatOpenAI

from src.infrastructure.output.azure_openai_adapter import AzureOpenAIAdapter
from src.providers.config import get_settings


class LLMFactory:
    """Fábrica de LLMs con estrategia FinOps Small-First para clasificación y guardrails."""

    def __init__(self, settings=None):
        self.settings = settings or get_settings()

    def get_llm(self) -> BaseChatModel:
        if self.settings.environment.lower() == "local":
            return ChatOllama(
                base_url=self.settings.ollama_base_url,
                model=self.settings.ollama_model,
                temperature=0.7,
            )
        return AzureOpenAIAdapter().get_llm()

    def get_small_llm(self) -> BaseChatModel:
        """Retorna el modelo ligero (o versión determinista de bajo max_tokens) para nodos auxiliares."""
        if self.settings.environment.lower() == "local":
            return ChatOllama(
                base_url=self.settings.ollama_base_url,
                model=self.settings.ollama_model,
                temperature=0.0,
            )
        small_deployment = self.settings.azure_openai_small_deployment_name
        deployment = small_deployment or self.settings.azure_openai_deployment_name
        return AzureChatOpenAI(
            openai_api_version=self.settings.azure_openai_api_version,
            azure_endpoint=self.settings.azure_openai_endpoint,
            azure_deployment=deployment,
            openai_api_key=self.settings.azure_openai_api_key,
            temperature=0.0,
            max_tokens=64,
        )
