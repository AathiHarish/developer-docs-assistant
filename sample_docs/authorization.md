---
title: Authorization and RBAC
version: "2.1"
---

# Authorization and RBAC

After authentication identifies the caller, enforce role-based access control (RBAC) or permission scopes using reusable dependency factories.

## Role guards

Return a dependency callable from a helper function such as `require_role("admin")`. Attach it to an entire router or individual routes.

```python
def require_role(expected: str):
    async def checker(user: dict = Depends(current_user)) -> dict:
        if expected not in user.get("roles", []):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker

@app.delete("/users/{user_id}", dependencies=[Depends(require_role("admin"))])
async def delete_user(user_id: int) -> dict[str, bool]:
    return {"deleted": True}
```

## Scopes

Declare granular OAuth scopes like `items:read` and `items:write` via `Security(get_current_user, scopes=["items:write"])`. NovaAPI automatically propagates declared scopes into the OpenAPI specification.
