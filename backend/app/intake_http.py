"""Bound multipart traffic before the parser spools files to disk."""

from starlette.datastructures import Headers
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse


class UploadBodyLimit:
    def __init__(self, app):
        self.app = app
        self.maximum = 101 * 1024**2

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/api/v1/documents" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        rejection = JSONResponse({"detail": "Upload exceeds the 100 MiB file transport limit."}, 413)
        length = Headers(scope=scope).get("content-length")
        if length and length.isdigit() and int(length) > self.maximum:
            return await rejection(scope, receive, send)
        count = 0
        exceeded = False

        async def bounded_receive():
            nonlocal count, exceeded
            message = await receive()
            count += len(message.get("body", b""))
            if count > self.maximum:
                exceeded = True
                # Starlette closes all temporary files on a multipart exception.
                raise MultiPartException("Multipart body exceeds transport limit.")
            return message

        async def bounded_send(message):
            if exceeded:
                if message["type"] == "http.response.start":
                    await rejection(scope, receive, send)
            else:
                await send(message)

        await self.app(scope, bounded_receive, bounded_send)
