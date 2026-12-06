"""Re-exportación compatible de get_faq_and_policies hacia las Tools Serverless en Azure Functions."""
from src.application.tools.serverless_tools import get_faq_and_policies

__all__ = ["get_faq_and_policies"]
