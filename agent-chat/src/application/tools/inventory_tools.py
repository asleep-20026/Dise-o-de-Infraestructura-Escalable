"""Re-exportación compatible de check_inventory hacia las Tools Serverless en Azure Functions."""
from src.application.tools.serverless_tools import check_inventory

__all__ = ["check_inventory"]
