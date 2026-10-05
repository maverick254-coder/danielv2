# Execution Blueprint: LLM Provider Abstraction (Phase 1)

## 1. Target Folder/File Structure

brain/
  providers/
    base_provider.py
    local_provider.py
    cloud_provider.py
    fallback_provider.py

## 2. Interface Contracts

### base_provider.py
```python
from abc import ABC, abstractmethod

class BaseProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> str:
        """Generate a response from the LLM."""
        pass

    @abstractmethod
    def get_name(self) -> str:
        """Return the provider's name."""
        pass
```

### local_provider.py
```python
from .base_provider import BaseProvider

class LocalProvider(BaseProvider):
    def generate(self, prompt: str, **kwargs) -> str:
        # Implementation for local LLM
        pass

    def get_name(self) -> str:
        return "local"
```

### cloud_provider.py
```python
from .base_provider import BaseProvider

class CloudProvider(BaseProvider):
    def generate(self, prompt: str, **kwargs) -> str:
        # Implementation for cloud LLM (future)
        pass

    def get_name(self) -> str:
        return "cloud"
```

### fallback_provider.py
```python
from .base_provider import BaseProvider
from .local_provider import LocalProvider
from .cloud_provider import CloudProvider

class FallbackProvider(BaseProvider):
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
```

## 3. Migration Plan (No-Break Refactor)
- Add providers/ folder and new provider classes.
- Update orchestrator to use BaseProvider interface (dependency injection or config).
- Default to LocalProvider; FallbackProvider can be used for hybrid logic.
- No disruption to current runtime; swap-in is incremental.

## 4. First Implementation Batch
- Scaffold all provider files with interfaces and docstrings.
- Implement LocalProvider for current local LLM (DeepSeek, Dolphin-Mistral, etc.).
- Stub CloudProvider (future use).
- Implement FallbackProvider logic.
- Integrate with orchestrator (brain/core_intelligence_layer/orchestrator.py).
- Update decision.md with progress/results.

---

Approve to begin coding, or suggest changes.