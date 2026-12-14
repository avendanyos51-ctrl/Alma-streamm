import os
from aiohttp import web
from pyrogram import Client

API_ID = int(os.environ["API_ID"].strip())
API_HASH = os.environ["API_HASH"].strip()
BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
CHANNEL_ID = int(os.environ["CHANNEL_ID"].strip())

app_client = Client(
    "alma_proxy_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)

routes = web.RouteTableDef()

@routes.get("/")
async def health(request):
    return web.Response(text="ALMA Proxy Running")

@routes.get("/stream/{message_id}")
async def stream_video(request):
    msg_id_raw = request.match_info["message_id"].strip()
    try:
        msg_id = int(msg_id_raw)
    except ValueError:
        return web.Response(status=400, text="Invalid message ID")

    msg = await app_client.get_messages(CHANNEL_ID, msg_id)
    media = msg.video or msg.document if msg else None
    if not media:
        return web.Response(status=404, text="Message or video not found")

    file_size = media.file_size or 0
    mime_type = getattr(media, "mime_type", None) or "video/mp4"
    range_header = request.headers.get("Range")

    start = 0
    end = file_size - 1 if file_size > 0 else None
    status = 200
    headers = {
        "Content-Type": mime_type,
        "Accept-Ranges": "bytes",
        "Access-Control-Allow-Origin": "*",
    }

    if range_header and file_size > 0 and range_header.startswith("bytes="):
        parts = range_header.replace("bytes=", "").split("-")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
        end = min(end, file_size - 1)
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        headers["Content-Length"] = str(end - start + 1)
    elif file_size > 0:
        headers["Content-Length"] = str(file_size)

    resp = web.StreamResponse(status=status, headers=headers)
    await resp.prepare(request)

    offset = start
    limit = (end - start + 1) if (end is not None and file_size > 0) else None
    sent = 0

    async for chunk in app_client.stream_media(msg, offset=offset):
        if limit is not None:
            remaining = limit - sent
            if remaining <= 0:
                break
            if len(chunk) > remaining:
                chunk = chunk[:remaining]
        await resp.write(chunk)
        sent += len(chunk)

    await resp.write_eof()
    return resp

app = web.Application()
app.add_routes(routes)

async def on_startup(app):
    await app_client.start()

async def on_cleanup(app):
    await app_client.stop()

app.on_startup.append(on_startup)
app.on_cleanup.append(on_cleanup)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    web.run_app(app, host="0.0.0.0", port=port)
