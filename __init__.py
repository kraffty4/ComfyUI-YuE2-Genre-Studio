import hashlib
import os
from pathlib import Path

from .abc_tools import (file_fingerprint, keep_melody, load_abc, save_abc_next_to_audio, score_tempo, sync_style_bpm,
                        vocal_to_ins)
from .pipeline import (SOURCE_A2A, SOURCE_INPUT, SOURCE_OPTIONS, file_prefix, lyrics_for_model, prompt_text,
                       short_genre)
from .presets import (CHORDS_OPTIONS, CHORDS_STRIP, CUSTOM, MODE_OPTIONS, MODE_PRESET, TEMPO_OPTIONS, TEMPO_PRESET,
                      canonical_genre, default_genre, genre_names, resolve, validate_genre)

CATEGORY = "YuE2 Genre Studio"
WEB_DIRECTORY = "./web"

STYLE_BPM_KEEP = "as in style"
STYLE_BPM_SCORE = "from score"
SEED_RANDOM = "random"
SEED_FIXED = "fixed"


class ReAlityABCVocalToIns:
    """Rewrite a YuE2 ABC score so the melody plays on an instrument instead of being sung."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "abc": ("STRING", {"forceInput": True}),
                "tempo_bpm": ("INT", {
                    "default": 0, "min": 0, "max": 300, "step": 1,
                    "tooltip": "0 — keep the score tempo (Q:). Otherwise replace Q:1/4: this is the cover tempo (50 and 170 BPM worked). Do not write 'sparse' in the style.",
                }),
                "style_bpm": ([STYLE_BPM_KEEP, STYLE_BPM_SCORE], {
                    "default": STYLE_BPM_KEEP,
                    "tooltip": "as in style — the style passes unchanged (BPM in the style does not change the tempo and is not needed). from score — drop BPM from the style and append the score tempo.",
                }),
                "chords": ("COMBO", {
                    "options": CHORDS_OPTIONS,
                    "default": CHORDS_STRIP,
                    "tooltip": "strip — only the melody stays; YuE2 rebuilds harmony and accompaniment for the style: the cover sounds new and is recognised by its melody (YuE2 Generate Music: mode melody). keep — original harmony (mode full).",
                }),
                "move_melody": ("BOOLEAN", {
                    "default": True,
                    "tooltip": "Yes — instrumental: the Vocal melody moves to Ins. No — vocal cover: the Vocal part is untouched.",
                }),
            },
            "optional": {
                "style": ("STRING", {
                    "forceInput": True,
                    "tooltip": "Style. Route the style output to YuE2 Generate Music; style_bpm decides what happens to BPM.",
                }),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("abc", "report", "style")
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "Moves the melody from the Vocal part to Ins: Vocal keeps chords and rests, so YuE2 plays the melody "
        "on an instrument instead of singing it. Place between SheetSage2 (or YuE2 Generate ABC) and the abc input "
        "of YuE2 Generate Music. A connected style passes through; style_bpm can put the score tempo into it."
    )

    def run(self, abc, tempo_bpm, style_bpm=STYLE_BPM_KEEP, chords=CHORDS_STRIP, move_melody=True, style=None):
        strip = chords.startswith("strip")
        if move_melody:
            out, report = vocal_to_ins(abc, tempo_bpm, strip_chords=strip)
        else:
            out, report = keep_melody(abc, tempo_bpm, strip_chords=strip)
        if style is None:
            return out, report, ""
        final = sync_style_bpm(style, score_tempo(out)) if style_bpm == STYLE_BPM_SCORE else style
        return out, f"{report}\nStyle → {final}", final


class ReAlityLoadABC:
    """Load an ABC score from a Markdown page (first ```abc block) or a plain .abc file."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "path": ("STRING", {
                    "default": "", "multiline": False,
                    "tooltip": "Path to a .md file (the first ```abc block is used) or to an .abc/.txt file.",
                }),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("abc",)
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = "Reads a score from a file and re-reads it whenever its content changes, so edits of the base reach the generation."

    @classmethod
    def IS_CHANGED(cls, path):
        return file_fingerprint(path)

    def run(self, path):
        return (load_abc(path),)


class ReAlitySaveAudio:
    """Save audio with format and quality as plain choices, so both can sit on a subgraph's face."""

    @classmethod
    def INPUT_TYPES(cls):
        from .audio_save import FORMATS, QUALITIES

        return {
            "required": {
                "audio": ("AUDIO", {"tooltip": "The audio to save."}),
                "filename_prefix": ("STRING", {
                    "default": "audio/YuE2",
                    "tooltip": "The prefix for the file to save. May include formatting tokens such as %date:yyyy-MM-dd%.",
                }),
                "format": ("COMBO", {
                    "options": FORMATS, "default": "mp3",
                    "tooltip": "mp3 — plays everywhere; opus — smaller at the same quality; flac — lossless, large.",
                }),
                "quality": ("COMBO", {
                    "options": QUALITIES, "default": "V0",
                    "tooltip": "mp3: V0 — best variable bitrate, the rest — constant bitrate. opus: V0 means 320k. "
                               "flac ignores it.",
                }),
            },
            "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"},
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = CATEGORY
    DESCRIPTION = ("Saves the audio as mp3, opus or flac with the chosen quality; the workflow goes into the file "
                   "metadata like in ComfyUI's own save nodes. Passes the audio on, so Save ABC can run after it.")

    def run(self, audio, filename_prefix, format, quality, prompt=None, extra_pnginfo=None):
        import logging

        from .audio_save import describe, save_audio

        results = save_audio(audio, filename_prefix, format, quality, prompt, extra_pnginfo)
        logging.info(f"[YuE2 Genre Studio] audio saved ({describe(format, quality)}): "
                     + ", ".join(f"{r['subfolder']}/{r['filename']}" for r in results))
        return {"ui": {"audio": results}, "result": (audio,)}


class ReAlitySaveABC:
    """Save the score next to the audio file it produced: <name>.mp3 + <name>.abc."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO", {"tooltip": "The audio output of the audio save node, so Save ABC runs after it."}),
                "abc": ("STRING", {"forceInput": True}),
                "filename_prefix": ("STRING", {
                    "default": "audio/YuE2",
                    "tooltip": "The same prefix as in the audio save node.",
                }),
                "enabled": ("BOOLEAN", {"default": True, "tooltip": "Save the score next to the audio."}),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("path",)
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "Saves the score next to the audio file just written: same name, .abc extension. Connect audio to the "
        "audio output of the save node and abc to the same score that goes into YuE2 Generate Music."
    )

    def run(self, audio, abc, filename_prefix, enabled=True):
        import logging

        import folder_paths

        if not enabled:
            return {"ui": {"text": ["ABC is not saved"]}, "result": ("",)}
        path = save_abc_next_to_audio(folder_paths.get_output_directory(), filename_prefix, abc)
        logging.info(f"[YuE2 Genre Studio] ABC saved: {path}")
        return {"ui": {"text": [path]}, "result": (path,)}


class ReAlityYuE2Genre:
    """Pick a genre preset: style, tempo, chords option and YuE2 mode in one click."""

    @classmethod
    def INPUT_TYPES(cls):
        names = genre_names()
        return {
            "required": {
                "genre": ("COMBO", {
                    "options": names,
                    "default": default_genre(names),
                    "tooltip": "Genre from genres.json next to the node. ✓ — checked by ear. Edit the list and refresh the page, no restart.",
                }),
                "extra": ("STRING", {
                    "multiline": True, "default": "",
                    "tooltip": "Added to the genre style (before 'no vocals'). With '— custom style —' this is the whole style.",
                }),
                "tempo": (TEMPO_OPTIONS, {
                    "default": TEMPO_PRESET,
                    "tooltip": "from preset — the genre BPM; keep score tempo — do not change the notes' tempo; custom — the tempo_bpm value.",
                }),
                "tempo_bpm": ("INT", {"default": 100, "min": 20, "max": 300, "step": 1,
                                      "tooltip": "Used when tempo = custom."}),
                "mode": (MODE_OPTIONS, {
                    "default": MODE_PRESET,
                    "tooltip": "melody — new harmony for the style (recommended); full — original harmony.",
                }),
                "instrumental": ("BOOLEAN", {
                    "default": True,
                    "tooltip": "No — a song with vocals: 'instrumental' and 'no vocals' leave the style and 'extra' goes first — put the language and voice there (Russian, warm female vocal).",
                }),
            }
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        from .presets import GENRES_FILE
        return file_fingerprint(str(GENRES_FILE))

    @classmethod
    def VALIDATE_INPUTS(cls, genre=None):
        # replaces the combo list check: old names (aliases) and a stale ✓ mark are still accepted
        return validate_genre(genre)

    RETURN_TYPES = ("STRING", "INT", "COMBO", "COMBO", "STRING", "STRING")
    RETURN_NAMES = ("style", "tempo_bpm", "chords", "mode", "info", "name")
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = (
        "A genre in one choice: style → ABC Vocal → Ins (style), tempo_bpm → ABC Vocal → Ins (tempo_bpm), "
        "chords → ABC Vocal → Ins (chords), mode → YuE2 Generate Music (mode) and SheetSage2 (mode). "
        "The list is genres.json next to the node."
    )

    def run(self, genre, extra, tempo, tempo_bpm, mode, instrumental=True):
        style, bpm, chords, out_mode, info = resolve(genre, extra, tempo, tempo_bpm, mode, instrumental)
        name = "Custom" if genre == CUSTOM else short_genre(canonical_genre(genre) or genre)
        return style, bpm, chords, out_mode, info, name


class ReAlityScoreSource:
    """Choose where the score comes from; only the chosen branch is computed (lazy inputs)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "source": ("COMBO", {
                    "options": SOURCE_OPTIONS, "default": SOURCE_A2A,
                    "tooltip": "A2A — SheetSage transcribes the reference; ABC — a score from a file; T2A — YuE2 composes from the style and lyrics.",
                }),
            },
            "optional": {
                "sheet_abc": ("STRING", {"forceInput": True, "lazy": True}),
                "file_abc": ("STRING", {"forceInput": True, "lazy": True}),
                "plan_abc": ("STRING", {"forceInput": True, "lazy": True}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("abc",)
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = "Score source: only the chosen branch is computed (SheetSage2, a file or the YuE2 planner)."

    def check_lazy_status(self, source, sheet_abc=None, file_abc=None, plan_abc=None):
        name = SOURCE_INPUT[source]
        return [name] if {"sheet_abc": sheet_abc, "file_abc": file_abc, "plan_abc": plan_abc}[name] is None else []

    def run(self, source, sheet_abc=None, file_abc=None, plan_abc=None):
        name = SOURCE_INPUT[source]
        value = {"sheet_abc": sheet_abc, "file_abc": file_abc, "plan_abc": plan_abc}[name]
        if value is None:
            raise ValueError(f"source '{source}': input {name} is not connected")
        return (value,)


class ReAlityReference:
    """Load Audio that also outputs the file name (for the cover file name formula)."""

    @classmethod
    def INPUT_TYPES(cls):
        import folder_paths
        input_dir = folder_paths.get_input_directory()
        os.makedirs(input_dir, exist_ok=True)
        files = folder_paths.filter_files_content_types(os.listdir(input_dir), ["audio", "video"])
        # audioUI: the frontend's audio-upload widget expects a player widget next to it
        return {"required": {"audio": (sorted(files), {"audio_upload": True})},
                "optional": {"audioUI": ("AUDIO_UI", {})}}

    RETURN_TYPES = ("AUDIO", "STRING")
    RETURN_NAMES = ("audio", "name")
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = "Reference for a cover: the audio and the file name without extension (for the cover name)."

    def run(self, audio, **kwargs):
        import folder_paths
        from comfy_extras.nodes_audio import load

        waveform, sample_rate = load(folder_paths.get_annotated_filepath(audio))
        return {"waveform": waveform.unsqueeze(0), "sample_rate": sample_rate}, Path(audio).stem

    @classmethod
    def IS_CHANGED(cls, audio, **kwargs):
        import folder_paths
        with open(folder_paths.get_annotated_filepath(audio), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    @classmethod
    def VALIDATE_INPUTS(cls, audio, **kwargs):
        import folder_paths
        if not folder_paths.exists_annotated_filepath(audio):
            return f"Invalid audio file: {audio}"
        return True


class ReAlityFileName:
    """'<reference> - <genre> cover' (or '<genre>' for T2A) as the save prefix."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "source": ("COMBO", {"options": SOURCE_OPTIONS, "default": SOURCE_A2A}),
                "genre_name": ("STRING", {"forceInput": True}),
                "custom_name": ("STRING", {"default": "", "tooltip": "Your own title instead of the reference name."}),
                "abc_path": ("STRING", {"default": "", "tooltip": "Path to the score file (for the ABC source)."}),
                "folder": ("STRING", {"default": "audio"}),
            },
            "optional": {
                "ref_name": ("STRING", {"forceInput": True, "lazy": True}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("filename_prefix",)
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = "File name by formula: <reference> - <genre> cover; for T2A — <genre>. A custom title replaces the reference."

    def check_lazy_status(self, source, genre_name, custom_name, abc_path, folder, ref_name=None):
        return ["ref_name"] if source == SOURCE_A2A and not custom_name.strip() and ref_name is None else []

    def run(self, source, genre_name, custom_name, abc_path, folder, ref_name=None):
        return (file_prefix(source, genre_name, custom_name, ref_name, abc_path, folder),)


class ReAlityLyrics:
    """Instrumental: the section tags of the text as the track structure (or [instrumental]); otherwise the lyrics."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "instrumental": ("BOOLEAN", {"default": True}),
                "lyrics": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "Song text with [Verse]/[Chorus] tags. Instrumental on: only the "
                                                 "[Intro]/[Verse]/[Pre-Chorus]/[Chorus]/[Bridge]/[Interlude]/[Outro] "
                                                 "tags are used as the track structure (words are dropped, nothing is "
                                                 "sung; [verse1] becomes [Verse]); empty = [instrumental]. The structure "
                                                 "matters most in T2A; with a score (A2A/ABC) the score's sections lead."}),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("lyrics",)
    FUNCTION = "run"
    CATEGORY = CATEGORY

    def run(self, instrumental, lyrics):
        return (lyrics_for_model(instrumental, lyrics),)


class ReAlityPrompt:
    """The text that actually goes to the model: style and lyrics (and the seed used)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"style": ("STRING", {"forceInput": True}), "lyrics": ("STRING", {"forceInput": True})},
                "optional": {"seed": ("INT", {"forceInput": True})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("prompt",)
    FUNCTION = "run"
    CATEGORY = CATEGORY

    def run(self, style, lyrics, seed=None):
        text = prompt_text(style, lyrics)
        return (f"[Seed] {seed}\n\n{text}" if seed is not None else text,)


class ReAlitySeed:
    """Seed with its mode as a normal input, so both can sit on a subgraph face."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFF,
                                 "tooltip": "Used in 'fixed' mode. The seed of a good take is in the sent prompt."}),
                "mode": ([SEED_RANDOM, SEED_FIXED], {"default": SEED_RANDOM,
                                                    "tooltip": "random — a new seed on every run; fixed — the seed value."}),
            }
        }

    RETURN_TYPES = ("INT",)
    RETURN_NAMES = ("seed",)
    FUNCTION = "run"
    CATEGORY = CATEGORY

    @classmethod
    def IS_CHANGED(cls, seed, mode):
        return float("nan") if mode == SEED_RANDOM else seed

    def run(self, seed, mode):
        import random
        return (random.randint(0, 0xFFFFFFFF) if mode == SEED_RANDOM else seed,)


class ReAlityGenrePicker:
    """Button grid for genres (drawn by web/reality_yue2.js); outputs the chosen genre for 'Generate (YuE2)'."""

    @classmethod
    def INPUT_TYPES(cls):
        names = genre_names()
        return {"required": {"genre": ("COMBO", {"options": names, "default": default_genre(names),
                                                 "tooltip": "The chosen genre; the buttons above set it."})}}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        from .presets import GENRES_FILE
        return file_fingerprint(str(GENRES_FILE))

    @classmethod
    def VALIDATE_INPUTS(cls, genre=None):
        return validate_genre(genre)

    RETURN_TYPES = ("COMBO",)
    RETURN_NAMES = ("genre",)
    FUNCTION = "run"
    CATEGORY = CATEGORY
    DESCRIPTION = "Genre buttons: groups, then genres. Connect the output to the genre row of Generate (YuE2)."

    def run(self, genre):
        return (canonical_genre(genre) or genre,)


def _register_routes():
    try:
        from aiohttp import web
        from server import PromptServer
        routes = PromptServer.instance.routes
    except Exception:  # not running inside ComfyUI (tests)
        return
    import folder_paths
    from .abc_tools import list_tracks, read_track_abc
    from .presets import genre_catalog

    @routes.get("/reality_yue2/genres")
    async def _genres(request):
        try:
            return web.json_response(genre_catalog())
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    @routes.get("/reality_yue2/tracks")
    async def _tracks(request):
        try:
            limit = max(1, min(int(request.rel_url.query.get("limit", "50")), 500))
            return web.json_response(list_tracks(folder_paths.get_output_directory(), limit))
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    @routes.get("/reality_yue2/abc")
    async def _abc(request):
        q = request.rel_url.query
        try:
            text = read_track_abc(folder_paths.get_output_directory(), q.get("subfolder", ""), q.get("filename", ""))
            return web.json_response({"abc": text})
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)


_register_routes()


NODE_CLASS_MAPPINGS = {
    "ReAlityABCVocalToIns": ReAlityABCVocalToIns,
    "ReAlityLoadABC": ReAlityLoadABC,
    "ReAlitySaveABC": ReAlitySaveABC,
    "ReAlityYuE2Genre": ReAlityYuE2Genre,
    "ReAlityScoreSource": ReAlityScoreSource,
    "ReAlityReference": ReAlityReference,
    "ReAlityFileName": ReAlityFileName,
    "ReAlityLyrics": ReAlityLyrics,
    "ReAlityPrompt": ReAlityPrompt,
    "ReAlitySeed": ReAlitySeed,
    "ReAlityGenrePicker": ReAlityGenrePicker,
    "ReAlitySaveAudio": ReAlitySaveAudio,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ReAlityABCVocalToIns": "ABC Vocal → Ins (YuE2 instrumental)",
    "ReAlityLoadABC": "Load ABC (file)",
    "ReAlitySaveABC": "Save ABC (next to audio)",
    "ReAlityYuE2Genre": "Genre (YuE2)",
    "ReAlityScoreSource": "Score Source (YuE2)",
    "ReAlityReference": "Reference (YuE2)",
    "ReAlityFileName": "File Name (YuE2)",
    "ReAlityLyrics": "Lyrics (YuE2)",
    "ReAlityPrompt": "Prompt (YuE2)",
    "ReAlitySeed": "Seed (YuE2)",
    "ReAlityGenrePicker": "Genre Picker (YuE2)",
    "ReAlitySaveAudio": "Save Audio (YuE2)",
}
