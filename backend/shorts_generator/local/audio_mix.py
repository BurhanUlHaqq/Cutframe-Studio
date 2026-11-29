"""Build a soundtrack for a finished clip while copying its video stream."""

import math
from pathlib import Path

from .media import inspect_local_video


class AudioMixError(ValueError):
    pass


STEREO = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
LIMITER = "alimiter=limit=0.891:level=0:latency=1"
DUCKING = {
    "gentle": "threshold=0.045:ratio=4:attack=35:release=450:knee=4",
    "strong": "threshold=0.023:ratio=10:attack=20:release=550:knee=4",
}


def music_filters(options, duration):
    offset = options["music_offset"]
    delay = options["music_delay"]
    available = duration - delay
    if limit := options.get("music_duration"):
        available = min(available, limit)
    if options["music_repeat"] == "once":
        available = min(available, options["track_duration"] - offset)
    if available <= 0:
        return f"anullsrc=r=48000:cl=stereo,atrim=duration={duration:.6f}[music]"

    filters = [STEREO, f"atrim=start={offset:.6f}:duration={available:.6f}", "asetpts=PTS-STARTPTS"]
    if options["music_normalize"]:
        filters.extend(["loudnorm=I=-16:TP=-2:LRA=11", STEREO])
    filters.append(f"volume={options['music_volume'] / 100:.4f}")
    fade_in = options["music_fade_in"]
    fade_out = options["music_fade_out"]
    # Keep the shape of both fades when the selected excerpt is very short.
    scale = min(1, available / (fade_in + fade_out)) if fade_in + fade_out else 1
    if fade_in:
        filters.append(f"afade=t=in:d={fade_in * scale:.6f}")
    if fade_out:
        filters.append(f"afade=t=out:st={available - fade_out * scale:.6f}:d={fade_out * scale:.6f}")
    chain = "[1:a:0]" + ",".join(filters)
    if delay:
        # An explicit silence segment keeps the entry time aligned in amix.
        silence = f"anullsrc=r=48000:cl=stereo,atrim=duration={delay:.6f}[intro]"
        chain = f"{silence};{chain}[song];[intro][song]concat=n=2:v=0:a=1"
    return f"{chain},apad,atrim=duration={duration:.6f}[music]"


def export_audio_args(source, soundtrack, options):
    mode = options.get("music_mode", "original")
    if mode == "original":
        return ["-map", "0", "-c", "copy"]
    if mode == "mute":
        return ["-map", "0:V:0", "-c:v", "copy", "-an"]

    if not Path(soundtrack).is_file():
        raise AudioMixError("The soundtrack for this render is missing.")
    duration, has_audio, video = inspect_local_video(source, require_audio=False)
    try:
        picture_duration = float(video.get("duration", ""))
    except ValueError:
        picture_duration = 0
    if math.isfinite(picture_duration) and picture_duration > 0:
        duration = picture_duration
    if not math.isfinite(duration) or duration <= 0:
        raise AudioMixError("The video duration could not be read for the soundtrack.")

    args = []
    if options["music_delay"] < duration:
        if options["music_repeat"] == "loop":
            args.extend(["-stream_loop", "-1"])
        args.extend(["-protocol_whitelist", "file", "-format_whitelist", "mov", "-i", str(soundtrack)])
    filters = [music_filters(options, duration)]
    if mode == "mix" and has_audio and options["source_volume"] > 0:
        source_audio = f"[0:a:0]{STEREO},asetpts=PTS-STARTPTS,apad,atrim=duration={duration:.6f}"
        ducking = DUCKING.get(options["music_duck"]) if options["music_volume"] else None
        if ducking:
            filters.extend([f"{source_audio},asplit=2[detector][original]",
                            f"[music][detector]sidechaincompress={ducking}[ducked]"])
            music = "[ducked]"
        else:
            filters.append(f"{source_audio}[original]")
            music = "[music]"
        gain = options["source_volume"] / 100
        filters.append(
            f"[original]volume={gain:.4f}[voice];[voice]{music}"
            f"amix=inputs=2:duration=first:dropout_transition=0:normalize=0,{LIMITER}[audio]"
        )
    else:
        filters.append(f"[music]{LIMITER}[audio]")
    return [*args, "-filter_complex", ";".join(filters), "-map", "0:V:0", "-map", "[audio]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
