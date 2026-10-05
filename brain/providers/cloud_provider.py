from .base_provider import BaseProvider

class CloudProvider(BaseProvider):
    """
    Provider for cloud-based LLMs (future extension).
    """
    def generate(self, prompt: str, **kwargs) -> str:
        # TODO: Implement cloud LLM inference logic
        raise NotImplementedError("CloudProvider.generate not implemented yet.")

    def get_name(self) -> str:
        return "cloud"
