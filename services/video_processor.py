import asyncio
import logging
import shutil
import time
from pathlib import Path
from typing import Optional

from services.job_manager import JobCancelled
from services.media_info import ffprobe, MediaInfo
from utils.progress import ProgressTracker

log = logging.getLogger(__name__)


async def _run(
    cmd: list[str],
    duration: float = 0.0,
    tracker: Optional[ProgressTracker] = None,
    cancel_event: Optional[asyncio.Event] = None,
) -> None:
    # Add -progress pipe:1 for real-time FFmpeg progress
    if "-progress" not in cmd:
        full_cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    else:
        full_cmd = cmd

    log.info("ffmpeg: %s", " ".join(full_cmd))

    proc = await asyncio.create_subprocess_exec(
        *full_cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    if tracker and tracker.proc is None:
        tracker.proc = proc
    if cancel_event and tracker:
        tracker.cancel_event = cancel_event

    stderr_chunks: list[bytes] = []

    async def read_stderr():
        assert proc.stderr is not None
        while True:
            chunk = await proc.stderr.read(4096)
            if not chunk:
                break
            stderr_chunks.append(chunk)

    stderr_task = asyncio.create_task(read_stderr())
    cancel_task = asyncio.create_task(cancel_event.wait()) if cancel_event else None

    out_time_sec = 0.0
    speed_factor: Optional[float] = None
    start_wall = time.monotonic()

    try:
        assert proc.stdout is not None
        while True:
            if cancel_event and cancel_event.is_set():
                raise JobCancelled("Cancelled during processing")

            line = await proc.stdout.readline()
            if not line:
                break
            text = line.decode(errors="ignore").strip()
            if "=" not in text:
                continue
            k, v = text.split("=", 1)

            if k in ("out_time_us", "out_time_ms"):
                try:
                    val = int(v)
                    # out_time_us is microseconds; out_time_ms is also often microseconds/milliseconds
                    out_time_sec = val / 1_000_000.0 if k == "out_time_us" else val / 1000.0
                    if duration > 0 and out_time_sec > duration:
                        out_time_sec = duration
                except ValueError:
                    pass
            elif k == "out_time":
                try:
                    h, m, s = v.split(":")
                    out_time_sec = int(h) * 3600 + int(m) * 60 + float(s)
                except Exception:
                    pass
            elif k == "speed":
                if v.endswith("x"):
                    try:
                        speed_factor = float(v[:-1])
                    except ValueError:
                        pass

            if tracker and duration > 0:
                if speed_factor is None:
                    elapsed = max(0.1, time.monotonic() - start_wall)
                    speed_factor = out_time_sec / elapsed if out_time_sec > 0 else None
                tracker.update_processing(out_time_sec, duration, speed_factor)

        rc = await proc.wait()
        await stderr_task
        if cancel_event and cancel_event.is_set():
            raise JobCancelled("Cancelled during processing")
        if rc != 0:
            err_txt = b"".join(stderr_chunks).decode(errors="ignore")[-400:]
            raise RuntimeError(f"ffmpeg failed: {err_txt}")
        if tracker and duration > 0:
            tracker.percent = 100.0
    finally:
        if cancel_task:
            cancel_task.cancel()
        if proc.returncode is None:
            try:
                proc.kill()
            except Exception:
                pass
        if tracker:
            tracker.proc = None


# 1. Remove audio & subtitles
async def remove_audio_subs(src: Path, out: Path, info: MediaInfo, progress=None,
                            tracker=None, cancel_event=None) -> Path:
    await _run(
        ["ffmpeg", "-y", "-i", str(src), "-map", "0:v:0", "-c:v", "copy", "-an", "-sn", str(out)],
        duration=info.duration, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 2. Extract audio
async def extract_audio(src: Path, out: Path, info: MediaInfo, progress=None,
                        tracker=None, cancel_event=None, codec: str = "mp3",
                        bitrate: str = "192k") -> Path:
    codec_map = {
        "mp3": ["-c:a", "libmp3lame"],
        "aac": ["-c:a", "aac"],
        "wav": ["-c:a", "pcm_s16le"],
        "flac": ["-c:a", "flac"],
        "opus": ["-c:a", "libopus"],
        "ogg": ["-c:a", "libvorbis"],
        "m4a": ["-c:a", "aac"],
        "ac3": ["-c:a", "ac3"],
        "wma": ["-c:a", "wmav2"],
    }[codec]
    args = ["ffmpeg", "-y", "-i", str(src), "-vn", *codec_map]
    if codec not in ("wav", "flac"):
        args += ["-b:a", bitrate]
    args.append(str(out))
    await _run(args, duration=info.duration, tracker=tracker, cancel_event=cancel_event)
    return out


# 3. Caption editor
async def caption_editor(src: Path, out: Path, info: MediaInfo, progress=None, tracker=None, cancel_event=None) -> Path:
    shutil.copy2(src, out)
    return out


# 4. Trimmer
async def trimmer(src: Path, out: Path, info: MediaInfo, progress=None,
                  tracker=None, cancel_event=None, start: float = 0, end: Optional[float] = None) -> Path:
    end = end or info.duration
    dur = max(0.1, end - start)
    await _run(
        ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(src),
         "-c", "copy", "-avoid_negative_ts", "make_zero", str(out)],
        duration=dur, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 5. Merger
async def merger(parts: list[Path], out: Path, progress=None, tracker=None, cancel_event=None) -> Path:
    list_file = out.parent / "concat.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in parts))
    await _run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
         "-c", "copy", "-avoid_negative_ts", "make_zero", str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 6. Mute audio
async def mute(src: Path, out: Path, info: MediaInfo, progress=None, tracker=None, cancel_event=None) -> Path:
    await _run(
        ["ffmpeg", "-y", "-i", str(src), "-c:v", "copy", "-an", str(out)],
        duration=info.duration, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 7. Video + audio merger
async def video_audio_merge(video: Path, audio: Path, out: Path, progress=None, tracker=None, cancel_event=None) -> Path:
    await _run(
        ["ffmpeg", "-y", "-i", str(video), "-i", str(audio),
         "-c:v", "copy", "-c:a", "aac", "-shortest", str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 8. Video + subtitle merger
async def video_subtitle_merge(video: Path, subtitle: Path, out: Path, progress=None, tracker=None, cancel_event=None) -> Path:
    ext = out.suffix.lower()
    codec = ["-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text"] if ext == ".mp4" else ["-c:v", "copy", "-c:a", "copy", "-c:s", "srt"]
    await _run(
        ["ffmpeg", "-y", "-i", str(video), "-i", str(subtitle), "-map", "0", "-map", "1", *codec, str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 9. Video to GIF
async def to_gif(src: Path, out: Path, info: MediaInfo, progress=None,
                 tracker=None, cancel_event=None, start: float = 0, duration: float = 10,
                 fps: int = 12, width: int = 480) -> Path:
    dur = min(duration, info.duration - start) if info.duration else duration
    await _run(
        ["ffmpeg", "-y", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", str(src),
         "-vf", f"fps={fps},scale={width}:-1:flags=lanczos", "-loop", "0", str(out)],
        duration=dur, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 10. Splitter
async def splitter(src: Path, out_dir: Path, info: MediaInfo, progress=None,
                   tracker=None, cancel_event=None, parts: int = 2) -> list[Path]:
    parts = max(2, parts)
    seg = info.duration / parts
    outputs = []
    for i in range(parts):
        if cancel_event and cancel_event.is_set():
            raise JobCancelled("Cancelled during split")
        start = i * seg
        out = out_dir / f"part_{i + 1}{src.suffix}"
        await _run(
            ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{seg:.3f}", "-i", str(src),
             "-c", "copy", "-avoid_negative_ts", "make_zero", str(out)],
            duration=seg, tracker=tracker, cancel_event=cancel_event,
        )
        outputs.append(out)
    return outputs


# 11. Screenshot
async def screenshot(src: Path, out: Path, info: MediaInfo, progress=None, tracker=None, cancel_event=None) -> Path:
    ts = max(0.5, info.duration * 0.1)
    await _run(
        ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 12. Manual screenshot
async def manual_screenshot(src: Path, out: Path, info: MediaInfo, progress=None,
                            tracker=None, cancel_event=None, ts: float = 0) -> Path:
    ts = max(0.0, min(ts, max(0.0, info.duration - 0.1)))
    await _run(
        ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 13. Sample
async def sample(src: Path, out: Path, info: MediaInfo, progress=None,
                 tracker=None, cancel_event=None, duration: float = 15) -> Path:
    dur = min(duration, info.duration) if info.duration else duration
    await _run(
        ["ffmpeg", "-y", "-i", str(src), "-t", f"{dur:.2f}", "-c", "copy", str(out)],
        duration=dur, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# 15. Optimizer (fast preset)
async def optimizer(src: Path, out: Path, info: MediaInfo, progress=None,
                    tracker=None, cancel_event=None, crf: int = 23, max_height: int = 720) -> Path:
    vf = f"scale=-2:'min(ih,{max_height})'" if max_height else None
    args = [
        "ffmpeg", "-y", "-i", str(src),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
    ]
    if vf:
        args += ["-vf", vf]
    args.append(str(out))
    await _run(args, duration=info.duration, tracker=tracker, cancel_event=cancel_event)
    return out


# 16. Converter (fast preset)
CONTAINER_CODECS = {
    ".mp4":  ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac"],
    ".mkv":  ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac"],
    ".ts":   ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac"],
    ".avi":  ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "libmp3lame"],
    ".m4v":  ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac"],
}


async def convert(src: Path, out: Path, info: MediaInfo, progress=None,
                  tracker=None, cancel_event=None) -> Path:
    ext = out.suffix.lower()
    codecs = CONTAINER_CODECS.get(ext, ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac"])
    args = ["ffmpeg", "-y", "-i", str(src), *codecs]
    if ext in (".mp4", ".m4v"):
        args += ["-movflags", "+faststart"]
    args.append(str(out))
    await _run(args, duration=info.duration, tracker=tracker, cancel_event=cancel_event)
    return out


# 17. Renamer
async def renamer(src: Path, out: Path, info: MediaInfo, progress=None, tracker=None, cancel_event=None) -> Path:
    shutil.copy2(src, out)
    return out


# 18. Media info
async def media_info(src: Path) -> MediaInfo:
    return await ffprobe(src)


# 19. Archive creator
async def archive(src_files: list[Path], out_zip: Path, progress=None, tracker=None, cancel_event=None) -> Path:
    import zipfile
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in src_files:
            zf.write(f, arcname=f.name)
    return out_zip

# ---------- Thumbnail / Cover extraction ----------

async def extract_embedded_thumbnail(src: Path, out: Path, info: MediaInfo, progress=None,
                                     tracker=None, cancel_event=None) -> Path:
    """Extract the video's own attached cover/thumbnail."""
    await _run(
        ["ffmpeg", "-y", "-i", str(src), "-map", "0:v:0", "-frames:v", "1",
         "-q:v", "2", str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


async def pick_video_cover(src: Path, out: Path, info: MediaInfo, progress=None,
                           tracker=None, cancel_event=None, ts: float = 1.0) -> Path:
    """Grab a frame from the video at a timestamp as a cover image."""
    ts = max(0.0, min(ts, max(0.0, info.duration - 0.1)))
    await _run(
        ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(src), "-frames:v", "1",
         "-q:v", "2", str(out)],
        duration=0, tracker=tracker, cancel_event=cancel_event,
    )
    return out


# ---------- Metadata editor ----------

async def metadata_edit(src: Path, out: Path, info: MediaInfo, progress=None,
                        tracker=None, cancel_event=None,
                        title: str = "", artist: str = "", comment: str = "") -> Path:
    args = ["ffmpeg", "-y", "-i", str(src), "-c", "copy"]
    if title:
        args += ["-metadata", f"title={title}"]
    if artist:
        args += ["-metadata", f"artist={artist}"]
    if comment:
        args += ["-metadata", f"comment={comment}"]
    args += ["-movflags", "+faststart", str(out)]
    await _run(args, duration=0, tracker=tracker, cancel_event=cancel_event)
    return out


# ---------- Stream mapper / remover / extractor ----------

async def list_streams(src: Path) -> list[dict]:
    cmd = ["ffprobe", "-v", "error", "-print_format", "json",
           "-show_streams", str(src)]
    import json
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, _ = await proc.communicate()
    data = json.loads(out.decode())
    result = []
    for s in data.get("streams", []):
        result.append({
            "index": s.get("index", 0),
            "type": s.get("codec_type", "unknown"),
            "codec": s.get("codec_name", ""),
            "lang": (s.get("tags") or {}).get("language", "None"),
            "channels": s.get("channels"),
            "width": s.get("width"),
            "height": s.get("height"),
        })
    return result


async def remove_streams(src: Path, out: Path, info: MediaInfo, remove_indices: list[int],
                         progress=None, tracker=None, cancel_event=None) -> Path:
    """Remove given stream indices; keep the rest."""
    import json
    # Probe all stream indices
    cmd = ["ffprobe", "-v", "error", "-print_format", "json",
           "-show_streams", str(src)]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out_bytes, _ = await proc.communicate()
    streams = json.loads(out_bytes.decode()).get("streams", [])
    keep = [s["index"] for s in streams if s["index"] not in remove_indices]

    args = ["ffmpeg", "-y", "-i", str(src)]
    for idx in keep:
        args += ["-map", f"0:{idx}"]
    args += ["-c", "copy", str(out)]
    await _run(args, duration=0, tracker=tracker, cancel_event=cancel_event)
    return out


async def extract_stream(src: Path, out: Path, info: MediaInfo, stream_index: int,
                         progress=None, tracker=None, cancel_event=None) -> Path:
    """Extract a single stream to its own file."""
    ext = out.suffix.lower()
    if ext in (".mp3", ".aac", ".m4a", ".ogg", ".opus", ".wav", ".flac"):
        codec_map = {
            ".mp3": ["-c:a", "libmp3lame", "-b:a", "192k"],
            ".aac": ["-c:a", "aac", "-b:a", "192k"],
            ".m4a": ["-c:a", "aac", "-b:a", "192k"],
            ".ogg": ["-c:a", "libvorbis", "-b:a", "192k"],
            ".opus": ["-c:a", "libopus", "-b:a", "128k"],
            ".wav": ["-c:a", "pcm_s16le"],
            ".flac": ["-c:a", "flac"],
        }[ext]
        args = ["ffmpeg", "-y", "-i", str(src), "-map", f"0:{stream_index}",
                "-vn", *codec_map, str(out)]
    else:
        args = ["ffmpeg", "-y", "-i", str(src), "-map", f"0:{stream_index}",
                "-c", "copy", str(out)]
    await _run(args, duration=0, tracker=tracker, cancel_event=cancel_event)
    return out


async def stream_mapper(src: Path, out: Path, info: MediaInfo, mapping: list[int],
                        progress=None, tracker=None, cancel_event=None) -> Path:
    """Keep only the listed stream indices."""
    args = ["ffmpeg", "-y", "-i", str(src)]
    for idx in mapping:
        args += ["-map", f"0:{idx}"]
    args += ["-c", "copy", str(out)]
    await _run(args, duration=0, tracker=tracker, cancel_event=cancel_event)
    return out
