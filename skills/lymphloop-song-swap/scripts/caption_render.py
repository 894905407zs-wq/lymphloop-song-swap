#!/usr/bin/env python3
"""Captions on the generated shots, drawn new on the source's caption timeline (user 2026-11-22: copying the source
caption pixels "又慢效果又差"; chose "按原片字幕时间轴重画").

The music video keeps the source timeline and song, so what the source caption showed at a frame -- which words, on how
many lines, which word on the highlight box -- is exactly what the generated shot at that frame needs. Per generated
span of the edit plan:

  1. read the source caption timeline: the OCR the visual stage already ran on this segment's source clip
     (evidence/S###.reference.work, so usually no new OCR), caption lines only (caption band, sung words);
  2. clean each line's words against the sung lyrics of that moment (OCR misreads "DEdittle", carton print "BUR"
     dropped), keep the caption's own letter case, swap the replaced words (bottle -> box, Lymphoria -> LymphLoop);
  3. from the source pixels: whether the line's last word sits on the highlight box (karaoke: the word being sung);
     film-wide: letter size, highlight colour, box height and padding;
  4. group frames showing the same lines into events and draw them on the visual master in one pass -- white bold
     letters with a soft shadow, the sung word on the rounded highlight box.

No LaMa, no pixel matting: drawing never carries print, page text or background along, and the replaced words come
out in the same style as the rest. caption_fix.py still rewrites replaced words in KEPT source shots.
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import caption_clean as cc
import caption_fix as cf
from caption_copy import caption_lines, highlight_samples, sung_words
from runtime_state import atomic_json, file_sha256

SCHEMA = 'caption-render-v1'
MIN_EVENT = 2          # frames: a shorter OCR blip is merged into its neighbour
FLICKER = 10           # frames: a different reading this short between two identical ones is OCR flicker


def lyric_words(lyrics_map, t0, t1, pad=1.5):
    """Sung words around [t0, t1] with their lyric spelling: original line words and the revised ones."""
    out = []
    for row in lyrics_map.get('lines', []):
        if row['end'] < t0 - pad or row['start'] > t1 + pad:
            continue
        for key in ('lyric_original', 'original_text', 'revised_text'):
            out += cf.tokens(row.get(key) or '')
    return list(dict.fromkeys(out))


def clean_line(text, words):
    """OCR line -> the sung words it shows, in the caption's own case and punctuation; unknown tokens dropped."""
    lower = {w.lower(): w for w in words}
    out = []
    for tok in text.split():
        core = re.sub(r"^[^A-Za-z0-9áéíóúñüÁÉÍÓÚÑÜ']+|[^A-Za-z0-9áéíóúñüÁÉÍÓÚÑÜ']+$", '', tok)
        if not core:
            continue
        tail = tok[len(tok.rstrip(',.!?')):] if tok.rstrip(',.!?') != tok else ''
        key = core.lower()
        if key not in lower:
            best = max(lower, key=lambda w: difflib.SequenceMatcher(None, key, w).ratio(), default=None)
            if best is None or difflib.SequenceMatcher(None, key, best).ratio() < .7:
                # OCR glued a fading word onto the next one ("DEdittle", "alittle"): keep the sung word it ends with
                best = next((w for w in sorted(lower, key=len, reverse=True) if len(w) >= 4 and key.endswith(w)), None)
                if best is None:
                    continue
            key = best
        # a misread first letter ("DEdittle") says nothing about case: the lyric's own spelling then
        out.append((cf.match_case(core, lower[key]) if core[:1].lower() == key[:1] else lower[key]) + tail)
    return ' '.join(out)


def strokes(white):
    """White pixels that are letter strokes: solid white areas wider than a stroke (a phone page) taken out, so the
    green box beside "there," is found on the page (2799042573824154 7:57)."""
    import cv2
    m = white.astype(np.uint8)
    solid = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    return white & ~cv2.dilate(solid, np.ones((3, 3), np.uint8)).astype(bool)


def line_state(frame, box, highlight, text):
    """{'lit', 'letter', 'box_h', 'pad', 'only_last', 'bbox'} of one OCR caption piece in the source frame, or None when
    it is not white caption lettering. A piece the OCR glued to page print ("Buy One there," on the phone page) is
    rejected as a whole but keeps its highlighted last word (`only_last`, `bbox` narrowed to the box)."""
    H, W = frame.shape[:2]
    x, y, w, h = box
    X0, Y0, X1, Y1 = max(0, x - 8), max(0, y - 10), min(W, x + w + 8), min(H, y + h + 10)
    crop = frame[Y0:Y1, X0:X1].astype(np.int16)
    spread = crop.max(axis=2) - crop.min(axis=2)
    white = (crop.min(axis=2) >= 215) & (spread <= 30)
    white[:max(0, y - Y0 - 2)] = False; white[y - Y0 + h + 2:] = False
    page = (crop.min(axis=2) >= 225) & (spread <= 15)               # neutral page white, not warm lamp light
    white = strokes(white)                       # letters are thin strokes; a white page is a solid area
    green = (np.abs(crop - np.array(highlight, np.int16)).max(axis=2) <= 40) if highlight else np.zeros(white.shape, bool)
    runs = cf.word_runs(white, green, h, (x - X0, x - X0 + w))
    lit = bool(runs and runs[-1][2])
    inner_white = white[y - Y0:y - Y0 + h, x - X0:x - X0 + w].mean() if h and w else 0
    inner_green = green[y - Y0:y - Y0 + h, x - X0:x - X0 + w].mean() if h and w else 0
    ring = np.ones(white.shape, bool); ring[y - Y0:y - Y0 + h, x - X0:x - X0 + w] = False
    bright = page[ring].mean() if ring.any() else 0
    printed = inner_white > .6 or (inner_white < .06 and inner_green < .3) or (not lit and bright > .5)
    only_last, out_box = False, list(box)
    if printed:
        if not lit or len(text.split()) < 2:
            return None                          # dark print on a light page ("Buy One"): not caption lettering
        a, b, _ = runs[-1]                       # keep the sung word on its box
        only_last, out_box = True, [X0 + a, y, b - a, h]
    rows = np.flatnonzero(white.sum(axis=1) >= 2)
    letter = None if only_last else (int(rows[-1] - rows[0] + 1) if len(rows) else None)
    bh = pad = None
    if lit:
        a, b, _ = runs[-1]
        grow = np.flatnonzero(green[:, a:b].mean(axis=1) >= .4)
        bh = int(grow[-1] - grow[0] + 1) if len(grow) else None
        pad = cf.box_pad(white, runs[-1])
    return {'lit': lit, 'letter': letter, 'box_h': bh, 'pad': pad, 'only_last': only_last, 'bbox': out_box}


def frames_of(video):
    import cv2
    cap = cv2.VideoCapture(str(video))
    while True:
        ok, f = cap.read()
        if not ok: break
        yield f[:, :, ::-1]
    cap.release()


def segment_source(sid, a, b, fps, source, run_dir, lyrics_map, work):
    """(source clip, OCR scan, caption lines) of one generated span. The OCR is the visual stage's
    (evidence/S###.reference.work) when its clip is there; otherwise the span is cut from the source and read once."""
    clip = scan = None
    try:
        data = json.loads((Path(run_dir) / 'evidence' / f'{sid}.reference.json').read_text())
        clip = Path(data['target_clip'])
        if clip.is_file():
            scan = cc._scan(clip, Path(run_dir) / 'evidence' / f'{sid}.reference.work')
    except (OSError, KeyError, ValueError):
        clip = None
    if scan is None or abs(scan.get('frame_count', 0) - (b - a)) > 1:
        Path(work).mkdir(parents=True, exist_ok=True)
        clip = Path(work) / f'{sid}.src.mp4'
        subprocess.run([cc.FFMPEG, '-v', 'error', '-y', '-ss', f'{a / fps:.6f}', '-i', str(source), '-frames:v', str(b - a),
                        '-an', '-c:v', 'libx264', '-crf', '8', '-pix_fmt', 'yuv420p', str(clip)], check=True)
        scan = cc._scan(clip, Path(work) / sid)
    lines, _ = caption_lines(scan, sung_words(lyrics_map, a / fps, b / fps))
    return clip, scan, lines


def rows_of(dets):
    """Caption pieces of one frame -> rows. The word on the highlight box is often read as its own, taller detection
    ("little" + "bottle"): pieces that overlap vertically by half are one row, joined left to right; the row is lit
    when its rightmost piece is."""
    rows = []
    for d in sorted(dets, key=lambda d: d['bbox'][0]):
        x, y, w, h = d['bbox']
        for r in rows:
            rx, ry, rw, rh = r['bbox']
            if min(y + h, ry + rh) - max(y, ry) >= .5 * min(h, rh):
                nx, ny = min(x, rx), min(y, ry)
                r['bbox'] = [nx, ny, max(x + w, rx + rw) - nx, max(y + h, ry + rh) - ny]
                r['text'] += ' ' + d['text']; r['lit'] = d.get('lit', False)
                break
        else:
            rows.append({'text': d['text'], 'bbox': list(d['bbox']), 'lit': d.get('lit', False)})
    return rows


def segment_timeline(a, b, fps, clip, scan, lines, lyrics_map, highlight):
    """[{frame (master), lines: [{text, cx, cy, lit}]}] for one generated span, plus style samples. Each OCR piece is
    judged on its own first (page print like the phone's "Buy One" dropped), then pieces on one row are joined."""
    words = lyric_words(lyrics_map, a / fps, b / fps)
    by_frame = {}
    for d in scan['detections']:
        if d['frame'] in lines and list(d['bbox']) in [list(bb) for bb in lines[d['frame']]]:
            by_frame.setdefault(d['frame'], []).append(d)
    samples, timeline = [], []
    for k, frame in enumerate(frames_of(clip)):
        if k >= b - a: break
        kept = []
        for d in by_frame.get(k, []):
            text = clean_line(d['text'], words)
            if not text: continue
            st = line_state(frame, d['bbox'], highlight, text)
            if st is None: continue
            if st['only_last']: text = text.split()[-1]
            kept.append({'text': text, 'bbox': st['bbox'], 'lit': st['lit']})
            if st['letter']: samples.append((text, st['letter'], st['box_h'], st['pad']))
        rows = []
        for r in rows_of(kept):
            x, y, w, h = r['bbox']
            rows.append({'text': r['text'], 'cx': x + w / 2, 'cy': y + h / 2, 'lit': r['lit']})
        timeline.append({'frame': a + k, 'lines': sorted(rows, key=lambda r: r['cy'])})
    return timeline, samples


def _join(evs):
    out = []
    for e in evs:
        if out and out[-1]['key'] == e['key'] and out[-1]['end'] == e['start']:
            out[-1]['end'] = e['end']; out[-1]['rows'] += e['rows']
        else:
            out.append(e)
    return out


def build_up(evs, window=60):
    """Karaoke lines grow word by word ("a" -> "a little" -> "a little bottle"), but OCR often misses the faded earlier
    words and reads only the newest. A one-line event is extended by the words shown just before it when a full line
    read within `window` frames starts with exactly those words plus its own."""
    for i, e in enumerate(evs):
        if i == 0 or len(e['key']) != 1 or len(evs[i - 1]['key']) != 1 or evs[i - 1]['end'] != e['start']:
            continue
        prev, (cur, lit) = evs[i - 1]['key'][0][0], e['key'][0]
        joined = prev + ' ' + cur
        later = [x['key'][0][0] for x in evs[i + 1:] if len(x['key']) == 1 and x['start'] - e['end'] <= window]
        if any(l.lower().startswith(joined.lower()) for l in later):
            e['key'] = ((joined, lit),)
            e['rows'] = [[{**r[0], 'text': joined}] for r in e['rows']]


def events(timeline):
    """Consecutive frames showing the same lines -> one event; positions are the event's medians."""
    out = []
    for t in timeline:
        key = tuple((r['text'], r['lit']) for r in t['lines'])
        if out and out[-1]['key'] == key and t['frame'] == out[-1]['end']:
            out[-1]['end'] += 1; out[-1]['rows'].append(t['lines'])
        else:
            out.append({'key': key, 'start': t['frame'], 'end': t['frame'] + 1, 'rows': [t['lines']]})
    # 1. OCR missed a showing caption for a few frames (it reads these captions only every few frames on some shots):
    #    the caption before the gap stays
    for i in range(1, len(out) - 1):
        p, e, n = out[i - 1], out[i], out[i + 1]
        if not e['key'] and p['key'] and n['key'] and e['end'] - e['start'] <= FLICKER:
            e['key'], e['rows'] = p['key'], p['rows']
    out = _join(out)
    # 2. OCR flicker: a short different reading between two identical captions ("the lights on" / "the on" /
    #    "the lights on") is the same caption -- never applied between two gaps, or a real one-frame read is lost
    changed = True
    while changed:
        changed = False
        for i in range(1, len(out) - 1):
            p, e, n = out[i - 1], out[i], out[i + 1]
            if p['key'] and p['key'] == n['key'] and e['end'] - e['start'] <= FLICKER and p['end'] == e['start'] and e['end'] == n['start']:
                p['end'] = n['end']; p['rows'] += e['rows'] + n['rows']; del out[i:i + 2]; changed = True; break
    merged = []
    for e in out:
        if merged and merged[-1]['key'] == e['key'] and merged[-1]['end'] == e['start']:
            merged[-1]['end'] = e['end']; merged[-1]['rows'] += e['rows']; continue
        if merged and e['end'] - e['start'] < MIN_EVENT and merged[-1]['end'] == e['start'] and merged[-1]['key']:
            merged[-1]['end'] = e['end']; continue
        merged.append(e)
    build_up(merged)
    for e in merged:
        e['lines'] = [{'text': text, 'lit': lit,
                       'cx': float(np.median([rs[i]['cx'] for rs in e['rows'] if len(rs) > i])),
                       'cy': float(np.median([rs[i]['cy'] for rs in e['rows'] if len(rs) > i]))}
                      for i, (text, lit) in enumerate(e['key'])]
    return [e for e in merged if e['key']]


def style_from(samples, highlight):
    """Film-wide font size (from the source letter heights), highlight box height and padding (pixels)."""
    ref = cf.font(100)
    sizes, boxes, pads = [], [], []
    for text, letter, bh, pad in samples:
        l, t, r, b = ref.getbbox(text, anchor='ls')
        if b - t > 0: sizes.append(100 * letter / (b - t))
        if bh: boxes.append(bh)
        if pad: pads.append(pad)
    size = float(np.median(sizes)) if sizes else 30.0
    return {'font_size': round(size, 1), 'box_height': round(float(np.median(boxes)), 1) if boxes else round(size * 1.25, 1),
            'box_pad': round(float(np.median(pads)), 1) if pads else round(size * .25, 1), 'highlight': highlight}


def line_mappings(lyrics_map):
    """[(start, end, word map)] per changed lyric line: the same old words can change differently in two lines
    ("half a dropper" -> "just sip ..." at 3:49, -> "one stick pack" at 7:42)."""
    global_map = cf.word_map(lyrics_map)
    rows = []
    for row in lyrics_map.get('lines', []):
        if row.get('changed') and not row.get('deleted'):
            local = cf.word_map({'lines': [row]})
            merged = dict(global_map)
            merged.update(local)
            rows.append((row['start'], row['end'], merged))
    return rows


def mapping_at(mappings, t, pad=1.0):
    hits = [m for a, b, m in mappings if a - pad <= t <= b + pad]
    return hits[0] if hits else {}


def _norm(tok):
    return re.sub(r"[^a-z0-9áéíóúñü']", '', tok.lower())


def karaoke_remap(text, mapping):
    """Replace the old words a karaoke caption shows -- often only part of a replaced phrase ("Half", "Half a",
    "under your tongue") -- by the matching part of the new phrase, cut in proportion ("Half a dropper under your
    tongue" -> "Just sip one stick pack": "Half a" -> "Just sip", "under your tongue" -> "one stick pack")."""
    toks = text.split()
    for _ in range(4):
        low = [_norm(t) for t in toks]
        best = None
        for k, v in mapping.items():
            kt, vt = k.split(), v.split()
            for i in range(len(kt)):
                for p in range(len(low)):
                    n = 0
                    while i + n < len(kt) and p + n < len(low) and kt[i + n] == low[p + n]: n += 1
                    if n and any(len(w) >= 3 and w not in cf.STOP for w in kt[i:i + n]) and (best is None or n > best[0]):
                        best = (n, p, i, kt, vt)
        if not best:
            break
        n, p, i, kt, vt = best
        a = round(i * len(vt) / len(kt)); b = max(a + 1, round((i + n) * len(vt) / len(kt)))
        new = vt[a:b] or vt[-1:]
        old = toks[p:p + n]
        tail = old[-1][len(old[-1].rstrip(',.!?')):]
        if all(o.isupper() and len(_norm(o)) > 1 for o in old): new = [w.upper() for w in new]
        elif all(o[:1].isupper() for o in old if _norm(o)): new = [w[:1].upper() + w[1:] for w in new]
        elif old[0][:1].isupper(): new = [new[0][:1].upper() + new[0][1:]] + [w.lower() for w in new[1:]]
        else: new = [w.lower() if w.lower() != 'lymphloop' else 'LymphLoop' for w in new]
        new[-1] += tail
        toks = toks[:p] + new + toks[p + n:]
    return ' '.join(toks)


def draw_lines(img, lines, style, mapping):
    """White bold caption lines; the last word on the highlight box when the line is lit."""
    f = cf.font(style['font_size'])
    cap = f.getbbox('H', anchor='ls')
    half = (cap[3] - cap[1]) / 2
    shadow = Image.new('L', img.size, 0); sd = ImageDraw.Draw(shadow)
    plan = []
    for ln in lines:
        words = karaoke_remap(ln['text'], mapping).split()
        if not words: continue
        space = f.getlength(' ')
        widths = [f.getlength(w) for w in words]
        total = sum(widths) + space * (len(words) - 1)
        x = ln['cx'] - total / 2
        base = ln['cy'] + half
        xs = []
        for w in widths:
            xs.append(x); x += w + space
        plan.append((words, widths, xs, base, ln['lit']))
        for i, (wd, x0) in enumerate(zip(words, xs)):
            if not (ln['lit'] and i == len(words) - 1):
                sd.text((x0, base + 1), wd, font=f, fill=170, anchor='ls')
    img.paste(Image.new('RGB', img.size, (0, 0, 0)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(1.5)))
    draw = ImageDraw.Draw(img)
    for words, widths, xs, base, lit in plan:
        if lit and style.get('highlight'):
            bh, pad = style['box_height'], style['box_pad']
            top = base - half - bh / 2
            draw.rounded_rectangle([xs[-1] - pad, top, xs[-1] + widths[-1] + pad, top + bh], radius=max(2, int(bh * .22)),
                                   fill=tuple(int(c) for c in style['highlight']))
        for wd, x0 in zip(words, xs):
            draw.text((x0, base), wd, font=f, fill=(255, 255, 255), anchor='ls')
    return img


def prepare(master, source, edit_plan_path, lyrics_map_path, work, fps):
    """The caption events of every generated span and the film's caption style; apply() draws them per frame."""
    plan = json.loads(Path(edit_plan_path).read_text(encoding='utf-8'))
    lyrics_map = json.loads(Path(lyrics_map_path).read_text(encoding='utf-8'))
    run_dir = Path(edit_plan_path).parent
    spans = sorted((round(float(r['source_start']) * fps), round(float(r['source_end']) * fps), r['id'])
                   for r in plan.get('replacements', []))
    # the highlight colour first (film-wide: one segment can be dominated by skin), then each segment's timeline
    found, colour_samples = [], []
    for a, b, sid in spans:
        clip, scan, lines = segment_source(sid, a, b, fps, source, run_dir, lyrics_map, work)
        found.append((a, b, sid, clip, scan, lines))
        if lines: colour_samples += highlight_samples(clip, lines)
    hi = tuple(int(v) for v in np.median(colour_samples, axis=0)) if colour_samples else None
    draw_at, all_samples, rows = {}, [], []
    for a, b, sid, clip, scan, lines in found:
        if not lines:
            rows.append({'id': sid, 'frames': [a, b], 'events': 0}); continue
        tl, samples = segment_timeline(a, b, fps, clip, scan, lines, lyrics_map, hi)
        all_samples += samples
        evs = events(tl)
        for e in evs:
            for fno in range(e['start'], e['end']):
                draw_at[fno] = e['lines']
        rows.append({'id': sid, 'frames': [a, b], 'events': len(evs),
                     'lines': [{'t': round(e['start'] / fps, 2), 'text': ' / '.join(l['text'] for l in e['lines']),
                                'lit': [l['lit'] for l in e['lines']]} for e in evs][:60]})
    return {'draw_at': draw_at, 'style': style_from(all_samples, hi), 'mappings': line_mappings(lyrics_map),
            'segments': rows, 'fps': fps}


def apply(frame, i, prep):
    """frame: HxWx3 RGB uint8 of master frame i; the caption of that moment drawn when i is in a generated span."""
    if i not in prep['draw_at']:
        return frame
    img = draw_lines(Image.fromarray(frame), prep['draw_at'][i], prep['style'], mapping_at(prep['mappings'], i / prep['fps']))
    return np.asarray(img)


def summary(prep):
    return {'schema_version': SCHEMA, 'status': 'drawn' if prep['draw_at'] else 'no_captions_in_generated_spans',
            'frames_with_captions': len(prep['draw_at']), 'style': prep['style'], 'segments': prep['segments']}


def render(master, source, edit_plan_path, lyrics_map_path, output, report, fps):
    """Stand-alone: the visual master with the generated spans captioned (render_graft_recut.py does this inside its
    single encode instead)."""
    with tempfile.TemporaryDirectory(prefix='.caption-render-', dir=Path(output).parent) as folder:
        prep = prepare(master, source, edit_plan_path, lyrics_map_path, Path(folder), fps)
    result = summary(prep)
    if not prep['draw_at']:
        atomic_json(report, {**result, 'output': None}); return {**result, 'output': None}
    W, H, rate = cc.probe(master)
    dec = subprocess.Popen([cc.FFMPEG, '-v', 'error', '-i', str(master), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    enc = subprocess.Popen([cc.FFMPEG, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', rate, '-i', '-',
                            '-i', str(master), '-map', '0:v:0', '-map', '1:a:0?', '-c:v', 'libx264', '-preset', 'medium', '-crf', '12',
                            '-pix_fmt', 'yuv420p', '-c:a', 'copy', str(output)], stdin=subprocess.PIPE)
    size, i = W * H * 3, 0
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size: break
        if i in prep['draw_at']:
            buf = apply(np.frombuffer(buf, np.uint8).reshape(H, W, 3), i, prep).tobytes()
        enc.stdin.write(buf); i += 1
    enc.stdin.close(); enc.wait(); dec.wait()
    if enc.returncode or dec.returncode:
        raise SystemExit('caption render encode failed')
    result = {**result, 'output': str(Path(output).resolve()), 'output_sha256': file_sha256(output)}
    atomic_json(report, result)
    return result
