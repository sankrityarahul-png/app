"""Synthesize per-scene narration with Deepgram Aura TTS, align scene timestamps, and render final MP4."""

import json
import os
import subprocess
import sys
import wave
from pathlib import Path
import requests

DG_MODEL = "aura-2-thalia-en"
DG_RATE_PER_1K_CHARS = 0.030
SAMPLE_RATE = 24000
GAP_SECONDS = 0.55
TAIL_HOLD_SECONDS = 1.25


def wav_pcm_and_duration(wav_path: Path) -> tuple[bytes, float]:
    """Read raw PCM bytes and compute true duration from byte length (safe for streaming WAV headers)."""
    raw = wav_path.read_bytes()
    # Standard RIFF/WAVE: locate 'data' chunk rather than trusting streaming chunk sizes.
    idx = raw.find(b"data")
    if idx != -1 and idx + 8 <= len(raw):
        pcm = raw[idx + 8 :]
    else:
        with wave.open(str(wav_path), "rb") as w:
            pcm = w.readframes(w.getnframes())
    duration = len(pcm) / float(SAMPLE_RATE * 2)
    return pcm, duration


def synthesize_scene_wav(text: str, out_wav: Path, api_key: str, model: str = DG_MODEL) -> tuple[float, int]:
    url = (
        f"https://api.deepgram.com/v1/speak"
        f"?model={model}&encoding=linear16&sample_rate={SAMPLE_RATE}&container=wav"
    )
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Token {api_key}",
            "Content-Type": "application/json",
        },
        json={"text": text},
        timeout=30,
    )
    resp.raise_for_status()
    out_wav.write_bytes(resp.content)
    chars = int(resp.headers.get("dg-char-count") or len(text))
    _, duration = wav_pcm_and_duration(out_wav)
    return duration, chars


def build_synced_audio(spec_path: Path, voice_model: str = DG_MODEL, reuse_existing: bool = False) -> dict:
    api_key = os.environ.get("DEEPGRAM_API_KEY")
    if not api_key and not reuse_existing:
        raise RuntimeError("DEEPGRAM_API_KEY environment variable is not set.")

    base_dir = spec_path.parent
    audio_dir = base_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    scenes = spec["scenes"]

    total_chars = 0
    cursor = 0.0
    combined_pcm = bytearray()

    for idx, scene in enumerate(scenes):
        wav_path = audio_dir / f"scene_{scene['scene_id']}.wav"
        if reuse_existing and wav_path.exists():
            pcm, dur = wav_pcm_and_duration(wav_path)
            chars = len(scene["narration"])
        else:
            dur, chars = synthesize_scene_wav(scene["narration"], wav_path, api_key, voice_model)
            pcm, _ = wav_pcm_and_duration(wav_path)
        total_chars += chars

        combined_pcm.extend(pcm)
        pad = TAIL_HOLD_SECONDS if idx == len(scenes) - 1 else GAP_SECONDS
        combined_pcm.extend(b"\x00" * (int(SAMPLE_RATE * pad) * 2))

        scene["start_sec"] = round(cursor, 3)
        cursor += dur + pad
        scene["end_sec"] = round(cursor, 3)

    full_wav = audio_dir / "full_narration.wav"
    with wave.open(str(full_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(combined_pcm))

    spec["video_config"]["duration_seconds"] = round(cursor, 3)
    spec_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")

    dg_cost = (total_chars / 1000.0) * DG_RATE_PER_1K_CHARS
    stats = {
        "deepgram_model": voice_model,
        "total_characters": total_chars,
        "total_audio_seconds": round(cursor, 2),
        "deepgram_cost_usd": dg_cost,
        "full_wav": str(full_wav),
    }
    print(json.dumps({"deepgram_usage": stats}, indent=2))
    return stats


def main() -> None:
    args = sys.argv[1:]
    reuse = "--reuse-audio" in args
    pos = [a for a in args if not a.startswith("--")]
    base_dir = Path(pos[0]) if pos else Path(__file__).resolve().parent
    spec_path = base_dir / "video_spec.json"
    build_synced_audio(spec_path, reuse_existing=reuse)
    render_script = base_dir / "render_video.py"
    print(f"Running {render_script}...")
    subprocess.run([sys.executable, str(render_script)], check=True)


if __name__ == "__main__":
    main()
