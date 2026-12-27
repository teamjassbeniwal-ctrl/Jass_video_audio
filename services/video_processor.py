import asyncio
import logging
import shutil
from pathlib import Path
from typing import Callable, Awaitable

from services.media_info import ffprobe, MediaInfo
from utils.progress import Progress

log = logging.getLogger(__name__)

ProgressCb = Callable[[str], Awaitable[None]] | None


async def _run(cmd: list[str], progress: ProgressCb = None) -> None:
    log.info("ffmpeg: %s", " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    if progress:
        await progress("starting…")
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {err.decode(errors='ignore')[-400:]}")


# 1. Remove audio & subtitles
async def remove_audio_subs(src: Path, out: Path, info: MediaInfo, progress=None) -> Path:
    await _run([
        "ffmpeg", "-y", "-i", str(src),
        "-map", "0:v:0", "-c:v", "copy", "-an", "-sn",
        str(out),
    ], progress)
    return out


# 2. Extract audio (returns separate audio file)
async def extract_audio(src: Path, out: Path, info: MediaInfo, progress=None,
                        codec: str = "mp3", bitrate: str = "192k") -> Path:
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
    await _run(args, progress)
    return out


# 3. Caption & buttons editor — metadata-only, handled at upload; return same file
async def caption_editor(src: Path, out: Path, info: MediaInfo, progress=None) -> Path:
    shutil.copy2(src, out)
    return out


# 4. Trimmer
async def trimmer(src: Path, out: Path, info: MediaInfo, progress=None,
                  start: float = 0, end: float | None = None) -> Path:
    end = end or info.duration
    await _run([
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
        "-i", str(src), "-c", "copy", str(out),
    ], progress)
    return out


# 5. Merger (append — caller passes list via `parts` param)
async def merger(parts: list[Path], out: Path, progress=None) -> Path:
    list_file = out.parent / "concat.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in parts))
    await _run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(list_file), "-c", "copy", str(out),
    ], progress)
    return out


# 6. Mute audio
async def mute(src: Path, out: Path, info: MediaInfo, progress=None) -> Path:
    await _run([
        "ffmpeg", "-y", "-i", str(src), "-c:v", "copy", "-an", str(out),
    ], progress)
    return out


# 7. Video + audio merger
async def video_audio_merge(video: Path, audio: Path, out: Path, progress=None) -> Path:
    await _run([
        "ffmpeg", "-y", "-i", str(video), "-i", str(audio),
        "-c:v", "copy", "-c:a", "aac", "-shortest", str(out),
    ], progress)
    return out


# 8. Video + subtitle merger
async def video_subtitle_merge(video: Path, subtitle: Path, out: Path, progress=None) -> Path:
    ext = out.suffix.lower()
    if ext == ".mp4":
        codec = ["-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text"]
    elif ext == ".mkv":
        codec = ["-c:v", "copy", "-c:a", "copy", "-c:s", "srt"]
    else:
        codec = ["-c:v", "copy", "-c:a", "copy", "-c:s", "srt"]
    await _run([
        "ffmpeg", "-y", "-i", str(video), "-i", str(subtitle),
        "-map", "0", "-map", "1", *codec, str(out),
    ], progress)
    return out


# 9. Video to GIF
async def to_gif(src: Path, out: Path, info: MediaInfo, progress=None,
                 start: float = 0, duration: float = 10, fps: int = 12, width: int = 480) -> Path:
    dur = min(duration, info.duration - start) if info.duration else duration
    await _run([
        "ffmpeg", "-y", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}",
        "-i", str(src), "-vf", f"fps={fps},scale={width}:-1:flags=lanczos",
        "-loop", "0", str(out),
    ], progress)
    return out


# 10. Splitter (split into N equal parts)
async def splitter(src: Path, out_dir: Path, info: MediaInfo, progress=None,
                   parts: int = 2) -> list[Path]:
    parts = max(2, parts)
    seg = info.duration / parts
    outputs = []
    for i in range(parts):
        start = i * seg
        out = out_dir / f"part_{i + 1}{src.suffix}"
        await _run([
            "ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{seg:.3f}",
            "-i", str(src), "-c", "copy", str(out),
        ], progress)
        outputs.append(out)
    return outputs


# 11. Screenshot generator (auto at 10%)
async def screenshot(src: Path, out: Path, info: MediaInfo, progress=None) -> Path:
    ts = max(0.5, info.duration * 0.1)
    await _run([
        "ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(src),
        "-frames:v", "1", "-q:v", "2", str(out),
    ], progress)
    return out


# 12. Manual screenshot at timestamp
async def manual_screenshot(src: Path, out: Path, info: MediaInfo, progress=None,
                            ts: float = 0) -> Path:
    ts = max(0.0, min(ts, max(0.0, info.duration - 0.1)))
    await _run([
        "ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(src),
        "-frames:v", "1", "-q:v", "2", str(out),
    ], progress)
    return out


# 13. Sample generator (first N seconds)
async def sample(src: Path, out: Path, info: MediaInfo, progress=None,
                 duration: float = 15) -> Path:
    dur = min(duration, info.duration) if info.duration else duration
    await _run([
        "ffmpeg", "-y", "-i", str(src), "-t", f"{dur:.2f}",
        "-c", "copy", str(out),
    ], progress)
    return out


# 14. Video → audio (delegates to extract_audio)
# 15. Optimizer — CRF 23, preset medium, scale to 720p max
async def optimizer(src: Path, out: Path, info: MediaInfo, progress=None,
                    crf: int = 23, max_height: int = 720) -> Path:
    vf = f"scale=-2:'min(ih,{max_height})'" if max_height else None
    args = ["ffmpeg", "-y", "-i", str(src),
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    if vf:
        args += ["-vf", vf]
    args.append(str(out))
    await _run(args, progress)
    return out


# 16. Video converter
CONTAINER_CODECS = {
    ".mp4":  ["-c:v", "libx264", "-c:a", "aac"],
    ".mkv":  ["-c:v", "libx264", "-c:a", "aac"],
    ".ts":   ["-c:v", "libx264", "-c:a", "aac"],
    ".avi":  ["-c:v", "libx264", "-c:a", "libmp3lame"],
    ".m4v":  ["-c:v", "libx264", "-c:a", "aac"],
}


async def convert(src: Path, out: Path, info: MediaInfo, progress=None) -> Path:
    ext = out.suffix.lower()
    codecs = CONTAINER_CODECS.get(ext, ["-c:v", "libx264", "-c:a", "aac"])
    await _run([
        "ffmpeg", "-y", "-i", str(src), *codecs,
        "-movflags", "+faststart" if ext in (".mp4", ".m4v") else "-movflags", "0",
        str(out),
    ], progress)
    return out


# 17. Renamer — pure rename
async def renamer(src: Path, out: Path, info: MediaInfo, progress=None) -> Path:
    shutil.copy2(src, out)
    return out


# 18. Media info — returns info dict (no file produced)
async def media_info(src: Path) -> MediaInfo:
    return await ffprobe(src)


# 19. Archive creator
async def archive(src_files: list[Path], out_zip: Path, progress=None) -> Path:
    import zipfile
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in src_files:
            zf.write(f, arcname=f.name)
    if progress:
        await progress("archive created")
    return out_zip
