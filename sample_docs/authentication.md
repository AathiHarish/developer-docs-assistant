---
title: Authentication
version: "2.1"
---

# Authentication

NovaAPI provides security utilities under `novaapi.security` that integrate directly with OpenAPI security schemes.

## Bearer JWT tokens

Use `HTTPBearer` to extract and validate `Authorization: Bearer <token>` headers. Missing or malformed headers automatically yield HTTP `401 Unauthorized` with a `WWW-Authenticate: Bearer` header.

```python
from novaapi import Depends, HTTPException
from novaapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer()

async def current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
) -> dict[str, str]:
    claims = decode_jwt(creds.credentials)
    if claims is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return claims
```

## API key headers

Use `APIKeyHeader(name="X-API-Key")` for machine-to-machine integrations. Compare keys using `secrets.compare_digest()` to prevent timing side-channel attacks.

## OAuth2 password flow

`OAuth2PasswordBearer(tokenUrl="/auth/token")` integrates with Swagger UI's built-in Authorize button. Note that password grants are deprecated for browser apps in favor of Authorization Code with PKCE.
