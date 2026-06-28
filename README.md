# Narrator

Convert markdown to narrated MP3 audio using Kokoro TTS. Upload a `.md` file, get back an MP3 download link. Async processing via Redis pub/sub. GPU-accelerated TTS via NVIDIA Container Toolkit.

## Demo

| Language | Sample |
|----------|--------|
| 🇺🇸 American English | [🔊 demo-en-us.mp3](demo/demo-en-us.mp3) |
| 🇬🇧 British English | [🔊 demo-en-gb.mp3](demo/demo-en-gb.mp3) |
| 🇫🇷 French | [🔊 demo-fr.mp3](demo/demo-fr.mp3) |
| 🇯🇵 Japanese | [🔊 demo-ja.mp3](demo/demo-ja.mp3) |
| 🇨🇳 Mandarin Chinese | [🔊 demo-zh.mp3](demo/demo-zh.mp3) |
| 🇪🇸 Spanish | [🔊 demo-es.mp3](demo/demo-es.mp3) |
| 🇮🇳 Hindi | [🔊 demo-hi.mp3](demo/demo-hi.mp3) |
| 🇮🇹 Italian | [🔊 demo-it.mp3](demo/demo-it.mp3) |
| 🇧🇷 Brazilian Portuguese | [🔊 demo-pt-br.mp3](demo/demo-pt-br.mp3) |

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) (20.10+)
- [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html) (optional, for GPU acceleration)
- Tested on NVIDIA DGX Spark (GB10 Grace Blackwell, arm64). GPU acceleration requires an NVIDIA GPU with CUDA support.

## Quick Start

```bash
# Clone
git clone https://github.com/AdrianBinDC/narrator.git && cd narrator

# Run — builds, starts Redis, starts the API, prints the URL
./narrator.sh
# Output: Narrator running at http://localhost:8675

# Optional: bind to a different port
./narrator.sh --port 8080
```

That's it. The server is ready at `http://localhost:8675`.

The container is named `narrator`. To manage it:

```bash
docker stop narrator       # stop the service
docker start narrator      # restart it
docker logs narrator       # view logs
docker logs -f narrator    # tail logs
```

## Example

```bash
# 1. Create a markdown file
echo "This is a test of the narrator service." > hello.md

# 2. Upload — returns task_id instantly
RESP=$(curl -s -X POST "http://localhost:8675/narrate?voice=af_bella&artist=Narrator&album=My+Notes" \
  -F "file=@hello.md")
TASK_ID=$(echo "$RESP" | jq -r .task_id)

# 3. Stream — blocks until complete, then prints the MP3 URL
curl -s http://localhost:8675/narrate/$TASK_ID/stream | grep -m1 "completed"
# Output: data: {"status": "completed", "url": "/narrate/.../file", "elapsed": 0.32}

# 4. Download the MP3
curl -s http://localhost:8675/narrate/$TASK_ID/file -o output.mp3
```

## Voices

Narrator uses American English (`lang_code="a"`). Available voice IDs:

**Female**
| Voice ID | Name |
|----------|------|
| `af_bella` | Bella (default) |
| `af_heart` | Heart |
| `af_alloy` | Alloy |
| `af_aoede` | Aoede |
| `af_jessica` | Jessica |
| `af_kore` | Kore |
| `af_nicole` | Nicole |
| `af_nova` | Nova |
| `af_river` | River |
| `af_sarah` | Sarah |
| `af_sky` | Sky |

**Male**
| Voice ID | Name |
|----------|------|
| `am_adam` | Adam |
| `am_echo` | Echo |
| `am_eric` | Eric |
| `am_fenrir` | Fenrir |
| `am_liam` | Liam |
| `am_michael` | Michael |
| `am_onyx` | Onyx |
| `am_puck` | Puck |
| `am_santa` | Santa |

For the full voice list including British English and other languages, see [VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) on HuggingFace.

## API

| Method | Path | Description |
|--------|------|-------------|
| POST | `/narrate` | Upload markdown → returns `{task_id}` immediately |
| GET | `/narrate/{id}/stream` | SSE stream — blocks until task completes |
| GET | `/narrate/{id}/file` | Download the generated MP3 |
| GET | `/health` | Health check |

### POST /narrate parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `file` | _(required)_ | Markdown file (`.md`) |
| `voice` | `af_bella` | Kokoro voice ID |
| `speed` | `1.0` | Playback speed (0.5–2.0) |
| `artist` | `Narrator` | ID3 artist tag |
| `album` | _(none)_ | ID3 album tag |

### POST /narrate response

```json
{
  "task_id": "uuid",
  "status": "pending",
  "stream": "/narrate/{id}/stream",
  "file": "/narrate/{id}/file"
}
```

## Architecture

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant Redis
    participant Worker

    Client->>API: POST /narrate (markdown file)
    API-->>Client: task_id (instant)
    API->>Redis: publish task
    Redis->>Worker: dispatch
    Worker->>Worker: strip markdown → Kokoro TTS → ffmpeg encode
    Worker->>Redis: publish completed
    Client->>API: GET /narrate/{id}/stream (SSE)
    Redis-->>API: completed event
    API-->>Client: event: complete + MP3 URL
    Client->>API: GET /narrate/{id}/file
    API-->>Client: output.mp3
```

- Upload returns `task_id` immediately — no blocking
- SSE stream waits for completion (no polling)
- Download MP3 from `/narrate/{id}/file` after completion
- In-memory task store + Redis pub/sub, no databases to manage
