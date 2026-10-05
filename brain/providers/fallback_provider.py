from .base_provider import BaseProvider
from .local_provider import LocalProvider
from .cloud_provider import CloudProvider

class FallbackProvider(BaseProvider):
    """
    Provider that tries local first, then cloud as fallback.
    """
    def __init__(self):
        self.local = LocalProvider()
        self.cloud = CloudProvider()

    def generate(self, prompt: str, **kwargs) -> str:
        try:
            return self.local.generate(prompt, **kwargs)
        except Exception:
            return self.cloud.generate(prompt, **kwargs)

    def get_name(self) -> str:
        return "fallback"
