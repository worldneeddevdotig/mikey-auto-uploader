"""High-quality FFmpeg/FFprobe video inspection and preservation engine."""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


PLATFORM_LIMITS = {
    "instagram": {"max_size_mb": 1000, "max_duration_sec": 90, "codecs": {"h264", "hevc"}},
    "tiktok": {"max_size_mb": 4096, "max_duration_sec": 600, "codecs": {"h264", "hevc"}},
    "facebook": {"max_size_mb": 4096, "max_duration_sec": 240, "codecs": {"h264", "hevc"}},
}


@dataclass
class VideoProbeResult:
    width: int
    height: int
    fps: float
    bitrate_kbps: int
    video_codec: str
    audio_codec: Optional[str]
    pix_fmt: Optional[str]
    duration_seconds: float
    file_size_bytes: int
    container_format: str

    @property
    def is_vertical_9_16(self) -> bool:
        if self.width <= 0 or self.height <= 0:
            return False
        ratio = self.height / self.width
        return 1.65 <= ratio <= 1.90

    @property
    def resolution_label(self) -> str:
        if self.width >= 2160 or self.height >= 3840:
            return f"4K ({self.width}x{self.height})"
        if self.width >= 1440 or self.height >= 2560:
            return f"2K ({self.width}x{self.height})"
        if self.width >= 1080 or self.height >= 1920:
            return f"1080p ({self.width}x{self.height})"
        return f"{self.width}x{self.height}"


def _parse_fps(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        den_f = float(den)
        return round(float(num) / den_f, 2) if den_f > 0 else 0.0
    return round(float(rate_str), 2)


def probe_video(file_path: Path) -> VideoProbeResult:
    """Inspect video metadata with ffprobe without modifying the file."""
    if not file_path.exists():
        raise FileNotFoundError(f"Video file not found: {file_path}")
    if not shutil.which("ffprobe"):
        raise RuntimeError("ffprobe is not installed or not in PATH")

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout)

    video_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})

    if not video_stream:
        raise ValueError(f"No video stream found in {file_path}")

    width = int(video_stream.get("width", 0))
    height = int(video_stream.get("height", 0))
    fps = _parse_fps(video_stream.get("r_frame_rate") or video_stream.get("avg_frame_rate") or "0/0")
    bit_rate_raw = fmt.get("bit_rate") or video_stream.get("bit_rate") or 0
    bitrate_kbps = int(int(bit_rate_raw) / 1000) if bit_rate_raw else 0
    duration = float(fmt.get("duration") or video_stream.get("duration") or 0.0)
    size_bytes = int(fmt.get("size") or file_path.stat().st_size)

    return VideoProbeResult(
        width=width,
        height=height,
        fps=fps,
        bitrate_kbps=bitrate_kbps,
        video_codec=str(video_stream.get("codec_name", "")).lower(),
        audio_codec=str(audio_stream.get("codec_name", "")).lower() if audio_stream else None,
        pix_fmt=video_stream.get("pix_fmt"),
        duration_seconds=round(duration, 2),
        file_size_bytes=size_bytes,
        container_format=str(fmt.get("format_name", "")).lower(),
    )


def needs_transcode(probe: VideoProbeResult, platform: str) -> bool:
    """Return True only when the target platform cannot accept a lossless stream copy."""
    limits = PLATFORM_LIMITS.get(platform, PLATFORM_LIMITS["instagram"])
    is_mp4 = "mp4" in probe.container_format or "mov" in probe.container_format
    codec_ok = probe.video_codec in limits["codecs"]
    audio_ok = probe.audio_codec in (None, "aac")
    pix_ok = probe.pix_fmt in (None, "yuv420p")
    size_ok = (probe.file_size_bytes / (1024 * 1024)) <= limits["max_size_mb"]
    return not (is_mp4 and codec_ok and audio_ok and pix_ok and size_ok)


def build_ffmpeg_command(
    input_path: Path,
    output_path: Path,
    probe: VideoProbeResult,
    platform: str,
    preserve_original_quality: bool = True,
) -> List[str]:
    """Build an FFmpeg command that preserves original resolution, FPS, aspect ratio, and audio."""
    if preserve_original_quality and not needs_transcode(probe, platform):
        return [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(output_path),
        ]

    # High-quality re-encode without upscaling, cropping, or watermarks
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-preset",
        "slow",
        "-pix_fmt",
        "yuv420p",
    ]
    if probe.audio_codec:
        cmd.extend(["-c:a", "aac", "-b:a", "320k"])
    cmd.extend(["-movflags", "+faststart", str(output_path)])
    return cmd


def prepare_video_for_platform(
    input_path: Path,
    output_dir: Path,
    platform: str,
    preserve_original_quality: bool = True,
) -> tuple[Path, VideoProbeResult]:
    """Prepare and verify a video file for publishing at highest supported quality."""
    probe = probe_video(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    if preserve_original_quality and not needs_transcode(probe, platform) and input_path.suffix.lower() == ".mp4":
        # Already compliant MP4: verify and return original directly without re-muxing loss
        return input_path, probe

    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is not installed or not in PATH")

    output_path = output_dir / f"{input_path.stem}_{platform}.mp4"
    cmd = build_ffmpeg_command(input_path, output_path, probe, platform, preserve_original_quality)
    subprocess.run(cmd, capture_output=True, text=True, check=True)

    # Verify output integrity
    verified_probe = probe_video(output_path)
    if verified_probe.width != probe.width or verified_probe.height != probe.height:
        raise RuntimeError("Quality verification failed: output resolution changed unexpectedly")
    return output_path, verified_probe
