"""Audio saving for "Save Audio (YuE2)": format and quality as plain choices, any pair is valid.

Encoding mirrors ComfyUI's own AudioSaveHelper (same file names, same V0 setting, prompt/workflow metadata),
but mp3 takes any bitrate from the list and opus treats V0 as its top bitrate.
"""

from __future__ import annotations

import json
import os
from io import BytesIO

FORMATS = ["mp3", "opus", "flac"]
QUALITIES = ["V0", "320k", "192k", "128k", "96k", "64k"]
_OPUS_RATES = (8000, 12000, 16000, 24000, 48000)


def _bitrate(quality: str) -> int:
    return int(quality.rstrip("k")) * 1000


def describe(fmt: str, quality: str) -> str:
    if fmt == "flac":
        return "flac (lossless)"
    if fmt == "mp3":
        return "mp3 V0 (best variable bitrate)" if quality == "V0" else f"mp3 {quality} (constant bitrate)"
    return f"opus {'320k' if quality == 'V0' else quality}"


def encode(waveform, sample_rate: int, fmt: str, quality: str, metadata: dict[str, str]) -> bytes:
    """One clip ([channels, samples] tensor) to file bytes."""
    import av

    if fmt == "opus":
        target = 48000 if sample_rate > 48000 else next((r for r in _OPUS_RATES if r >= sample_rate), 48000)
        if target != sample_rate:
            import comfy.audio

            waveform = comfy.audio.resample(waveform, sample_rate, target)
            sample_rate = target

    buf = BytesIO()
    container = av.open(buf, mode="w", format=fmt)
    for key, value in metadata.items():
        container.metadata[key] = value
    layout = "mono" if waveform.shape[0] == 1 else "stereo"
    if fmt == "opus":
        stream = container.add_stream("libopus", rate=sample_rate, layout=layout)
        stream.bit_rate = _bitrate("320k" if quality == "V0" else quality)
    elif fmt == "mp3":
        stream = container.add_stream("libmp3lame", rate=sample_rate, layout=layout)
        if quality == "V0":
            stream.codec_context.qscale = 1  # the same switch ComfyUI uses for V0
        else:
            stream.bit_rate = _bitrate(quality)
    else:
        stream = container.add_stream("flac", rate=sample_rate, layout=layout)

    frame = av.AudioFrame.from_ndarray(waveform.movedim(0, 1).reshape(1, -1).float().numpy(), format="flt",
                                       layout=layout)
    frame.sample_rate = sample_rate
    frame.pts = 0
    container.mux(stream.encode(frame))
    container.mux(stream.encode(None))
    container.close()
    return buf.getvalue()


def save_audio(audio: dict, filename_prefix: str, fmt: str, quality: str, prompt=None,
               extra_pnginfo=None) -> list[dict]:
    """Save every clip of the batch into the output folder; returns ComfyUI ui entries."""
    import folder_paths
    from comfy.cli_args import args

    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}: use one of {', '.join(FORMATS)}")
    if quality not in QUALITIES:
        raise ValueError(f"unknown quality {quality!r}: use one of {', '.join(QUALITIES)}")
    folder, filename, counter, subfolder, _ = folder_paths.get_save_image_path(
        filename_prefix, folder_paths.get_output_directory())

    metadata = {}
    if not args.disable_metadata:
        if prompt is not None:
            metadata["prompt"] = json.dumps(prompt)
        if extra_pnginfo is not None:
            for key in extra_pnginfo:
                metadata[key] = json.dumps(extra_pnginfo[key])

    results = []
    for batch_number, waveform in enumerate(audio["waveform"].cpu()):
        file = f"{filename.replace('%batch_num%', str(batch_number))}_{counter:05}.{fmt}"
        data = encode(waveform, audio["sample_rate"], fmt, quality, metadata)
        with open(os.path.join(folder, file), "wb") as f:
            f.write(data)
        results.append({"filename": file, "subfolder": subfolder, "type": "output"})
        counter += 1
    return results
