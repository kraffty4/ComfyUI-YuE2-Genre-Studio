# YuE2 Genre Studio for ComfyUI

[Русская версия](README_RU.md)

Extra nodes on top of ComfyUI's native [YuE2](https://github.com/multimodal-art-projection/YuE) support: pick a genre with a button and turn a song, a score or an empty page into a track in that genre.

![Genre Picker](docs/genre_picker.png)

## What is inside

- **Genre Picker**: 509 genre presets in 19 groups, each with a style prompt, a BPM and a generation mode. The presets live in `genres.json`; edit it and refresh the page. Only three presets are marked ✓ (checked by ear in several songs), the rest are starting points.
- **ABC Vocal → Ins**: moves the vocal melody of a YuE2 score to the instrumental part, note by note. Without it YuE2 tends to sing even when the lyrics are empty. Key, meter and tempo changes inside the score are kept.
- **Lyrics**: with `instrumental` on, only the section tags (`[Verse]`, `[Chorus]`...) go to the model, as the structure of the track.
- **Score Source**: a reference recording, an `.abc` file or a score composed from scratch. Only the chosen branch runs.
- **Save Audio / Save ABC**: mp3, opus or flac, with the score saved next to the track. The `Save (YuE2)` block has a small player for the latest tracks.

No other custom node packs and no extra Python packages are needed.

## Install

```
cd ComfyUI/custom_nodes
git clone https://github.com/kraffty4/ComfyUI-YuE2-Genre-Studio.git
```

Restart ComfyUI and open `example_workflows/YuE2_cover.json`.

### Models

| File | Folder | Source |
|---|---|---|
| `yue2_3b_bf16.safetensors` (7.8 GB) | `models/checkpoints` | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2) |
| `sheetsage2_bf16.safetensors` (1.4 GB, covers only) | `models/audio_encoders` | [Comfy-Org/YuE2](https://huggingface.co/Comfy-Org/YuE2) |
| `ar_lora_inst_v3abc_comfyui.safetensors` (instrumentals) | `models/loras` | [Mothersuperior](https://huggingface.co/Mothersuperior/YuE2-instrumental-cot-full-loras) |
| `nar_lora_joint_v9_comfyui.safetensors` (instrumentals) | `models/loras` | [Mothersuperior](https://huggingface.co/Mothersuperior/yue2-mothersuperior-realaudio-tokenizer-v4) |

The weights are **CC BY-NC 4.0**: non-commercial use only. This pack does not include them.

## Try it without a recording

Copy `example_workflows/korobeiniki.abc` (a Russian folk tune) to `ComfyUI/input`, set **source** to `ABC`, put the full path of the file into **score file**, pick a genre and run.

## Good to know

- Covers: mode `melody` keeps the tune and lets YuE2 rebuild the harmony for the new genre. It usually sounds better than `full`.
- In your own style name the instrument that carries the tune and say how it plays. Avoid `sparse`: the model drops the melody.
- Slow genres with a long reference can hit the 360-second limit, and the end is cut.
- Who sings which line in a duet is a lottery; try several seeds.
- Tested on Windows, RTX 5060 Ti 16 GB, ComfyUI 0.47.4.

Use recordings you have the right to use.

## Credits

[YuE2 and SheetSage2](https://github.com/multimodal-art-projection/YuE) by M-A-P and co-authors, ComfyUI files by Comfy-Org, instrumental LoRAs by Mothersuperior. The melody transfer follows the method described in the authors' `yue2-music` skill. Icons were drawn with Codex. Built by Kraffty with Claude.

Code: [MIT](LICENSE).
