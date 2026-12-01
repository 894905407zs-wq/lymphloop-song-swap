"""Linux RapidOCR regressions found on run 992230357227349 (2026-12-01).

RapidOCR drops the spaces of tightly set all-caps caption lines ("PRICKLYASHBARKRESTARTS"). The run-together line looked
like a lone all-caps watermark word and matched no word of the map, so 48 kept frames kept the competitor's caption;
the word map also merged "dropper. Stillingia" into one phrase. ONNX Runtime ignored the worker's thread budget.

The caption fixes apply only when OCR runs on RapidOCR; VisionUnchangedTests pins macOS Vision runs to the old results.
"""
import os
import sys
import types
import unittest
from unittest import mock

import caption_copy
import caption_fix
import ocr_scan

LYRICS = {'lines': [
    {'id': 'C5', 'start': 280.0, 'end': 284.0, 'changed': True, 'deleted': False,
     'original_text': 'Prickly ash bark restarts your circulation', 'revised_text': 'Burdock root restarts your circulation'},
    {'id': 'C6', 'start': 495.0, 'end': 500.0, 'changed': True, 'deleted': False,
     'original_text': 'Lymphoria is four herbs in a liquid dropper. Stillingia clears the way',
     'revised_text': 'LymphLoop is four herbs in a little stick pack. Burdock clears the way'},
    {'id': 'C7', 'start': 10.0, 'end': 14.0, 'changed': False, 'deleted': False,
     'original_text': 'I put a small dark dropper bottle on her kitchen counter', 'revised_text': ''},
]}


def backend(name):
    """Force the caption OCR backend caption_clean.use_vision_ocr() reports: 'rapidocr' (Linux) or 'vision' (Mac)."""
    return mock.patch.dict(os.environ, {'REPLACE_PRODUCT_OCR_BACKEND': name})


class OnRapidOcr(unittest.TestCase):
    def setUp(self):
        patcher = backend('rapidocr')
        patcher.start()
        self.addCleanup(patcher.stop)


DETECTIONS = [
    {'frame': 0, 'text': 'PRICKLYASHBARKRESTARTS', 'confidence': .97, 'bbox': [150, 900, 420, 40]},
    {'frame': 0, 'text': 'YOURCIRCULATION', 'confidence': .96, 'bbox': [200, 950, 320, 40]},
    {'frame': 1, 'text': 'LYMPHORIAISFOURHERBSIN', 'confidence': .95, 'bbox': [150, 900, 420, 40]},
    {'frame': 1, 'text': 'ALIQUIDDROPPER', 'confidence': .95, 'bbox': [220, 950, 280, 40]},
    {'frame': 2, 'text': 'LYMPHORIA', 'confidence': .99, 'bbox': [250, 1042, 130, 26]},   # floating watermark
]


def run_prepare(detections=DETECTIONS):
    """caption_fix.prepare() over one span whose OCR scan is `detections` (ffmpeg and the scanner are mocked)."""
    import json, tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / 'lyrics.json').write_text(json.dumps(LYRICS), encoding='utf-8')
        (tmp / 'graft.json').write_text(json.dumps({'windows': [{'start_s': 1.0, 'end_s': 1.05}]}), encoding='utf-8')
        scan = {'width': 720, 'height': 1280, 'frame_count': 3, 'detections': detections}
        with mock.patch.object(caption_fix.subprocess, 'run'), mock.patch.object(caption_fix.cc, '_scan', return_value=scan):
            return caption_fix.prepare(tmp / 'm.mp4', tmp / 'lyrics.json', tmp / 'graft.json', None, tmp / 'w', 30, 90)


class RespaceTests(unittest.TestCase):
    def setUp(self):
        self.vocab = caption_fix.lyric_vocab(LYRICS)

    def test_run_together_caption_words_get_their_spaces_back(self):
        r = lambda t: caption_fix.respace(t, self.vocab)
        self.assertEqual(r('PRICKLYASHBARKRESTARTS'), 'PRICKLY ASH BARK RESTARTS')
        self.assertEqual(r('LYMPHORIAISFOURHERBSIN'), 'LYMPHORIA IS FOUR HERBS IN')
        self.assertEqual(r('ALIQUIDDROPPER'), 'A LIQUID DROPPER')
        self.assertEqual(r('I PUTASMALLDARK'), 'I PUT A SMALL DARK')
        self.assertEqual(r('YOURCIRCULATION.'), 'YOUR CIRCULATION.')

    def test_words_already_read_right_or_unknown_are_untouched(self):
        r = lambda t: caption_fix.respace(t, self.vocab)
        self.assertEqual(r('LYMPHORIA'), 'LYMPHORIA')                 # a lyric word: the watermark rule still sees one word
        self.assertEqual(r('Prickly ash bark'), 'Prickly ash bark')
        self.assertEqual(r('BUYTWOGETONEFREE'), 'BUYTWOGETONEFREE')   # not spelled by lyric words
        self.assertEqual(r('ASHBA'), 'ASHBA')                         # short tokens are left alone
        self.assertEqual(caption_fix.respace('PRICKLYASH', set()), 'PRICKLYASH')


class ClauseWordMapTests(OnRapidOcr):
    def test_full_stop_splits_the_diff(self):
        mapping = caption_fix.word_map(LYRICS)
        self.assertEqual(mapping['liquid dropper'], 'little stick pack')   # "A LIQUID DROPPER" is its own caption line
        self.assertEqual(mapping['stillingia'], 'Burdock')
        self.assertEqual(mapping['lymphoria'], 'LymphLoop')
        self.assertNotIn('liquid dropper stillingia', mapping)

    def test_clause_tokens(self):
        self.assertEqual(caption_fix.clause_tokens('a dropper. Stillingia, cleavers'),
                         ['a', 'dropper', '|', 'Stillingia', '|', 'cleavers'])
        self.assertEqual(caption_fix.clause_tokens('...hi!? there'), ['hi', '|', 'there'])


class PrepareFindsRunTogetherLinesTests(OnRapidOcr):
    """caption_fix.prepare() on RapidOCR text: it reported nothing_to_fix before."""

    def test_spaceless_caption_lines_are_rewritten_and_the_watermark_is_still_skipped(self):
        prep = run_prepare()
        found = {f['old']: f['new'] for f in prep['found']}
        self.assertEqual(found['PRICKLY ASH BARK RESTARTS'], 'BURDOCK ROOT RESTARTS')
        self.assertEqual(found['LYMPHORIA IS FOUR HERBS IN'], 'LYMPHLOOP IS FOUR HERBS IN')
        self.assertEqual(found['A LIQUID DROPPER'], 'A LITTLE STICK PACK')
        self.assertNotIn('YOUR CIRCULATION', found)                 # nothing to replace there
        self.assertNotIn('LYMPHORIA', found)                         # watermark_stamp covers the lone brand word
        self.assertEqual(caption_fix.summary(prep, 3)['status'], 'fixed')
        edit = next(e for es in prep['edits'].values() for e in es if e['old'] == 'A LIQUID DROPPER')
        self.assertEqual(edit['spans'], [(2, 16, 'LITTLE STICK PACK')])


class CaptionLinesOnRapidOcrTextTests(OnRapidOcr):
    def test_run_together_caption_line_is_a_caption_not_a_watermark(self):
        sung = caption_copy.toks('Prickly ash bark restarts your circulation')
        scan = {'width': 720, 'height': 1280, 'detections': [
            {'frame': 0, 'text': 'PRICKLYASHBARKRESTARTS', 'bbox': [150, 900, 420, 40], 'confidence': 1},
            {'frame': 0, 'text': 'LYMPHORIA', 'bbox': [250, 1042, 130, 26], 'confidence': 1}]}
        lines, _ = caption_copy.caption_lines(scan, set(sung))
        self.assertEqual(lines, {0: [[150, 900, 420, 40]]})


class VisionUnchangedTests(unittest.TestCase):
    """macOS Vision runs keep the results they had before the RapidOCR fixes (user, 2026-12-01: Mac users unaffected)."""

    def setUp(self):
        patcher = backend('vision')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_word_map_is_the_old_one(self):
        mapping = caption_fix.word_map(LYRICS)
        self.assertIn('liquid dropper stillingia', mapping)          # the old merged phrase, as before
        self.assertNotIn('liquid dropper', mapping)
        self.assertEqual(mapping, caption_fix.word_map(LYRICS, clauses=False))

    def test_ocr_text_is_used_as_read(self):
        prep = run_prepare()
        self.assertEqual(prep['found'], [])                          # old behaviour: the run-together lines are not touched
        self.assertEqual(caption_fix.summary(prep, 0)['status'], 'nothing_to_fix')
        spaced = [dict(d, text=t) for d, t in zip(DETECTIONS, ['PRICKLY ASH BARK RESTARTS', 'YOUR CIRCULATION',
                                                                'LYMPHORIA IS FOUR HERBS IN', 'A LIQUID DROPPER', 'LYMPHORIA'])]
        found = {f['old']: f['new'] for f in run_prepare(spaced)['found']}
        self.assertEqual(found, {'PRICKLY ASH BARK RESTARTS': 'BURDOCK ROOT RESTARTS',
                                 'LYMPHORIA IS FOUR HERBS IN': 'LYMPHLOOP IS FOUR HERBS IN'})

    def test_caption_lines_use_the_text_as_read(self):
        scan = {'width': 720, 'height': 1280, 'detections': [
            {'frame': 0, 'text': 'PRICKLYASHBARKRESTARTS', 'bbox': [150, 900, 420, 40], 'confidence': 1}]}
        self.assertEqual(caption_copy.caption_lines(scan, set(caption_copy.toks('Prickly ash bark restarts')))[0], {})


class OcrThreadTests(unittest.TestCase):
    def test_thread_budget_comes_from_the_worker_env(self):
        with mock.patch.dict(os.environ, {'OMP_NUM_THREADS': '2'}, clear=False):
            os.environ.pop('REPLACE_PRODUCT_OCR_THREADS', None)
            self.assertEqual(ocr_scan.ocr_threads(), 2)
        with mock.patch.dict(os.environ, {'OMP_NUM_THREADS': '2', 'REPLACE_PRODUCT_OCR_THREADS': '3'}):
            self.assertEqual(ocr_scan.ocr_threads(), 3)
        with mock.patch.dict(os.environ, {'OMP_NUM_THREADS': 'x'}, clear=False):
            os.environ.pop('REPLACE_PRODUCT_OCR_THREADS', None)
            self.assertIsNone(ocr_scan.ocr_threads())

    def test_rapidocr_sessions_get_the_cap(self):
        calls = []
        fake = types.ModuleType('rapidocr_onnxruntime')
        fake.RapidOCR = lambda **kw: calls.append(kw) or object()
        with mock.patch.dict(sys.modules, {'rapidocr_onnxruntime': fake}), \
                mock.patch.dict(os.environ, {'OMP_NUM_THREADS': '2'}), mock.patch.object(ocr_scan, '_OCR_ENGINE', None):
            os.environ.pop('REPLACE_PRODUCT_OCR_THREADS', None)
            ocr_scan._get_ocr()
        self.assertEqual(calls, [{'intra_op_num_threads': 2, 'inter_op_num_threads': 1}])


if __name__ == '__main__':
    unittest.main()
