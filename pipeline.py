"""Small helpers for the cover pipeline: score source, file names, lyrics and the prompt text."""

from __future__ import annotations

import re
from pathlib import Path

SOURCE_A2A = "A2A — cover a reference"
SOURCE_ABC = "ABC — score from a file"
SOURCE_T2A = "T2A — compose from scratch"
SOURCE_OPTIONS = [SOURCE_A2A, SOURCE_ABC, SOURCE_T2A]
SOURCE_INPUT = {SOURCE_A2A: "sheet_abc", SOURCE_ABC: "file_abc", SOURCE_T2A: "plan_abc"}

INSTRUMENTAL_LYRICS = "[instrumental]"
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# YuE2 native section labels (YuE repo, skills/yue2-music/instrumental/scripts/compile_score.py: SECTIONS);
# the authors' instrumental lyrics are empty or only these tags, in title case, one blank line apart
_SECTIONS = {"intro": "Intro", "verse": "Verse", "pre-chorus": "Pre-Chorus", "chorus": "Chorus", "bridge": "Bridge",
             "interlude": "Interlude", "outro": "Outro", "instrumental": "Instrumental"}
_SECTION_ALIASES = {"prechorus": "pre-chorus", "pre chorus": "pre-chorus", "pre_chorus": "pre-chorus",
                    "refrain": "chorus", "hook": "chorus", "ending": "outro"}
_TAG = re.compile(r"\[([^\[\]\n]+)\]")


def section_tag(raw: str) -> str:
    """'[verse1]', '[Verse 2]', '[pre chorus]' -> the native '[Verse]', '[Pre-Chorus]'; unknown tags stay as written."""
    name = re.sub(r"[\s_-]*\d+$", "", raw.strip().lower())
    name = _SECTION_ALIASES.get(re.sub(r"\s+", " ", name), name)
    return f"[{_SECTIONS[name]}]" if name in _SECTIONS else f"[{raw.strip()}]"


def structure_tags(lyrics: str) -> list[str]:
    return [section_tag(m.group(1)) for m in _TAG.finditer(lyrics)]


def clean_name(text: str) -> str:
    text = _BAD_CHARS.sub("_", text.replace("✓", ""))
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:120]


def short_genre(display: str) -> str:
    return clean_name(display.split(" / ")[-1]) if display else ""


def file_prefix(source: str, genre_name: str, custom_name: str = "", ref_name: str | None = None,
                abc_path: str = "", folder: str = "audio") -> str:
    """'<ref> - <genre> cover' for covers, '<genre>' for T2A; custom_name replaces the reference part."""
    base = clean_name(custom_name)
    if not base:
        if source == SOURCE_A2A:
            base = clean_name(ref_name or "")
        elif source == SOURCE_ABC and abc_path.strip():
            base = clean_name(Path(abc_path.strip().strip('"')).stem)
    genre = clean_name(genre_name) or "YuE2"
    name = f"{base} - {genre} cover" if base else genre
    folder = folder.strip().strip("/\\") or "audio"
    return f"{folder}/{name}"


def lyrics_for_model(instrumental: bool, lyrics: str) -> str:
    """Instrumental: only the section tags of ``lyrics`` (the track structure), words dropped so nothing is sung;
    no tags -> '[instrumental]' as before. Otherwise the song text as written."""
    if instrumental:
        tags = structure_tags(lyrics)
        return "\n\n".join(tags) if tags else INSTRUMENTAL_LYRICS
    text = lyrics.strip()
    if not text:
        raise ValueError("instrumental is off but the lyrics are empty — write the song text with [Verse]/[Chorus] tags")
    return text


def prompt_text(style: str, lyrics: str) -> str:
    return f"[Tags]\n{style}\n\n[Lyrics]\n{lyrics}"
