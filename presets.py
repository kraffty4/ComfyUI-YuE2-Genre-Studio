"""Genre presets for YuE2 instrumental covers, read from genres.json on every call."""

from __future__ import annotations

import json
import re
from pathlib import Path

GENRES_FILE = Path(__file__).with_name("genres.json")
CUSTOM = "— custom style —"
CHORDS_STRIP = "strip — new harmony for the style (recommended)"
CHORDS_KEEP = "keep — original harmony"
CHORDS_OPTIONS = [CHORDS_STRIP, CHORDS_KEEP]
TEMPO_PRESET, TEMPO_SCORE, TEMPO_CUSTOM = "from preset", "keep score tempo", "custom"
TEMPO_OPTIONS = [TEMPO_PRESET, TEMPO_SCORE, TEMPO_CUSTOM]
MODE_PRESET = "from preset"
MODE_OPTIONS = [MODE_PRESET, "melody", "full"]


def display_name(entry: dict) -> str:
    return entry["name"] + (" ✓" if entry.get("verified") else "")


def base_name(value: str) -> str:
    """A picker value without the ✓ mark: 'Electronic / Synthwave ✓' -> 'Electronic / Synthwave'."""
    return re.sub(r"\s*✓\s*$", "", str(value)).strip()


def load_genres() -> dict[str, dict]:
    data = json.loads(GENRES_FILE.read_text(encoding="utf-8"))
    genres = {}
    for entry in data:
        for key in ("name", "style", "bpm", "mode"):
            if key not in entry:
                raise ValueError(f"genres.json: genre {entry.get('name', '?')!r} has no {key!r} field")
        if entry["mode"] not in ("melody", "full"):
            raise ValueError(f"genres.json: {entry['name']!r}: mode must be melody or full")
        if not isinstance(entry.get("aliases", []), list):
            raise ValueError(f"genres.json: {entry['name']!r}: aliases must be a list of old names")
        genres[display_name(entry)] = entry
    return genres


def find_genre(value: str) -> dict | None:
    """The genres.json entry for a saved picker value. The ✓ mark is ignored (checking a genre by ear must not
    break saved graphs), and old names listed in 'aliases' still work after a genre moves to another group."""
    base = base_name(value)
    for entry in load_genres().values():
        if entry["name"] == base or base in entry.get("aliases", []):
            return entry
    return None


def canonical_genre(value: str) -> str | None:
    """The current picker value for a saved one (old name or stale ✓), or None if the genre is unknown."""
    if value == CUSTOM:
        return CUSTOM
    entry = find_genre(value)
    return display_name(entry) if entry else None


def validate_genre(value) -> bool | str:
    """VALIDATE_INPUTS helper: a linked input arrives as None and is checked when the node runs."""
    if value is None or canonical_genre(value):
        return True
    return f"genre {value!r} is not in genres.json — refresh the ComfyUI page"


def genre_names() -> list[str]:
    try:
        return [CUSTOM, *load_genres()]
    except (OSError, ValueError) as exc:
        return [CUSTOM, f"(genres.json is unreadable: {exc})"]


def default_genre(names: list[str]) -> str:
    return next((n for n in names if n.endswith(" ✓")), names[0])


def icon_slug(name: str) -> str:
    s = name.lower().replace("&", "and").replace("'", "").replace(":", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def genre_catalog() -> dict:
    """Groups in file order, each with its genres, for the button picker."""
    groups: dict[str, dict] = {}
    checked = []
    for display, entry in load_genres().items():
        group, short = entry["name"].split(" / ", 1)
        item = {"value": display, "name": short, "icon": icon_slug(short), "bpm": entry["bpm"],
                "mode": entry["mode"], "verified": bool(entry.get("verified")), "aliases": entry.get("aliases", [])}
        groups.setdefault(group, {"name": group, "icon": icon_slug(group), "genres": []})["genres"].append(item)
        if item["verified"]:
            checked.append(item)
    return {"custom": CUSTOM, "checked": checked, "groups": list(groups.values())}


def with_extra(style: str, extra: str) -> str:
    extra = extra.strip().strip(",").strip()
    if not extra:
        return style
    tail = ", no vocals"
    if style.endswith(tail):
        return f"{style[: -len(tail)]}, {extra}{tail}"
    return f"{style}, {extra}" if style else extra


def vocal_style(style: str, extra: str) -> str:
    """Turn an instrumental preset into a song style: no 'instrumental'/'no vocals', the lead accompanies,
    and the user's language/voice text goes first (official YuE2 order: language, genre, vocal, ...)."""
    s = re.sub(r"^\s*instrumental\s*,\s*", "", style, flags=re.I)
    s = re.sub(r",\s*no vocals\s*$", "", s, flags=re.I)
    s = re.sub(r"\bplays? the main melody\b", "leads the arrangement", s, flags=re.I)
    extra = extra.strip().strip(",").strip()
    return f"{extra}, {s}" if extra else s


def resolve(genre: str, extra: str, tempo: str, tempo_bpm: int, mode: str,
            instrumental: bool = True) -> tuple[str, int, str, str, str]:
    """Return (style, tempo_bpm for ABC Vocal -> Ins, chords option, YuE2 mode, info line)."""
    if genre == CUSTOM:
        style, preset_bpm, preset_mode = extra.strip(), 0, "melody"
        title = "custom style"
    else:
        entry = find_genre(genre)
        if entry is None:
            raise ValueError(f"genre {genre!r} is not in genres.json — refresh the ComfyUI page")
        genre = display_name(entry)
        if instrumental:
            style = with_extra(entry["style"], extra)
        else:
            style = vocal_style(entry["style"], extra)
        preset_bpm, preset_mode = int(entry["bpm"]), entry["mode"]
        title = genre
    out_bpm = {TEMPO_PRESET: preset_bpm, TEMPO_SCORE: 0, TEMPO_CUSTOM: int(tempo_bpm)}[tempo]
    out_mode = preset_mode if mode == MODE_PRESET else mode
    chords = CHORDS_STRIP if out_mode == "melody" else CHORDS_KEEP
    tempo_text = f"{out_bpm} BPM" if out_bpm else "score tempo"
    info = f"{title} · {tempo_text} · {out_mode} · chords: {chords.split(' — ')[0]}"
    return style, out_bpm, chords, out_mode, info
