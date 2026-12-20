"""ABC score tools for YuE2 instrumental covers.

YuE2 scores declare two voices, ``Vocal`` and ``Ins``. The model sings whenever the
Vocal voice carries notes, even with an empty lyrics field. Instrumental scores
written by YuE2 itself keep only chord symbols and full-bar rests in Vocal and put
the whole melody into Ins. ``vocal_to_ins`` rewrites a score into that shape.
"""

from __future__ import annotations

import re
from fractions import Fraction

_TOKEN = re.compile(
    r"(?P<field>\[[A-Za-z]:[^\]]*\])"
    r'|(?P<chord>"[^"]*")'
    r"|(?P<mrest>Z\d*)"
    r"|(?P<note>[\^_=]*(?P<pitch>[A-Ga-gz])[',]*(?P<num>\d*)(?P<slash>/*)(?P<den>\d*))"
    r"|(?P<tie>-)"
    r"|(?P<space>\s+)"
)
_VOICE_LINE = re.compile(r"^V:\s*(Vocal|Ins)\s*$")
_TEMPO_LINE = re.compile(r"^Q:\s*1/4\s*=\s*\d+\s*$")
_INLINE_TEMPO = re.compile(r"\[Q:\s*1/4\s*=\s*\d+\s*\]")
# a field line inside the tune body: K: (key change), M:, L:, Q:, ... SheetSage2 writes key changes this way
_FIELD_LINE = re.compile(r"^[A-Za-z]:")
_UNIT = Fraction(1, 16)


class ABCFormatError(ValueError):
    pass


def _is_field(line: str) -> bool:
    return bool(_FIELD_LINE.match(line))


def _is_lyrics(line: str) -> bool:
    return line.startswith(("w:", "W:"))


def _unit_of(line: str) -> Fraction | None:
    m = re.match(r"^L:\s*(\d+)\s*/\s*(\d+)\s*$", line)
    return Fraction(int(m.group(1)), int(m.group(2))) if m else None


def _apply_field(line: str, bar_len: Fraction, unit: Fraction) -> tuple[Fraction, Fraction]:
    """Bar length and unit after a body field line (M: changes the meter, L: the unit)."""
    if line.startswith("M:"):
        return _meter_bar_len(line, unit), unit
    new_unit = _unit_of(line)
    if new_unit:
        return bar_len * unit / new_unit, new_unit
    return bar_len, unit


_MREST = re.compile(r"\s*((?:\[[A-Za-z]:[^\]]*\]\s*)*)Z(\d*)\s*")


def _mrest(bar: str) -> tuple[list[str], int] | None:
    """A multi-bar rest 'Z4' (optionally after inline fields '[K:..]Z4'): (fields, bar count), else None."""
    m = _MREST.fullmatch(bar)
    if not m:
        return None
    return re.findall(r"\[[A-Za-z]:[^\]]*\]", m.group(1)), int(m.group(2) or 1)


def _retempo(line: str, bpm: int) -> str:
    """With a tempo override, tempo changes inside the body follow it too (no sudden jump mid-track)."""
    if _TEMPO_LINE.match(line):
        return f"Q:1/4={bpm}"
    return _INLINE_TEMPO.sub(f"[Q:1/4={bpm}]", line)


def _duration(m: re.Match) -> Fraction:
    num = int(m.group("num")) if m.group("num") else 1
    if m.group("slash"):
        den = int(m.group("den")) if m.group("den") else 2 ** len(m.group("slash"))
        return Fraction(num, den)
    return Fraction(num)


def _parse_bar(bar: str) -> tuple[list[tuple[Fraction, str]], Fraction, int, list[tuple[Fraction, str]]]:
    """Return chord symbols with their onsets, bar length in L units, note count and inline fields ([K:..])."""
    t, chords, notes, fields, pos = Fraction(0), [], 0, [], 0
    while pos < len(bar):
        m = _TOKEN.match(bar, pos)
        if not m:
            raise ABCFormatError(f"unsupported ABC token {bar[pos:pos + 15]!r} in bar {bar!r}")
        pos = m.end()
        if m.group("field"):
            fields.append((t, m.group("field")))
        elif m.group("chord"):
            chords.append((t, m.group("chord")))
        elif m.group("note"):
            if m.group("pitch") != "z":
                notes += 1
            t += _duration(m)
    return chords, t, notes, fields


def _rest(length: Fraction) -> str:
    if length <= 0:
        return ""
    if length == 1:
        return "z"
    if length.denominator == 1:
        return f"z{length.numerator}"
    return f"z{length.numerator}/{length.denominator}"


def _chords_and_rests(line: str, bar_len: Fraction, keep_chords: bool = True) -> str:
    bars = []
    for bar in line.split("|"):
        if not bar.strip() or _mrest(bar):
            bars.append(bar)
            continue
        chords, total, _, fields = _parse_bar(bar)
        total = total or bar_len
        if not keep_chords:
            chords = []
        pieces, t = [], Fraction(0)
        # inline fields go before a chord at the same onset; both stay at their place in the bar
        for onset, _order, text in sorted([(o, 0, f) for o, f in fields] + [(o, 1, c) for o, c in chords]):
            pieces += [_rest(onset - t), text]
            t = onset
        pieces.append(_rest(total - t))
        bars.append("".join(pieces))
    return "|".join(bars)


class _Ev:
    """One note or rest: start and duration in L units; pitch is None for a rest."""

    __slots__ = ("start", "dur", "pitch", "tie", "src")

    def __init__(self, start, dur, pitch=None, tie=False, src=None):
        self.start, self.dur, self.pitch, self.tie, self.src = start, dur, pitch, tie, src

    @property
    def end(self):
        return self.start + self.dur


def _bar_events(bar: str) -> tuple[list[_Ev], Fraction, list[tuple[Fraction, str]]]:
    t, events, fields, pos = Fraction(0), [], [], 0
    while pos < len(bar):
        m = _TOKEN.match(bar, pos)
        if not m:
            raise ABCFormatError(f"unsupported ABC token {bar[pos:pos + 15]!r} in bar {bar!r}")
        pos = m.end()
        if m.group("field"):
            fields.append((t, m.group("field")))
        elif m.group("note"):
            d = _duration(m)
            dur_len = len(m.group("num")) + len(m.group("slash")) + len(m.group("den"))
            token = m.group("note")[: len(m.group("note")) - dur_len]
            events.append(_Ev(t, d, None if m.group("pitch") == "z" else token))
            t += d
        elif m.group("tie") and events and events[-1].pitch:
            events[-1].tie = True
    return events, t, fields


def _voice_bars(lines: list[str], bar_len: Fraction, unit: Fraction = _UNIT):
    """Flatten a voice block into [(events, length, inline fields)] plus its line structure:
    ("F", field line) for body fields (K:, M:, L:, Q: ...) and ("bars", count, bar_len) for content lines."""
    bars, line_bars = [], []
    for line in lines:
        if _is_field(line):
            bar_len, unit = _apply_field(line, bar_len, unit)
            line_bars.append(("F", line, bar_len))
            continue
        count = 0
        for bar in line.split("|"):
            if not bar.strip():
                continue
            z = _mrest(bar)
            if z:
                fields, n = z
                for j in range(n):
                    bars.append(([], bar_len, [(Fraction(0), f) for f in fields] if j == 0 else []))
                    count += 1
            else:
                events, length, fields = _bar_events(bar)
                bars.append((events, length or bar_len, fields))
                count += 1
        line_bars.append(("bars", count, bar_len))
    return bars, line_bars


def _field_positions(line_bars) -> list[tuple[int, str]]:
    """(bar index, field line) for the field lines of a voice block, lyrics lines excluded."""
    out, k = [], 0
    for entry in line_bars:
        if entry[0] == "F":
            if not _is_lyrics(entry[1]):
                out.append((k, entry[1]))
        else:
            k += entry[1]
    return out


def _covering(events: list[_Ev], t: Fraction):
    return next((e for e in events if e.start <= t < e.end), None)


def _merge_bar(vocal: list[_Ev], ins: list[_Ev], length: Fraction) -> list[_Ev]:
    """Vocal notes win; Ins notes fill the Vocal rests (cut where a Vocal note sounds)."""
    cuts = {Fraction(0), length}
    for e in vocal + ins:
        cuts.update(x for x in (e.start, e.end) if 0 <= x <= length)
    cuts = sorted(cuts)
    out: list[_Ev] = []
    for a, b in zip(cuts, cuts[1:]):
        v, i = _covering(vocal, a), _covering(ins, a)
        if v is not None and v.pitch:
            piece = _Ev(a, b - a, v.pitch, src=("v", id(v), v))
        elif i is not None and i.pitch:
            piece = _Ev(a, b - a, i.pitch, src=("i", id(i), i))
        else:
            piece = _Ev(a, b - a)
        prev = out[-1] if out else None
        if prev is not None and prev.end == a and (
            (prev.pitch is None and piece.pitch is None)
            or (prev.src and piece.src and prev.src[:2] == piece.src[:2])
        ):
            prev.dur += piece.dur
        else:
            out.append(piece)
    for e in out:
        if e.src is not None:
            e.tie = e.src[2].tie and e.end == e.src[2].end
    return out


def _dur_str(d: Fraction) -> str:
    if d == 1:
        return ""
    if d.denominator == 1:
        return str(d.numerator)
    return f"{d.numerator}/{d.denominator}"


def _format_bar(events: list[_Ev], fields: list[tuple[Fraction, str]] = ()) -> str:
    """One bar of notes and rests; inline fields ([K:..]) are written back at their onsets."""
    if all(e.pitch is None for e in events) and not fields:
        return "Z"
    pending = sorted(fields)
    parts, rest = [], Fraction(0)

    def flush_fields(upto):
        nonlocal rest
        while pending and pending[0][0] <= upto:
            if rest:
                parts.append(_rest(rest))
                rest = Fraction(0)
            parts.append(pending.pop(0)[1])

    for e in events:
        flush_fields(e.start)
        if e.pitch is None:
            rest += e.dur
            continue
        if rest:
            parts.append(_rest(rest))
            rest = Fraction(0)
        parts.append(e.pitch + _dur_str(e.dur) + ("-" if e.tie else ""))
    end = events[-1].end if events else Fraction(0)
    flush_fields(end)
    if rest:
        parts.append(_rest(rest))
    return "".join(parts)


def _fix_ties(bars: list[list[_Ev]]) -> None:
    """Keep a tie only if the next sounding event is the same pitch starting right after it."""
    flat = [e for bar in bars for e in bar]
    for e, nxt in zip(flat, flat[1:] + [None]):
        if e.tie and (nxt is None or nxt.pitch != e.pitch or nxt.start != 0 and nxt.start != e.end):
            e.tie = False


def _count_notes(lines: list[str]) -> int:
    total = 0
    for line in lines:
        if _is_field(line):
            continue
        for bar in line.split("|"):
            if bar.strip() and not _mrest(bar):
                total += _parse_bar(bar)[2]
    return total


def _meter_bar_len(line: str, unit: Fraction = _UNIT) -> Fraction:
    meter = line[2:].strip()
    meter = {"C": "4/4", "C|": "2/2"}.get(meter, meter)
    try:
        num, den = meter.split("/")
        return Fraction(int(num), int(den)) / unit
    except ValueError:
        raise ABCFormatError(f"unsupported meter line {line!r}") from None


def _header_unit(header: list[str]) -> Fraction:
    for line in header:
        m = re.match(r"^L:\s*(\d+)\s*/\s*(\d+)\s*$", line)
        if m:
            return Fraction(int(m.group(1)), int(m.group(2)))
    return _UNIT


def vocal_to_ins(abc: str, tempo_bpm: int = 0, strip_chords: bool = False) -> tuple[str, str]:
    """Move the Vocal melody into Ins; Vocal keeps chord symbols (or nothing) and rests.

    Note by note, as in the YuE2 authors' instrumental workflow: every Vocal note goes
    to Ins unchanged; Ins notes stay where the Vocal rests and are cut only for the time
    a Vocal note sounds. ``strip_chords`` removes chord symbols (for YuE2 ``melody`` mode).
    ``tempo_bpm`` > 0 replaces the ``Q:1/4=`` header. Returns (abc, report).
    """
    lines = abc.splitlines()
    try:
        head_end = next(i for i, line in enumerate(lines) if line.startswith("K:")) + 1
    except StopIteration:
        raise ABCFormatError("no K: line, not a YuE2 ABC score") from None
    header, body = lines[:head_end], lines[head_end:]

    unit = _header_unit(header)
    default_bar = Fraction(4, 4) / unit
    for line in header:
        if line.startswith("M:"):
            default_bar = _meter_bar_len(line, unit)
    if tempo_bpm > 0:
        header = [f"Q:1/4={tempo_bpm}" if _TEMPO_LINE.match(line) else line for line in header]

    items, current = [], None
    for line in body:
        voice = _VOICE_LINE.match(line.strip())
        if line.startswith("%") or not line.strip():
            items.append(("text", line))
            current = None
        elif voice:
            current = [voice.group(1), []]
            items.append(("block", current))
        elif current is None and _is_field(line):
            items.append(("field", line))  # a field between blocks (e.g. a key change) applies to what follows
        elif current is None:
            raise ABCFormatError(f"content outside a voice block: {line!r}")
        else:
            current[1].append(line)

    out = header[:]
    stats = {"moved": 0, "blocks": 0, "kept": 0, "cut": 0, "dropped": 0, "fallback": 0, "fallback_lost": 0,
             "fields": 0, "ins_fields": 0}
    bar_len = default_bar
    unchord = (lambda s: s if _is_field(s) else re.sub(r'"[^"]*"', "", s)) if strip_chords else (lambda s: s)
    i = 0
    while i < len(items):
        kind, value = items[i]
        if kind == "text":
            out.append(value)
            i += 1
            continue
        if kind == "field":
            bar_len, unit = _apply_field(value, bar_len, unit)
            stats["fields"] += 1
            out.append(value)
            i += 1
            continue
        nxt = items[i + 1] if i + 1 < len(items) else None
        if value[0] != "Vocal" or nxt is None or nxt[0] != "block" or nxt[1][0] != "Ins":
            raise ABCFormatError("expected Vocal/Ins block pairs")
        vocal, ins = value[1], nxt[1][1]
        block_bar_len, block_unit = bar_len, unit
        for line in vocal:
            if _is_field(line):
                bar_len, unit = _apply_field(line, bar_len, unit)
        v_fields = [line for line in vocal if _is_field(line) and not _is_lyrics(line)]
        stats["fields"] += len(v_fields)

        if not _count_notes(vocal):
            out += ["V: Vocal", *[unchord(line) for line in vocal], "V: Ins", *[unchord(line) for line in ins]]
            i += 2
            continue

        stats["blocks"] += 1
        new_vocal, cur, cur_unit = [], block_bar_len, block_unit
        for line in vocal:
            if _is_field(line):
                cur, cur_unit = _apply_field(line, cur, cur_unit)
                new_vocal.append(line)
            else:
                new_vocal.append(_chords_and_rests(line, cur, keep_chords=not strip_chords))

        v_bars, v_lines = _voice_bars(vocal, block_bar_len, block_unit)
        i_bars, i_lines = _voice_bars(ins, block_bar_len, block_unit)
        # field lines only Ins has (e.g. a key change at the end of the Ins block) stay at their bar position
        v_pos, ins_only = _field_positions(v_lines), []
        for p in _field_positions(i_lines):
            if p in v_pos:
                v_pos.remove(p)
            else:
                ins_only.append(p)
        stats["ins_fields"] += len(ins_only)
        stats["moved"] += sum(1 for evs, _, _ in v_bars for e in evs if e.pitch)
        if len(v_bars) != len(i_bars) or any(vl != il for (_, vl, _), (_, il, _) in zip(v_bars, i_bars)):
            stats["fallback"] += 1
            stats["fallback_lost"] += _count_notes(ins)
            new_ins = [line if _is_field(line) else re.sub(r'"[^"]*"', "", line)
                       for line in vocal if not _is_lyrics(line)] + [line for _, line in ins_only]
        else:
            merged = [_merge_bar(ve, ie, length) for (ve, length, _), (ie, _, _) in zip(v_bars, i_bars)]
            bar_fields = [vf or inf for (_, _, vf), (_, _, inf) in zip(v_bars, i_bars)]
            _fix_ties(merged)
            for ie, _, _ in i_bars:
                for note in (e for e in ie if e.pitch):
                    kept_len = sum(p.dur for bar in merged for p in bar if p.src and p.src[1] == id(note))
                    if kept_len == note.dur:
                        stats["kept"] += 1
                    elif kept_len:
                        stats["cut"] += 1
                    else:
                        stats["dropped"] += 1
            def bars_line(a, b):
                return "|".join(_format_bar(merged[j], bar_fields[j]) for j in range(a, b)) + "|"

            pending = sorted(ins_only, key=lambda p: p[0])

            def take(upto):
                lines_out = []
                while pending and pending[0][0] <= upto:
                    lines_out.append(pending.pop(0)[1])
                return lines_out

            new_ins, k = [], 0
            for entry in v_lines:
                if entry[0] == "F":
                    new_ins += take(k)
                    if not _is_lyrics(entry[1]):
                        new_ins.append(entry[1])
                    continue
                start, end = k, k + entry[1]
                new_ins += take(start)
                seg = start
                while pending and pending[0][0] < end:
                    pos = pending[0][0]
                    new_ins.append(bars_line(seg, pos))
                    new_ins += take(pos)
                    seg = pos
                if end > seg:
                    new_ins.append(bars_line(seg, end))
                k = end
            new_ins += [line for _, line in pending]  # after the last bar: applies to the next block
        out += ["V: Vocal", *new_vocal, "V: Ins", *new_ins]
        i += 2

    if tempo_bpm > 0:
        out = out[:len(header)] + [_retempo(line, tempo_bpm) for line in out[len(header):]]
    result = "\n".join(out) + ("\n" if abc.endswith("\n") else "")
    tempo = next((line for line in header if line.startswith("Q:")), "Q: —")
    lines_report = [
        f"Melody Vocal → Ins: {stats['moved']} notes ({stats['blocks']} blocks).",
        f"Ins notes under the melody: kept whole {stats['kept']}, cut {stats['cut']}, "
        f"dropped {stats['dropped']} (fully covered by the melody).",
    ]
    if stats["fields"]:
        lines_report.append(f"Key/meter changes inside the score: {stats['fields']} — kept in both voices.")
    if stats["ins_fields"]:
        lines_report.append(f"Key/meter lines only in Ins: {stats['ins_fields']} — kept at their place.")
    if stats["fallback"]:
        lines_report.append(
            f"Blocks with mismatched bars: {stats['fallback']} — Ins replaced by the melody there "
            f"(Ins notes lost: {stats['fallback_lost']})."
        )
    lines_report += [
        f"Chords: {'stripped' if strip_chords else 'kept'}.",
        f"Notes in Vocal after transfer: {_count_notes_voice(result, 'Vocal')}; in Ins: {_count_notes_voice(result, 'Ins')}.",
        f"Tempo: {tempo}",
    ]
    return result, "\n".join(lines_report)


def keep_melody(abc: str, tempo_bpm: int = 0, strip_chords: bool = False) -> tuple[str, str]:
    """Vocal cover path: leave the Vocal melody where it is; only the tempo and chord symbols change."""
    lines = abc.splitlines()
    try:
        head_end = next(i for i, line in enumerate(lines) if line.startswith("K:")) + 1
    except StopIteration:
        raise ABCFormatError("no K: line, not a YuE2 ABC score") from None
    header, body = lines[:head_end], lines[head_end:]
    if tempo_bpm > 0:
        header = [f"Q:1/4={tempo_bpm}" if _TEMPO_LINE.match(line) else line for line in header]
        body = [_retempo(line, tempo_bpm) for line in body]
    if strip_chords:
        body = [line if line.startswith("%") or _is_field(line) else re.sub(r'"[^"]*"', "", line) for line in body]
    result = "\n".join(header + body) + ("\n" if abc.endswith("\n") else "")
    tempo = next((line for line in header if line.startswith("Q:")), "Q: —")
    report = "\n".join([
        "Melody transfer is off (vocal cover): the Vocal part is untouched.",
        f"Chords: {'stripped' if strip_chords else 'kept'}.",
        f"Notes in Vocal: {_count_notes_voice(result, 'Vocal')}; in Ins: {_count_notes_voice(result, 'Ins')}.",
        f"Tempo: {tempo}",
    ])
    return result, report


_ABC_FENCE = re.compile(r"^```abc[ \t]*\r?\n(.*?)\r?\n```[ \t]*$", re.S | re.M)


def load_abc(path: str) -> str:
    """Read an ABC score: the first ```abc block of a Markdown file, or a whole .abc/.txt file."""
    from pathlib import Path

    p = Path(path.strip().strip('"'))
    if not p.is_file():
        raise ABCFormatError(f"score file not found: {p}")
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".md":
        m = _ABC_FENCE.search(text)
        if not m:
            raise ABCFormatError(f"{p.name} has no ```abc block")
        text = m.group(1) + "\n"
    if not re.search(r"^K:", text, re.M) or not re.search(r"^V:\s*Vocal\s*$", text, re.M):
        raise ABCFormatError(f"{p.name}: not a YuE2 ABC score (no K: or V: Vocal)")
    return text


def file_fingerprint(path: str) -> str:
    import hashlib
    from pathlib import Path

    p = Path(path.strip().strip('"'))
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return f"missing:{p}"


_BPM = re.compile(r"(?i)(?:,\s*)?\b\d{2,3}(?:\s*[-–—]\s*\d{2,3})?\s*bpm\b")
_Q_TEMPO = re.compile(r"^Q:\s*1/4\s*=\s*(\d+)\s*$", re.M)


def score_tempo(abc: str) -> int | None:
    m = _Q_TEMPO.search(abc)
    return int(m.group(1)) if m else None


def sync_style_bpm(style: str, bpm: int | None) -> str:
    """Drop every BPM mention from ``style`` and append ``<bpm> BPM``.

    YuE2 needs the style BPM to match the score tempo: without it the melody is not
    recognisable, with a mismatch it renders a short garbled clip.
    """
    if bpm is None:
        return style
    cleaned = _BPM.sub("", style)
    cleaned = re.sub(r"\s*,\s*(,\s*)+", ", ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip().strip(",").strip()
    return f"{cleaned}, {bpm} BPM" if cleaned else f"{bpm} BPM"


_AUDIO_EXT = (".mp3", ".flac", ".wav", ".ogg", ".opus", ".m4a", ".aac")


def save_abc_next_to_audio(output_dir: str, filename_prefix: str, abc: str, max_age_s: float = 600.0,
                           now: float | None = None) -> str:
    """Write ``abc`` as ``<stem>.abc`` next to the newest audio saved with ``filename_prefix``.

    ``filename_prefix`` is the same value as in the audio save node (e.g. ``audio/YuE2_instrumental``).
    If no fresh audio file is found, the score is saved as ``<prefix>_abc_<timestamp>.abc``.
    An existing file is never overwritten. Returns the written (or matching existing) path.
    """
    import time
    from pathlib import Path

    root = Path(output_dir).resolve()
    base = (root / filename_prefix.strip().strip("/\\")).resolve()
    if root != base and root not in base.parents:
        raise ABCFormatError(f"filename_prefix points outside the output folder: {filename_prefix}")
    folder, stem = base.parent, base.name
    now = time.time() if now is None else now
    pattern = re.compile(rf"^{re.escape(stem)}_\d+_?$")

    candidates = []
    if folder.is_dir():
        for f in folder.iterdir():
            if f.suffix.lower() in _AUDIO_EXT and pattern.match(f.stem) and now - f.stat().st_mtime <= max_age_s:
                candidates.append(f)
    if candidates:
        target = max(candidates, key=lambda f: f.stat().st_mtime).with_suffix(".abc")
    else:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{stem}_abc_{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}.abc"

    if target.exists():
        if target.read_text(encoding="utf-8") == abc:
            return str(target)
        n = 2
        while (alt := target.with_name(f"{target.stem}.{n}.abc")).exists():
            n += 1
        target = alt
    target.write_text(abc, encoding="utf-8")
    return str(target)


def list_tracks(output_dir: str, limit: int = 50, folder: str = "audio") -> list[dict]:
    """Newest audio files under ``<output>/<folder>`` (recursively), for the player in "Save (YuE2)".

    ``subfolder`` is relative to the output folder, as ComfyUI's ``/view`` expects it.
    """
    from pathlib import Path

    root = Path(output_dir).resolve()
    base = root / folder
    if not base.is_dir():
        return []
    files = []
    for f in base.rglob("*"):
        if f.suffix.lower() in _AUDIO_EXT and f.is_file():
            files.append((f.stat(), f))
    files.sort(key=lambda x: x[0].st_mtime, reverse=True)
    return [{"name": f.stem, "filename": f.name, "subfolder": f.parent.relative_to(root).as_posix(),
             "mtime": st.st_mtime, "size": st.st_size, "has_abc": f.with_suffix(".abc").is_file()}
            for st, f in files[:limit]]


def read_track_abc(output_dir: str, subfolder: str, filename: str) -> str | None:
    """The ``<stem>.abc`` saved next to an audio file in the output folder, or None if there is none."""
    from pathlib import Path

    root = Path(output_dir).resolve()
    audio = (root / subfolder / Path(filename).name).resolve()
    if root not in audio.parents:
        raise ValueError(f"the track is outside the output folder: {subfolder}/{filename}")
    abc = audio.with_suffix(".abc")
    return abc.read_text(encoding="utf-8") if abc.is_file() else None


def _count_notes_voice(abc: str, voice: str) -> int:
    lines = abc.splitlines()
    body_start = next((i + 1 for i, line in enumerate(lines) if line.startswith("K:")), 0)
    current, total = None, 0
    for line in lines[body_start:]:
        m = _VOICE_LINE.match(line.strip())
        if m:
            current = m.group(1)
        elif current == voice and line.strip() and not line.startswith("%") and not _is_field(line):
            total += _count_notes([line])
    return total
