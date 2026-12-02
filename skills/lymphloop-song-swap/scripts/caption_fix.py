#!/usr/bin/env python3
"""Rewrite only the conflicting caption WORDS (2026-11-21, user picked option B).

The grafted song sings LymphLoop's words, but a kept source shot can still show the old caption ("Prickly" over the
cleavers animation of 2799042573824154 at 3:36:26). Only the replaced word is touched: it is found in the caption
line's own pixels (one column run of white letters or highlight box per word), erased with LaMa (vendored from
lymphloop-swap-claude), and the new word is drawn at the same letter height and baseline -- white bold, on the
highlight box when the old word was the one being sung. The rest of the line keeps its source pixels. Since 2026-11-21 (user: "把生成段的字幕补上") caption_copy.py first copies the source captions
onto the generated shots; with include_generated=True those copied lines are rewritten here the same way.

Word map: from the locked lyrics map, the replaced tokens of each changed line (Stillingia -> Dandelion,
Prickly Ash -> Burdock Root, Lymphoria -> LymphLoop ...). Frames looked at: each changed line's sung time
(+-0.5 s), minus the generated spans of the edit plan unless their captions were copied in.
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import caption_clean as cc
import caption_lama
from runtime_state import atomic_json, file_sha256

# bold sans closest to the karaoke captions (geometric bold); Windows bold sans & packaged Liberation Sans Bold fallback
FONTS = [
    ('/System/Library/Fonts/Avenir Next.ttc', 0),
    ('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 0),
    ('C:/Windows/Fonts/arialbd.ttf', 0),
    ('C:/Windows/Fonts/segoeuib.ttf', 0),
    (str(Path(__file__).resolve().parents[1] / 'assets/fonts/LiberationSans-Bold.ttf'), 0),
]


WORD = r"[A-Za-z0-9áéíóúñüÁÉÍÓÚÑÜ']+"
BOUNDARY = '|'          # sentence/clause punctuation in a lyric line, kept as one token so diffs cannot cross it


def tokens(text):
    return re.findall(WORD, text)


def rapidocr_text():
    """True when caption OCR runs on RapidOCR (Linux / Windows, or REPLACE_PRODUCT_OCR_BACKEND=rapidocr).

    The 2026-12-01 RapidOCR fixes (respace, clause boundaries in the word map) apply only then; with macOS Vision every
    result is exactly what it was before them, so Mac runs of this skill are not changed."""
    return not cc.use_vision_ocr()


def clause_tokens(text):
    """Words plus one BOUNDARY token per run of . ! ? ; : , -- "a liquid dropper. Stillingia" stays two clauses."""
    out = []
    for m in re.finditer(WORD + r"|[.!?;:,]+", text):
        tok = m.group(0)
        if re.fullmatch(WORD, tok):
            out.append(tok)
        elif out and out[-1] != BOUNDARY:
            out.append(BOUNDARY)
    return out


# common words never rewritten on their own (a two-word swap "bottle and" -> "box from" must not turn every "and" into "from")
STOP = {
    'and', 'the', 'for', 'from', 'her', 'his', 'you', 'your', 'with', 'out', 'off', 'one', 'are', 'was', 'but', 'not',
    'root', 'leaf', 'bark',
    'de', 'la', 'el', 'en', 'un', 'una', 'con', 'por', 'para', 'del', 'los', 'las', 'al', 'que', 'tus', 'sus', 'mis',
    'este', 'esta', 'eso', 'esa', 'como', 'más', 'mas', 'pero', 'sin', 'solo', 'sólo', 'son', 'fue', 'era', 'hay',
    'raíz', 'raiz', 'hoja', 'corteza',
}


def word_map(lyrics_map, clauses=None):
    """{old lower word: new word} from the replace operations of every changed, non-deleted line.
    clauses: split the diff at sentence punctuation; default on with RapidOCR only (macOS Vision unchanged)."""
    split = clause_tokens if (rapidocr_text() if clauses is None else clauses) else tokens
    out = {}
    for row in lyrics_map.get('lines', []):
        if not row.get('changed') or row.get('deleted'):
            continue
        # lyric_original is the real lyric; original_text may be the ASR hearing ("quickly ash", "for her still
        # injure") which mapped "ash" -> "root" and "a" -> "her" on film 2799042573824154
        # sentence punctuation is kept as a boundary token: without it "a liquid dropper. Stillingia ..." ->
        # "a stick pack. Burdock ..." diffed into one phrase "dropper stillingia" -> "stick pack Burdock" and the caption
        # line "A LIQUID DROPPER" (the line breaks at the full stop) never matched (992230357227349, 2026-12-01)
        a = split(row.get('lyric_original') or row['original_text'])
        b = split(row['revised_text'])
        for tag, i0, i1, j0, j1 in difflib.SequenceMatcher(None, [t.lower() for t in a], [t.lower() for t in b], autojunk=False).get_opcodes():
            if tag != 'replace':
                continue
            old = [t for t in a[i0:i1] if t != BOUNDARY]
            new = [t for t in b[j0:j1] if t != BOUNDARY]
            if not old or not new:
                continue
            # single words map alone; anything longer maps only as the whole phrase ("half a dropper" word by word
            # turned every caption "a" into "stick", and "your body" into "pack body")
            out[' '.join(old).lower()] = ' '.join(new)
            if len(old) == len(new) == 2 and all(len(o) >= 3 for o in old):
                out.update({o.lower(): n for o, n in zip(old, new)})   # "Prickly Ash" captions arrive one word at a time
    # a lone short word ("a", "and") is never rewritten: it appears in unrelated captions
    return {k: v for k, v in out.items() if k and v and k != v.lower()
            and (' ' in k or (len(k) >= 3 and k not in STOP))}


def match_case(old, new):
    """Prickly -> Burdock, PRICKLY -> BURDOCK, prickly -> burdock."""
    if old.isupper() and len(old) > 1: return new.upper()
    if old[:1].isupper(): return ' '.join(w[:1].upper() + w[1:] for w in new.split())
    return new.lower() if old.islower() else new


def spans_to_check(windows, fps, frame_count, generated, pad=0.5):
    """windows: the graft report's replace windows (ASR-refined sung times; Gemini's line times drift)."""
    spans = []
    for row in windows:
        pieces = [(max(0, round((row['start_s'] - pad) * fps)), min(frame_count, round((row['end_s'] + pad) * fps)))]
        for g0, g1 in sorted(generated):          # kept source picture only: subtract every generated span
            pieces = [p for a, b in pieces for p in ((a, min(b, g0)), (max(a, g1), b)) if p[1] > p[0]]
        spans.extend(pieces)
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], b)
        else: merged.append([a, b])
    return merged


def font(size):
    path, index = next(((f, i) for f, i in FONTS if Path(f).is_file()), (None, 0))
    return ImageFont.truetype(path, max(6, int(round(size))), index=index) if path else ImageFont.load_default()


def line_highlight(frame, box):
    """Highlight colour of this caption box when the film-wide one is not known: its saturated pixels, padded."""
    x, y, w, h = box
    return box_colour(frame, (max(0, x - 6), max(0, y - 8), w + 12, h + 16))


def box_colour(frame, box):
    """Median colour of the caption box if it is a saturated highlight box, else None (plain white caption)."""
    x, y, w, h = box
    patch = frame[y:y + h, x:x + w].reshape(-1, 3).astype(int)
    if not len(patch): return None
    sat = patch.max(1) - patch.min(1)
    coloured = patch[sat > 60]
    return np.median(coloured, axis=0) if len(coloured) > patch.shape[0] * 0.3 else None


# ---- word-level replacement (2026-11-21): only the replaced word is erased and drawn again; the rest of the line keeps
# the source pixels. Redrawing whole OCR lines drew OCR misreads ("DEdittle box", "BUR LymphLoop"), lost the sung-word
# highlight box, shrank the text and erased the neighbouring caption line ("It's called") on 2799042573824154.

def word_edits(text, mapping):
    """[(start, end, new)] character spans of `text` to replace, longest keys first, never overlapping."""
    spans = []
    for k in sorted(mapping, key=len, reverse=True):
        for m in re.finditer(r'(?i)\b' + re.escape(k) + r'\b', text):
            if all(m.end() <= a or m.start() >= b for a, b, _ in spans):
                spans.append((m.start(), m.end(), match_case(m.group(0), mapping[k])))
    return sorted(spans)


def _runs(cols, gap):
    """Column runs of True, gaps shorter than `gap` bridged."""
    idx = np.flatnonzero(cols)
    if not len(idx): return []
    runs, a, p = [], idx[0], idx[0]
    for c in idx[1:]:
        if c - p > gap: runs.append((a, p + 1)); a = c
        p = c
    runs.append((a, p + 1))
    return runs


def word_runs(white, green, h, span=None):
    """[(x0, x1, lit)] one per word, left to right. Words are split on the white letters alone (letters inside a word
    are 1-3 px apart, words about a fifth of the letter height). Karaoke captions highlight the word being sung, the
    newest one -- the last of the line -- so only that word can sit on the highlight box, and its box is measured to
    the RIGHT of its letters: a green dress behind "little" in "little bottle" (2799042573824154, 3:30) matched the
    box colour and turned the whole line into one highlighted word."""
    runs = [[a, b, False] for a, b in _runs(white.sum(axis=0) >= 2, max(3, int(.18 * h)))]
    if span is not None:                         # light things beside the line (a bright packet edge) are not words
        runs = [r for r in runs if min(r[1], span[1]) - max(r[0], span[0]) >= .5 * (r[1] - r[0])]
    if runs and green.any():
        gcols = green.mean(axis=0) >= .45
        a, b, _ = runs[-1]
        skip = 0                                 # an anti-aliased letter edge may sit between the letters and the box
        while skip < 3 and b + skip < len(gcols) and not gcols[b + skip]: skip += 1
        pad = 0
        while b + skip + pad < len(gcols) and gcols[b + skip + pad]: pad += 1
        pad += skip
        inside = green[:, a:b].mean() >= .2
        if pad - skip >= 3 and inside:
            runs[-1] = [max(0, a - pad), min(len(gcols), b + pad), True]
    return [tuple(r) for r in runs]


def sung_word(token, vocab):
    t = re.sub(r"[^a-z0-9áéíóúñü']", '', token.lower())
    return bool(t) and (t in vocab or any(difflib.SequenceMatcher(None, t, v).ratio() >= .75 for v in vocab if abs(len(v) - len(t)) <= 3))


def lyric_vocab(lyrics_map):
    return {t.lower() for row in lyrics_map.get('lines', []) for key in ('original_text', 'lyric_original', 'revised_text')
            for t in tokens(row.get(key) or '')}


def _split_into_words(core, vocab, longest):
    """Fewest lyric words that spell `core` end to end, as slices of `core`; None if they cannot."""
    low = core.lower()
    n = len(low)
    best = [None] * (n + 1)          # best[i]: fewest words covering low[:i], with the cut before the last one
    best[0] = (0, -1)
    for i in range(1, n + 1):
        for j in range(max(0, i - longest), i):
            if best[j] is not None and low[j:i] in vocab and (best[i] is None or best[j][0] + 1 < best[i][0]):
                best[i] = (best[j][0] + 1, j)
    if best[n] is None:
        return None
    cuts, i = [], n
    while i > 0:
        j = best[i][1]
        cuts.append(core[j:i])
        i = j
    return cuts[::-1]


def respace(text, vocab):
    """Put back the spaces Linux RapidOCR drops between tightly set all-caps caption words, from the lyric words:
    'PRICKLYASHBARKRESTARTS' -> 'PRICKLY ASH BARK RESTARTS', 'I PUTASMALLDARK' -> 'I PUT A SMALL DARK'.

    macOS Vision keeps those spaces; RapidOCR does not, and the run-together line then looked like a lone all-caps
    watermark word and matched no word of the map, so 48 kept frames of 992230357227349 (2026-12-01) kept the
    competitor's caption. A token that is already a lyric word, is short, or cannot be spelled end to end by lyric
    words is left exactly as read."""
    if not vocab:
        return text
    longest = max(len(v) for v in vocab)

    def fix(m):
        tok = m.group(0)
        lead = re.match(r"^[^A-Za-z0-9áéíóúñüÁÉÍÓÚÑÜ]*", tok).group(0)
        trail = re.search(r"[^A-Za-z0-9áéíóúñüÁÉÍÓÚÑÜ]*$", tok).group(0)
        core = tok[len(lead):len(tok) - len(trail)] if trail else tok[len(lead):]
        if len(core) < 6 or core.lower() in vocab or not re.fullmatch(WORD, core):
            return tok
        parts = _split_into_words(core, vocab, longest)
        return lead + ' '.join(parts) + trail if parts and len(parts) > 1 else tok

    return re.sub(r'\S+', fix, text)


def ocr_line(text, vocab):
    """RapidOCR text of one caption line made comparable with the lyrics: a slash or bar read between two words
    ("PRICKLY/ASH GETS", 1717935183229541) becomes a space, then respace() puts back dropped spaces."""
    return respace(re.sub(r"(?<=[A-Za-z])[/\\|]+(?=[A-Za-z])", ' ', text), vocab)


def caption_rows(lines):
    """(row centres, median letter-box height) of the multi-word caption lines of a film: [(text, bbox)]."""
    rows = [(y + h / 2, h) for text, (x, y, w, h) in lines if len(re.findall(r'[A-Za-z]{2,}', text)) >= 2]
    if not rows:
        return [], 0
    return [c for c, _ in rows], float(np.median([h for _, h in rows]))


def on_caption_row(bbox, rows):
    """A lone word sitting on a row where multi-word captions are, at caption letter height, is a caption word
    (karaoke lines build up one word at a time: "STILLINGIA", "PRICKLY"), not the floating brand watermark."""
    centres, height = rows
    if not centres:
        return False
    x, y, w, h = bbox
    return h >= .7 * height and min(abs(y + h / 2 - c) for c in centres) <= .6 * height


def karaoke_tail(text, key):
    """(char start, n) when `text` ends with the first n (not all) words of the phrase `key`: a karaoke caption still
    building up ("HALF", "HALF A" -- RapidOCR "HALFA" -- before "HALF A DROPPER"). None otherwise."""
    words = key.split()
    toks = [(m.start(), m.group(0)) for m in re.finditer(r'\S+', text)]
    for n in range(len(words) - 1, 0, -1):
        want = ''.join(words[:n])
        if len(want) < 3 or want in STOP:
            continue
        acc = ''
        for start, tok in reversed(toks):
            acc = re.sub(r"[^a-z0-9áéíóúñü']", '', tok.lower()) + acc
            if acc == want:
                return start, n
            if len(acc) >= len(want):
                break
    return None


def box_pad(white, run):
    """Space between the highlight box edge and its letters: box width minus the letters' extent, halved."""
    cols = np.flatnonzero(white[:, run[0]:run[1]].any(axis=0))
    return ((run[1] - run[0]) - (cols[-1] - cols[0] + 1)) / 2 if len(cols) else 4


def locate(frame, box, text, spans, highlight, vocab=None):
    """Per replaced span: the source pixels of the old word(s) -- columns, letter rows, which word sits on the
    highlight box."""
    H, W = frame.shape[:2]
    x, y, w, h = box
    X0, Y0, X1, Y1 = max(0, x - 8), max(0, y - 10), min(W, x + w + 8), min(H, y + h + 10)
    crop = frame[Y0:Y1, X0:X1].astype(np.int16)
    spread = crop.max(axis=2) - crop.min(axis=2)
    white = (crop.min(axis=2) >= 215) & (spread <= 30)          # caption white, not skin or a lamp
    soft = (crop.min(axis=2) >= 170) & (spread <= 45)            # letter edges, used only on the highlight box
    for m in (white, soft):
        m[:max(0, y - Y0 - 2)] = False; m[y - Y0 + h + 2:] = False                # letters live inside the OCR line box
    green = (np.abs(crop - np.array(highlight, np.int16)).max(axis=2) <= 40) if highlight is not None else np.zeros(white.shape, bool)
    import cv2
    on_box = cv2.dilate(green.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    letters = white | (soft & on_box)        # off-white letter edges count only on the box ("Ly|mphoria" split apart)
    runs = word_runs(letters, green, h, (x - X0, x - X0 + w))
    # OCR words that are not sung (print behind the caption read into the line: "BUR Lymphoria") own no caption ink
    words = [(m.start(), m.end()) for m in re.finditer(r'\S+', text)
             if vocab is None or sung_word(m.group(0), vocab) or any(m.start() < b and m.end() > a for a, b, _ in spans)]
    out = []
    for a, b, new in spans:
        if len(runs) == len(words):
            hit = [r for r, (s0, s1) in zip(runs, words) if s0 < b and s1 > a]
        elif runs:                               # proportional position of the characters along the OCR box
            c0, c1 = x - X0 + w * a / max(1, len(text)), x - X0 + w * b / max(1, len(text))
            hit = [r for r in runs if min(r[1], c1) - max(r[0], c0) > .3 * (r[1] - r[0])] or \
                  [min(runs, key=lambda r: abs((r[0] + r[1]) / 2 - (c0 + c1) / 2))]
        else:
            hit = []
        if not hit: continue
        cx0, cx1 = min(r[0] for r in hit), max(r[1] for r in hit)
        lit_runs = [r for r in hit if r[2]]
        if lit_runs:
            la, lb, _ = lit_runs[0]
            grow = np.flatnonzero(green[:, la:lb].mean(axis=1) >= .4)
            rows = np.flatnonzero(soft[:, la:lb].sum(axis=1) >= 2)
            if len(grow): rows = rows[(rows >= grow[0]) & (rows <= grow[-1])]
        else:
            grow = []
            rows = np.flatnonzero(white[:, cx0:cx1].sum(axis=1) >= 2)
        if not len(rows): continue
        cols = np.flatnonzero(letters[:, cx0:cx1].any(axis=0))
        old_words = text[a:b].split()
        lit_index = (len(old_words) - 1 if hit[-1][2] else None) if lit_runs else None
        out.append({'x0': X0 + cx0, 'x1': X0 + cx1, 'top': Y0 + rows[0], 'bottom': Y0 + rows[-1],
                    'box_top': Y0 + (grow[0] if len(grow) else rows[0]), 'box_bottom': Y0 + (grow[-1] if len(grow) else rows[-1]),
                    'box_pad': box_pad(letters, lit_runs[0]) if lit_runs else 0,
                    'lit_index': lit_index, 'n_old': len(old_words), 'old': text[a:b], 'new': new,
                    'left_neighbour': any(r[1] <= cx0 for r in runs), 'right_neighbour': any(r[0] >= cx1 for r in runs),
                    'white_x0': X0 + cx0 + (int(cols[0]) if len(cols) else 0), 'white_x1': X0 + cx0 + (int(cols[-1]) + 1 if len(cols) else cx1 - cx0)})
    return out


def draw_word(img, w, highlight):
    """Draw `w['new']` where `w['old']` was: same letter height and baseline, white bold; the word in the same place
    of the phrase as the old sung word goes on the highlight box; kept left- or right-aligned to its neighbours."""
    from PIL import ImageFilter
    ref = font(100)
    old_lit = w['old'].split()[w['lit_index']] if w['lit_index'] is not None and w['lit_index'] < w['n_old'] else w['old']
    l, t, r, b = ref.getbbox(old_lit, anchor='ls')
    size = 100 * (w['bottom'] - w['top'] + 1) / max(1, b - t)
    f = font(size)
    baseline = w['top'] - t * size / 100
    new_words = w['new'].split()
    space = f.getlength(' ')
    widths = [f.getlength(x) for x in new_words]
    pad = max(3, w['box_pad']) if w['lit_index'] is not None else 0
    tw = sum(widths) + space * (len(new_words) - 1)
    if w['left_neighbour'] and not w['right_neighbour']: left = w['white_x0']
    elif w['right_neighbour'] and not w['left_neighbour']: left = w['white_x1'] - tw
    else: left = (w['white_x0'] + w['white_x1']) / 2 - tw / 2
    lit_new = None
    if w['lit_index'] is not None:
        lit_new = len(new_words) - 1 if w['n_old'] <= 1 else round(w['lit_index'] * (len(new_words) - 1) / (w['n_old'] - 1))
        if w['n_old'] == 1: lit_new = None       # a single highlighted word: the whole new text is the sung word
    xs, cur = [], left
    for wd in widths:
        xs.append(cur); cur += wd + space
    draw = ImageDraw.Draw(img)
    if w['lit_index'] is not None and highlight is not None:
        i0, i1 = (0, len(new_words) - 1) if lit_new is None else (lit_new, lit_new)
        bx0, bx1 = xs[i0] - pad, xs[i1] + widths[i1] + pad
        bh = w['box_bottom'] - w['box_top'] + 1
        draw.rounded_rectangle([bx0, w['box_top'], bx1, w['box_bottom']], radius=max(2, int(bh * .22)), fill=tuple(int(c) for c in highlight))
    shadow = Image.new('L', img.size, 0)                 # the white captions carry a soft dark shadow
    sd = ImageDraw.Draw(shadow)
    for i, (wd, x0) in enumerate(zip(new_words, xs)):
        on_box = w['lit_index'] is not None and (lit_new is None or i == lit_new)
        if not on_box: sd.text((x0, baseline + 1), wd, font=f, fill=170, anchor='ls')
    img.paste(Image.new('RGB', img.size, (0, 0, 0)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(1.5)))
    draw = ImageDraw.Draw(img)
    for wd, x0 in zip(new_words, xs):
        draw.text((x0, baseline), wd, font=f, fill=(255, 255, 255), anchor='ls')
    return img


def word_mask(shape, words):
    m = np.zeros(shape[:2], np.uint8)
    for w in words:
        side = 7 if w.get('lit_index') is not None else 3      # a box's rounded left edge is wider than its right pad
        m[max(0, w['box_top'] - 3):w['box_bottom'] + 4, max(0, w['x0'] - side):w['x1'] + side] = 255
    return m


def prepare(master, lyrics_map_path, graft_report_path, edit_plan_path, work, fps, frame_count, include_generated=False):
    """OCR the kept-shot frames of each changed line's sung window and list the caption lines holding a replaced word.
    Returns {'edits': {frame: [...]}, 'found', 'mapping', 'vocab', 'spans'}; apply() then redraws them frame by frame."""
    lyrics_map = json.loads(Path(lyrics_map_path).read_text(encoding='utf-8'))
    windows = json.loads(Path(graft_report_path).read_text(encoding='utf-8')).get('windows', [])
    mapping = word_map(lyrics_map)
    vocab = lyric_vocab(lyrics_map)
    fix_spaces = rapidocr_text()           # macOS Vision keeps the spaces: its text is used exactly as read
    plan = json.loads(Path(edit_plan_path).read_text(encoding='utf-8')) if edit_plan_path else {}
    generated = [(round(float(r['source_start']) * fps), round(float(r['source_end']) * fps)) for r in plan.get('replacements', [])]
    spans = spans_to_check(windows, fps, frame_count, [] if include_generated else generated)
    edits, found = {}, []
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    scans = []
    for a, b in spans:
        clip = work / f'span-{a}.mp4'
        subprocess.run([cc.FFMPEG, '-v', 'error', '-y', '-ss', f'{a / fps:.6f}', '-i', str(master), '-frames:v', str(b - a),
                        '-an', '-c:v', 'libx264', '-crf', '4', str(clip)], check=True)
        scan = cc._scan(clip, work)
        W, H = scan['width'], scan['height']
        dets = [d for d in scan['detections'] if cc.is_caption(d['bbox'], W, H) and d.get('confidence', 1) >= 0.5]
        for d in dets:
            d['line'] = ocr_line(d['text'], vocab) if fix_spaces else d['text']   # RapidOCR runs all-caps words together
        scans.append((a, dets))
    # RapidOCR only (2026-12-02, 1717935183229541): lone caption words on the caption rows, and karaoke build-up lines
    rows = caption_rows([(d['line'], d['bbox']) for _, dets in scans for d in dets]) if fix_spaces else ([], 0)
    phrases = [k for k in mapping if ' ' in k] if fix_spaces else []
    for a, dets in scans:
        full = [(d['frame'], d['bbox'], k) for d in dets for k in phrases if re.search(r'\b' + re.escape(k) + r'\b', d['line'].lower())]
        for d in dets:
            text = d['line']
            letters = re.sub(r'[^A-Za-z]', '', text)
            if letters.isupper() and len(re.findall(r'[A-Za-z]{2,}', text)) == 1 and len(letters) >= 6 \
                    and not (fix_spaces and on_caption_row(d['bbox'], rows)):
                continue        # an all-caps lone brand word is the floating watermark: watermark_stamp covers it
            lowered = text.lower()
            hit = [k for k in sorted(mapping, key=len, reverse=True) if re.search(r'\b' + re.escape(k) + r'\b', lowered)]
            spans_ = word_edits(text, mapping)
            tail_added = False
            for k in phrases:                    # a karaoke line still building up a replaced phrase
                tail = karaoke_tail(text, k)
                if not tail or not any(k2 == k and d['frame'] < f2 <= d['frame'] + 2 * fps
                                       and abs(d['bbox'][1] + d['bbox'][3] / 2 - (bb[1] + bb[3] / 2)) <= .6 * max(bb[3], 1)
                                       for f2, bb, k2 in full):
                    continue
                start, n = tail
                end = len(text.rstrip(' .,!?;:'))
                new_words = mapping[k].split()
                rep = ' '.join(new_words[:max(1, round(n * len(new_words) / len(k.split())))])
                if all(end <= s0 or start >= s1 for s0, s1, _ in spans_):
                    spans_.append((start, end, match_case(text[start:end].replace(' ', ''), rep)))
                    tail_added = True
                break
            if not hit and not tail_added:
                continue
            if tail_added:                       # RapidOCR only: the line is rewritten span by span
                new = text
                for s0, s1, rep in sorted(spans_, reverse=True):
                    new = new[:s0] + rep + new[s1:]
            else:                                # exactly as before (macOS Vision never gets here with a tail)
                new = text
                for k in hit:
                    new = re.sub(r'(?i)\b' + re.escape(k) + r'\b', lambda m, k=k: match_case(m.group(0), mapping[k]), new)
            frame = a + d['frame']
            edits.setdefault(frame, []).append({'box': d['bbox'], 'old': text, 'new': new, 'spans': sorted(spans_)})
            found.append({'frame': frame, 'old': text, 'new': new})
    return {'edits': edits, 'found': found, 'mapping': mapping, 'vocab': vocab, 'spans': spans}


def apply(frame, frame_edits, vocab, highlight=None):
    """frame: HxWx3 RGB uint8. Erase and redraw the replaced words of this frame's caption lines; (frame, words drawn)."""
    words = []
    for e in frame_edits:
        hl = highlight if highlight is not None else line_highlight(frame, e['box'])
        words += [{**wd, 'highlight': hl} for wd in locate(frame, e['box'], e['old'], e['spans'], hl, vocab)]
    if not words:
        return frame, 0
    bgr = caption_lama.inpaint(np.ascontiguousarray(frame[:, :, ::-1]), word_mask(frame.shape, words))
    img = Image.fromarray(np.ascontiguousarray(bgr[:, :, ::-1]))
    for wd in words:
        img = draw_word(img, wd, wd['highlight'])
    return np.asarray(img), len(words)


def summary(prep, drawn):
    """Report fields of a caption fix (render_graft_recut.py applies it inside its single encode)."""
    if not prep['edits']:
        return {'schema_version': 'caption-fix-v2', 'status': 'nothing_to_fix', 'word_map': prep['mapping'], 'spans': prep['spans']}
    return {'schema_version': 'caption-fix-v2', 'status': 'fixed', 'word_map': prep['mapping'], 'spans': prep['spans'],
            'frames_fixed': len(prep['edits']), 'words_redrawn': drawn, 'examples': prep['found'][:20]}
