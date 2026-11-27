"""Build an allowlisted share ZIP. Never include credentials, runtime or analysis."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile
from asset_registry import CATALOG, MANIFEST, verify_assets

ROOT=Path(__file__).resolve().parents[1]
TOP={'SKILL.md','README.md','THIRD_PARTY_NOTICES.md','requirements.txt','.gitignore','.gitattributes'}
ASSETS=set(CATALOG)|{MANIFEST}
BINARY_ASSETS={name for name in CATALOG if Path(name).suffix.lower() in {'.png','.jpg','.webp','.ttf','.npz'}}
SCRIPTS=set("""
agent_native.py align_shots.py analyze_video_gemini.py asset_registry.py competitor.py flash_screen.py media_pipeline.py watermark_brand.py watermark_stamp.py watermark_template.py scan_watermark.swift batch_production_runner.py
bootstrap.py
credentials.py frame_audit.py generation_runtime.py gemini_detect.py launch.py media_preparation.py ocr_scan.py x100.py
source_product_detection.py test_source_product_detection.py test_gemini_detect.py scan_text.swift
package_skill.py portable_lock.py production_guard.py production_orchestrator.py
caption_clean.py caption_copy.py caption_fix.py caption_render.py caption_lama.py ingredient_detect.py brand_text_fix.py prompt_skeleton.py reference_video.py render_graft_recut.py runtime_state.py
lyric_changes.py suno_graft.py transcribe_audio.py
workflow.py
test_agent_native.py test_batch_production_runner.py test_frame_audit.py test_windows_compat.py
test_generation_runtime.py test_integration.py test_media_preparation.py
test_portable_assets.py test_portable_bootstrap.py test_portable_lock.py
test_production_guard.py test_production_stage_guard.py test_production_orchestrator.py test_runtime_integration.py
test_film_fixes.py test_prompt_skeleton.py test_reference_video.py test_suno_graft.py test_transcribe_audio.py
""".split())
REFERENCES=set("""
production-workflow.md source-product-detection.md boundary-review.md visual-replacement.md audio-workflow.md
hard-recut.md portable-setup.md api-and-credentials.md fixed-assets.md product-rules.md
""".split())
PATTERNS=[rb'AIza[0-9A-Za-z_-]{30,}',rb'AQ\.[0-9A-Za-z_-]{25,}',rb'gh[pousr]_[0-9A-Za-z]{20,}',rb'-----BEGIN [A-Z ]*PRIVATE KEY-----',rb'/Users/[A-Za-z0-9_-]+/',rb'C:\\Users\\[^\\\r\n]+']


def files(root):
    root=root.resolve()
    verify_assets(root)
    allowed=TOP|ASSETS|{'agents/openai.yaml'}|{f'scripts/{s}' for s in SCRIPTS}|{f'references/{s}' for s in REFERENCES}
    known=[os.environ[k].encode() for k in ('AIBERM_API_KEY','GEMINI_API_KEY','GOOGLE_API_KEY','APIMART_API_KEY') if os.environ.get(k)]
    selected=[]
    for relative in sorted(allowed):
        path=root/relative
        if not path.is_file() or path.is_symlink(): raise ValueError(f'Missing file or symlink: {relative}')
        if any((root/parent).is_symlink() for parent in Path(relative).parents if parent!=Path('.')): raise ValueError('Symlink directory inside skill not permitted.')
        data=path.read_bytes()
        # Product binary assets are exact allowlisted images, not arbitrary media.
        if relative not in BINARY_ASSETS:
            if any(re.search(pat,data) for pat in PATTERNS) or any(secret in data for secret in known):
                raise ValueError(f'Possible secret or personal path: {relative}; not printed.')
        selected.append((relative,data))
    return selected


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    selected=files(ROOT)
    # 'x' refuses overwrites; all scanning is completed before archive creation.
    with zipfile.ZipFile(a.out,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for relative,data in selected: archive.writestr(ROOT.name+'/'+relative,data)
    print(json.dumps({'archive':str(a.out.resolve()),'files':len(selected),'credential_mode':'each_user_own_key','secret_scan':'passed'},ensure_ascii=False))


if __name__=='__main__': main()
