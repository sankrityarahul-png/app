"""Lightweight pure-Python Deepgram Aura TTS & scene-timing builder (zero av/PIL/numpy bloat).

Safe for Vercel serverless functions and local Uvicorn alike.
"""

from __future__ import annotations

import array
import json
import os
import wave
from pathlib import Path
from typing import Any

import requests

TARGET_MAX_SEC = 59.5
SAMPLE_RATE = 16000  # Clean voice quality & compact (~1.8 MB/min WAV, well under Vercel 4.5 MB limit)
GAP_SEC = 0.45
TAIL_HOLD_SEC = 0.55

DG_RATES = {
    "aura-2-thalia-en": 0.030,
    "aura-2-apollo-en": 0.030,
    "aura-asteria-en": 0.015,
    "aura-orion-en": 0.015,
    "aura-luna-en": 0.015,
}


def _extract_pcm16(wav_bytes: bytes) -> tuple[bytes, float]:
    """Extract raw 16-bit mono PCM samples from a Deepgram WAV response."""
    idx = wav_bytes.find(b"data")
    if idx != -1 and idx + 8 <= len(wav_bytes):
        data_len = int.from_bytes(wav_bytes[idx + 4 : idx + 8], "little", signed=False)
        pcm = wav_bytes[idx + 8 : idx + 8 + data_len] if data_len > 0 else wav_bytes[idx + 8 :]
    else:
        pcm = wav_bytes
    if len(pcm) % 2 == 1:
        pcm = pcm[:-1]
    return pcm, len(pcm) / float(SAMPLE_RATE * 2)


def _resample_linear_pcm16(pcm: bytes, speed: float) -> tuple[bytes, float]:
    """Pure-Python tempo adjustment fallback when a clip exceeds its equal slot."""
    if abs(speed - 1.0) < 0.02 or len(pcm) < 4:
        return pcm, len(pcm) / float(SAMPLE_RATE * 2)
    src = array.array("h")
    src.frombytes(pcm)
    n_in = len(src)
    n_out = max(1, int(round(n_in / speed)))
    out = array.array("h", [0]) * n_out
    last = n_in - 1
    for i in range(n_out):
        pos = i * speed
        lo = int(pos)
        if lo >= last:
            out[i] = src[last]
        else:
            frac = pos - lo
            out[i] = int(src[lo] + (src[lo + 1] - src[lo]) * frac)
    b = out.tobytes()
    return b, len(b) / float(SAMPLE_RATE * 2)


def synthesize_audio_only(
    spec: dict[str, Any],
    out_dir: Path,
    *,
    deepgram_api_key: str | None = None,
    voice_model: str = "aura-2-thalia-en",
    use_tts: bool = True,
) -> dict[str, Any]:
    """Build synchronized voice WAV + exact scene timestamps in pure Python (~2-4s)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    scenes = spec.get("scenes") or []
    if not scenes:
        raise ValueError("Script has no scenes.")
    dg_key = deepgram_api_key or os.environ.get("DEEPGRAM_API_KEY")
    dg_stats: dict[str, Any] = {
        "used": False,
        "model": voice_model,
        "characters": 0,
        "cost_usd": 0.0,
        "tempo_speed": 1.0,
    }
    audio_path: Path | None = None

    if use_tts and dg_key:
        adir = out_dir / "audio"
        adir.mkdir(parents=True, exist_ok=True)
        raw_clips: list[tuple[dict[str, Any], bytes, float]] = []
        total_chars = 0
        for sc in scenes:
            url = (
                f"https://api.deepgram.com/v1/speak?model={voice_model}"
                f"&encoding=linear16&sample_rate={SAMPLE_RATE}&container=wav"
            )
            r = requests.post(
                url,
                headers={
                    "Authorization": f"Token {dg_key}",
                    "Content-Type": "application/json",
                    "Connection": "close",
                },
                json={"text": sc["narration"]},
                timeout=(10, 25),
            )
            r.raise_for_status()
            total_chars += int(r.headers.get("dg-char-count") or len(sc["narration"]))
            pcm, dur = _extract_pcm16(r.content)
            raw_clips.append((sc, pcm, dur))

        target_max = max(15.0, min(120.0, float(spec.get("target_duration_sec") or TARGET_MAX_SEC)))
        raw_speech = sum(d for _, _, d in raw_clips)
        cursor = 0.0
        combined = bytearray()

        if spec.get("equal_slots") and raw_clips:
            slot_sec = target_max / float(len(raw_clips))
            slot_bytes = int(round(slot_sec * SAMPLE_RATE)) * 2
            lead_bytes = int(round(0.22 * SAMPLE_RATE)) * 2
            max_clip = max(1.5, slot_sec - 0.55)
            speeds = []
            for sc, pcm, raw_d in raw_clips:
                sc_speed = 1.0 if raw_d <= max_clip else min(1.25, raw_d / max_clip)
                speeds.append(sc_speed)
                stretched, dur = _resample_linear_pcm16(pcm, sc_speed)
                buf = bytearray(slot_bytes)
                usable = min(len(stretched), max(0, slot_bytes - lead_bytes))
                buf[lead_bytes : lead_bytes + usable] = stretched[:usable]
                combined.extend(buf)
                sc["start_sec"] = round(cursor, 3)
                sc["audio_sec"] = round(dur, 3)
                cursor += slot_sec
                sc["end_sec"] = round(cursor, 3)
            speed = sum(speeds) / max(1, len(speeds))
        else:
            pad_total = GAP_SEC * max(0, len(raw_clips) - 1) + TAIL_HOLD_SEC
            max_speech = max(5.0, (target_max + 4.5) - pad_total)
            speed = 1.0 if raw_speech <= max_speech else min(1.20, raw_speech / max_speech)
            for idx, (sc, pcm, _) in enumerate(raw_clips):
                stretched, dur = _resample_linear_pcm16(pcm, speed)
                combined.extend(stretched)
                pad = TAIL_HOLD_SEC if idx == len(raw_clips) - 1 else GAP_SEC
                combined.extend(b"\x00" * (int(SAMPLE_RATE * pad) * 2))
                sc["start_sec"] = round(cursor, 3)
                sc["audio_sec"] = round(dur, 3)
                cursor += dur + pad
                sc["end_sec"] = round(cursor, 3)

        audio_path = adir / "full.wav"
        with wave.open(str(audio_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(bytes(combined))

        rate = DG_RATES.get(voice_model, 0.030)
        dg_stats = {
            "used": True,
            "model": voice_model,
            "characters": total_chars,
            "raw_speech_sec": round(raw_speech, 2),
            "tempo_speed": round(speed, 3),
            "cost_usd": round((total_chars / 1000.0) * rate, 6),
        }
        total_dur = cursor
    else:
        target_sec = float(spec.get("target_duration_sec") or 60.0)
        per_scene = target_sec / max(1, len(scenes))
        cursor = 0.0
        for sc in scenes:
            sc["start_sec"] = round(cursor, 3)
            cursor += per_scene
            sc["end_sec"] = round(cursor, 3)
        total_dur = cursor

    spec["duration_seconds"] = round(total_dur, 3)
    (out_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "mode": "canvas_live",
        "has_audio": bool(audio_path and audio_path.exists()),
        "duration_seconds": round(total_dur, 2),
        "deepgram": dg_stats,
    }
