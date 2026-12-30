---
title: File Uploads
version: "2.1"
---

# File Uploads

Handle multipart file uploads safely using `UploadFile`, which spools files exceeding 1 MB to disk instead of consuming RAM.

## Uploading single and multiple files

Validate `content_type`, allowed extensions, and maximum byte size before storing uploaded files. Always sanitize filenames using `pathlib.Path(name).name` or generate a UUID filename to prevent path traversal attacks.

```python
from uuid import uuid4
from novaapi import HTTPException, UploadFile

ALLOWED_TYPES = {"image/png", "image/jpeg", "application/pdf"}

@app.post("/uploads")
async def upload_file(file: UploadFile) -> dict[str, str]:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported media type")
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB limit")
    key = f"{uuid4().hex}.bin"
    await storage.put(key, data)
    return {"key": key}
```
