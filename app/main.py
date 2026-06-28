"""FastAPI application with async narrate endpoint + SSE streaming."""
import asyncio
import json
import os
import threading
import time
import uuid

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from loguru import logger

from app import redis_client
from app.tasks import store

app = FastAPI(title="Narrator", description="Convert markdown to narrated MP3")

TASKS_DIR = "/tmp/narrator-tasks"
os.makedirs(TASKS_DIR, exist_ok=True)


@app.on_event("startup")
def startup():
    """Start the background worker thread."""
    try:
        redis_client.init()
        redis_client.get_client().ping()
        t = threading.Thread(target=_worker_loop, daemon=True, name="worker")
        t.start()
        logger.info("Worker thread started")
    except Exception as e:
        logger.warning(f"Worker failed to start (Redis not available?): {e}")

def _worker_loop():
    """Main worker loop: subscribe to dispatch channel, process tasks."""
    pubsub = redis_client.subscribe("narrator:tasks:start")
    logger.info("Worker subscribed to dispatch channel")
    try:
        for message in pubsub.listen():
            if message["type"] == "message":
                try:
                    raw = message["data"]
                    if isinstance(raw, int):
                        continue
                    if isinstance(raw, bytes):
                        raw = raw.decode("utf-8")
                    if not isinstance(raw, str):
                        continue
                    data = json.loads(raw)
                    if isinstance(data, str):
                        try:
                            data = json.loads(data)
                        except json.JSONDecodeError:
                            data = json.loads(raw)
                    _process_task(data["task_id"], data)
                except Exception:
                    logger.exception("Worker loop error")
    except KeyboardInterrupt:
        pass
    finally:
        pubsub.close()


def _process_task(task_id: str, data: dict) -> None:
    """Process a single narrate task: strip → TTS → encode → save → publish."""
    task = store.get(task_id)
    if task is None:
        logger.warning(f"[{task_id}] Not found in store")
        return

    voice = data.get("voice", task.voice)
    speed = data.get("speed", task.speed)
    title = data.get("title", task.title)
    artist = data.get("artist", "Narrator")
    album = data.get("album")

    start = time.time()
    store.set_status(task_id, "processing")
    redis_client.publish(task_id, {"status": "processing"})

    try:
        from app.audio import encode_mp3, strip_markdown
        from app.tts import generate

        plain_text = strip_markdown(task.text)
        logger.info(f"[{task_id}] Stripped: {len(plain_text)} chars")

        sample_rate, audio_array = generate(plain_text, voice=voice, speed=speed)
        logger.info(f"[{task_id}] TTS: {len(audio_array)} samples")

        mp3_bytes = encode_mp3(audio_array, sample_rate, title, f"Narrated {title}", artist=artist, album=album)
        logger.info(f"[{task_id}] Encoding: {len(mp3_bytes)} bytes")

        task_dir = f"/tmp/narrator-tasks/{task_id}"
        os.makedirs(task_dir, exist_ok=True)
        mp3_path = f"{task_dir}/output.mp3"
        with open(mp3_path, "wb") as f:
            f.write(mp3_bytes)

        elapsed = time.time() - start
        store.set_completed(task_id, mp3_path)
        redis_client.publish(task_id, {
            "status": "completed",
            "url": f"/narrate/{task_id}/file",
            "elapsed": elapsed,
        })
        logger.info(f"[{task_id}] Done: {elapsed:.1f}s")

    except Exception as e:
        logger.exception(f"[{task_id}] Failed")
        elapsed = time.time() - start
        store.set_failed(task_id, str(e))
        redis_client.publish(task_id, {
            "status": "failed",
            "error": str(e),
            "elapsed": elapsed,
        })


@app.post("/narrate")
async def narrate(
    file: UploadFile = File(...),
    voice: str = Query("af_bella", description="Kokoro voice ID"),
    speed: float = Query(1.0, ge=0.5, le=2.0, description="Playback speed"),
    artist: str = Query("Narrator", description="ID3 artist tag"),
    album: str | None = Query(None, description="ID3 album tag"),
):
    """Upload a markdown file. Returns task_id immediately — no blocking."""
    if not file.filename or not file.filename.endswith(".md"):
        raise HTTPException(status_code=400, detail="File must be a .md markdown file")

    try:
        content = await file.read()
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File is not valid UTF-8 text")

    if not text.strip():
        raise HTTPException(status_code=400, detail="File is empty")

    task_id = str(uuid.uuid4())
    title = os.path.splitext(file.filename)[0]

    store.create(task_id, text, voice, speed, title)

    redis_client.publish(task_id, {
        "task_id": task_id,
        "voice": voice,
        "speed": speed,
        "title": title,
        "artist": artist,
        "album": album,
    })
    redis_client.publish("narrator:tasks:start", json.dumps({
        "task_id": task_id,
        "voice": voice,
        "speed": speed,
        "title": title,
        "artist": artist,
        "album": album,
    }))

    logger.info(f"[{task_id}] Queued: voice={voice} speed={speed}")
    return {
        "task_id": task_id,
        "status": "pending",
        "stream": f"/narrate/{task_id}/stream",
        "file": f"/narrate/{task_id}/file",
    }


def _redis_listener(task_id: str, event_queue: asyncio.Queue) -> None:
    """Background thread that listens on Redis and pushes events to queue."""
    pubsub = redis_client.subscribe(task_id)
    try:
        for message in pubsub.listen():
            if message["type"] == "message":
                event_queue.put_nowait(message["data"])
    finally:
        pubsub.close()


async def _sse_generator(task_id: str):
    """Yield SSE events by listening on Redis in a background thread."""
    task = store.get(task_id)

    yield f"event: connected\ndata: {{\"task_id\": \"{task_id}\"}}\n\n"

    if task is not None and task.status in ("completed", "failed"):
        payload = {"status": task.status}
        if task.status == "completed":
            payload["url"] = f"/narrate/{task_id}/file"
        if task.status == "failed" and task.error:
            payload["error"] = task.error
        yield f"event: {task.status}\ndata: {json.dumps(payload)}\n\n"
        return

    event_queue = asyncio.Queue()
    listener_thread = threading.Thread(
        target=_redis_listener,
        args=(task_id, event_queue),
        daemon=True,
    )
    listener_thread.start()

    try:
        while True:
            try:
                data = await asyncio.wait_for(event_queue.get(), timeout=30.0)
            except asyncio.TimeoutError:
                yield "event: heartbeat\ndata: {\"status\": \"waiting\"}\n\n"
                continue

            event_data = json.loads(data)
            status = event_data.get("status", "unknown")

            if status == "completed":
                yield f"event: complete\ndata: {json.dumps(event_data)}\n\n"
                break
            elif status == "failed":
                yield f"event: error\ndata: {json.dumps(event_data)}\n\n"
                break
            else:
                yield f"event: progress\ndata: {json.dumps(event_data)}\n\n"
    finally:
        listener_thread.join(timeout=2)


@app.get("/narrate/{task_id}/stream")
async def stream(task_id: str):
    """Server-Sent Events stream.

    Subscribe to receive real-time updates.
    When the task is complete, the event contains the MP3 download URL.
    """
    task = store.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    return StreamingResponse(
        _sse_generator(task_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/narrate/{task_id}/file")
async def download_file(task_id: str):
    """Download the generated MP3 file."""
    task = store.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    if task.status != "completed" or not task.mp3_path:
        if task.status == "failed":
            raise HTTPException(status_code=400, detail=task.error or "Task failed")
        raise HTTPException(status_code=400, detail=f"Task is {task.status}, not completed")

    if not os.path.exists(task.mp3_path):
        raise HTTPException(status_code=404, detail="MP3 file not found")

    return FileResponse(
        task.mp3_path,
        media_type="audio/mpeg",
        filename=f"{task.title}.mp3",
    )


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok"}
