from fastapi import Request, HTTPException
from starlette.concurrency import run_in_threadpool
from postgresdb.main_postgres import _safe_db_name
from utils.jwt import JWToken
import functools
import inspect
import re
import hashlib
import json
from models import falseRes

def authentication_decorator(accessToken : JWToken):
    def decorator(childFunc):
        # Build a new signature that hides 'verifiedObj' from FastAPI
        orig_sig = inspect.signature(childFunc)
        filtered_params = [
            p for name, p in orig_sig.parameters.items()
            if name != "verifiedObj"
        ]
        new_sig = orig_sig.replace(parameters=filtered_params)

        @functools.wraps(childFunc)
        async def wrapper( request : Request, *args, **kwargs):
            token = request.headers.get("accesstoken")
            if( token is not None):
                tokenStatus = accessToken.verifyToken(token)
                if(tokenStatus.status == 200):
                    user_id = tokenStatus.anotherValid.get("user_id")
                    lookup = await run_in_threadpool(request.app.state.user_lookup, user_id=user_id) if user_id else None
                    if lookup and lookup.get("status") != 200:
                        raise HTTPException(status_code=503, detail="Account verification is temporarily unavailable.")
                    if not lookup or not lookup.get("anotherValid"):
                        raise HTTPException(status_code=401, detail="Account no longer exists. Please sign in again.")
                    if tokenStatus.anotherValid.get("auth_version", 0) != lookup["anotherValid"].get("auth_version", 0):
                        raise HTTPException(status_code=401, detail="Your password changed. Sign in again.")
                    workspace_id = request.headers.get("x-workspace-id")
                    request.state.database_name = _safe_db_name(tokenStatus.anotherValid["email"])
                    request.state.conversation_id = str(user_id)
                    request.state.workspace_role = "owner"
                    request.state.workspace_id = None
                    request.state.workspace_access = {}
                    if workspace_id:
                        if not re.fullmatch(r"[0-9a-f]{32}", workspace_id):
                            raise HTTPException(status_code=403, detail="Workspace access denied.")
                        try:
                            workspace = await run_in_threadpool(request.app.state.workspace_lookup, workspace_id)
                        except Exception:
                            raise HTTPException(status_code=503, detail="Workspace verification is temporarily unavailable.")
                        member = next(
                            (entry for entry in (workspace or {}).get("members", []) if entry.get("user_id") == user_id),
                            None,
                        )
                        if not member:
                            raise HTTPException(status_code=403, detail="Workspace access denied.")
                        request.state.database_name = workspace["database"]
                        request.state.conversation_id = f"{user_id}:{workspace_id}"
                        request.state.workspace_role = member["role"]
                        request.state.workspace_id = workspace_id
                        request.state.workspace_access = member.get("access") or {}
                        if member["role"] != "owner":
                            # Never replay saved results from a wider grant after permissions change.
                            grant = json.dumps(request.state.workspace_access, sort_keys=True)
                            request.state.conversation_id += ":" + hashlib.sha256(grant.encode()).hexdigest()
                    chat_id = request.headers.get("x-chat-id", "legacy")
                    if chat_id != "legacy" and not re.fullmatch(r"[0-9a-f]{32}", chat_id):
                        raise HTTPException(status_code=400, detail="Invalid chat identifier.")
                    request.state.chat_scope = request.state.conversation_id
                    if chat_id != "legacy":
                        request.state.conversation_id += "#" + chat_id
                    return await childFunc(request=request, *args, **kwargs, verifiedObj = tokenStatus.anotherValid)
                else:
                    if(tokenStatus.status == 565):
                        raise HTTPException(
                            status_code=410,
                            detail="Your access token was authentic but expired translate to /refresh route to ask for a new one with your unexpired refresh token"
                        )
                    elif(tokenStatus.status == 566):
                        raise HTTPException(
                            status_code=401,
                            detail="The access token have been tampered and redirect it to the /login route cause the tampering may lead to data leak and also invalidate the previously create refresh token"
                        )
            else:
                raise HTTPException(
                    status_code=401,
                    detail="No access token found kindly redirect to /login"
                )

        # Override the signature so FastAPI doesn't try to resolve 'verifiedObj'
        wrapper.__signature__ = new_sig
        return wrapper
    return decorator
