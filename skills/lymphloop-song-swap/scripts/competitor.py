"""Fuzzy OCR pattern for a competitor's watermark word (from lymphloop-swap-claude competitor.fuzzy_pattern)."""
import re

OWN_BRAND = ('LYMPHLOOP', 'YESNAP')


def fuzzy_pattern(target):
    t = re.sub(r'[^A-Z]', '', (target or '').upper())
    if not t:
        return r'(?!x)x'
    if t == 'LYMPHORIA':
        return r'(PHOR|HORI|RHOR|MPHO(?!O))'
    own = ' '.join(OWN_BRAND)
    grams = [t[i:i + 4] for i in range(max(1, len(t) - 3))] if len(t) >= 4 else [t]
    grams = [g for g in dict.fromkeys(grams) if g not in own]
    return '(' + '|'.join(grams or [t]) + ')'
