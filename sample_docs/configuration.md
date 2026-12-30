---
title: Configuration
version: "2.1"
---

# Configuration

Load runtime settings from environment variables using `BaseSettings` from `pydantic-settings`. Validate all required values at startup so misconfigurations fail fast.

## Environment variables

Create a typed settings class and cache it with `functools.lru_cache`.

```python
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    api_secret: SecretStr
    debug: bool = False
    log_level: str = "INFO"
```

Always type credentials, tokens, and API keys as `SecretStr` so they are masked as `**********` in logs, repr strings, and exception tracebacks.

## Profiles and overrides

Use separate `.env.dev`, `.env.staging`, and injected container environment variables for production. Environment variables always take precedence over values in `.env` files.
