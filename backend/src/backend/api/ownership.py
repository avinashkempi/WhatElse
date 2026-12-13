"""Browser-held workspace capability, independent of guest review links."""

import hashlib
import re
import secrets

from fastapi import HTTPException, Request, Response


def workspace_key(request: Request, response: Response) -> str:
    key = request.headers.get("x-workspace-key") or request.cookies.get(
        "whatelse_workspace"
    )
    if not key:
        key = secrets.token_hex(32)
        response.set_cookie(
            "whatelse_workspace",
            key,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            max_age=31536000,
        )
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise HTTPException(400, "Invalid workspace key.")
    request.state.owner = hashlib.sha256(key.encode()).hexdigest()
    return key
