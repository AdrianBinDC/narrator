#!/usr/bin/env bash
# demo.sh — Generate a narrator demo MP3 for every supported Kokoro language.
# Usage: ./demo/demo.sh [--port PORT]
set -euo pipefail

PORT="${PORT:-8675}"
BASE="http://localhost:$PORT"
DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"

# ---------------------------------------------------------------------------

narrate() {
  local voice="$1"
  local output="$2"
  local text="$3"

  local tmp
  tmp=$(mktemp /tmp/narrator-demo-XXXXXX.md)
  echo "$text" > "$tmp"

  local resp task_id
  resp=$(curl -s -X POST \
    "$BASE/narrate?voice=$voice&artist=Adrian%27s+DGX+Spark&album=Demo+Reel" \
    -F "file=@$tmp")
  rm -f "$tmp"

  task_id=$(echo "$resp" | jq -r .task_id)
  curl -s "$BASE/narrate/$task_id/stream" | grep -m1 "completed" > /dev/null
  curl -s "$BASE/narrate/$task_id/file" -o "$DEMO_DIR/$output"

  echo "✓ $output"
}

echo "Generating demos against $BASE..."
echo ""

narrate "af_bella"    "demo-en-us.mp3" "Narrator converts markdown files to MP3 audio using Kokoro TTS — a state of the art, open source text to speech engine. Just ping the API with a markdown file and get back a narrated MP3. Fast, async, and GPU accelerated."
narrate "bf_emma"     "demo-en-gb.mp3" "Narrator converts markdown files to MP3 audio using Kokoro TTS — a state of the art, open source text to speech engine. Simply upload a markdown file and receive a narrated MP3 in return."
narrate "ff_siwis"    "demo-fr.mp3"    "Narrateur convertit les fichiers markdown en audio MP3 en utilisant Kokoro TTS. Téléchargez simplement un fichier et recevez un MP3 en retour."
narrate "jf_alpha"    "demo-ja.mp3"    "ナレーターは、マークダウンファイルをMP3音声に変換します。ファイルをアップロードするだけで、すぐに音声ファイルが返ってきます。"
narrate "zf_xiaoxiao" "demo-zh.mp3"    "叙述者使用Kokoro TTS将Markdown文件转换为MP3音频。只需上传文件，即可获得narrated MP3。"
narrate "ef_dora"     "demo-es.mp3"    "Narrator convierte archivos markdown en audio MP3 usando Kokoro TTS. Solo sube un archivo y recibe un MP3 narrado a cambio."
narrate "hf_alpha"    "demo-hi.mp3"    "नैरेटर मार्कडाउन फ़ाइलों को Kokoro TTS का उपयोग करके MP3 ऑडियो में परिवर्तित करता है। बस एक फ़ाइल अपलोड करें और एक narrated MP3 प्राप्त करें।"
narrate "if_sara"     "demo-it.mp3"    "Narrator converte i file markdown in audio MP3 utilizzando Kokoro TTS. Carica semplicemente un file e ricevi un MP3 narrato in cambio."
narrate "pf_dora"     "demo-pt-br.mp3" "O Narrator converte arquivos markdown em áudio MP3 usando o Kokoro TTS. Basta enviar um arquivo e receber um MP3 narrado."

echo ""
echo "Done. Files written to $DEMO_DIR/"
