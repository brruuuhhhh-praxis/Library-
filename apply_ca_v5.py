#!/usr/bin/env python3
"""Shree Ji Library: Current Affairs v5.
Log showed: Gemini HTTP 503 "high demand" (temporary) -> script silently published English news snippets.
Fix:
- Gemini is retried (20s/40s/80s) and a backup model (gemini-3.5-flash) is tried
- If Gemini still fails, NOTHING is published (no English-news fallback); workflow retries at 8:00, 10:00, 12:00 IST
- A day's edition is never published twice (guard)
- Pre-filter is wider again; Gemini is the one that judges importance (4-5 only)
Run from project root AFTER apply_ca_v4.py:  python apply_ca_v5.py
"""
from pathlib import Path
import re, shutil, sys

ROOT = Path('.')
P = ROOT / 'automation' / 'publish_ca_v2.py'
Y = ROOT / '.github' / 'workflows' / 'current-affairs-v2.yml'
if not P.exists() or not Y.exists():
    sys.exit('Pehle apply_ca_v3.py aur apply_ca_v4.py chalao.')

t = P.read_text(encoding='utf-8')
if 'FALLBACK_MODELS' in t:
    print('skip pipeline (already v5)')
else:
    shutil.copy(P, str(P) + '.before-ca-v5')

    def once(text, old, new, label):
        if text.count(old) != 1:
            sys.exit(f'ERROR pipeline: "{label}" not found exactly once')
        return text.replace(old, new)

    # 1) retry wrapper + backup model
    t = once(t, 'def call_gemini(prompt: str, key: str) -> dict:', 'def _call_gemini_once(prompt: str, key: str, model: str) -> dict:', 'call_gemini def')
    t = once(t, "{urllib.parse.quote(MODEL, safe='')}", "{urllib.parse.quote(model, safe='')}", 'model in url')
    WRAPPER = r'''FALLBACK_MODELS = [m.strip() for m in (os.getenv("GEMINI_FALLBACK_MODELS") or "gemini-3.5-flash").split(",") if m.strip()]


def call_gemini(prompt: str, key: str) -> dict:
    import time
    last: Exception | None = None
    for model in [MODEL] + [m for m in FALLBACK_MODELS if m != MODEL]:
        for attempt in range(4):
            try:
                return _call_gemini_once(prompt, key, model)
            except RuntimeError as exc:
                last = exc
                found = re.match(r"Gemini HTTP (\d+)", str(exc))
                code = int(found.group(1)) if found else 0
                if code in (429, 500, 502, 503, 504) and attempt < 3:
                    wait = 20 * (2 ** attempt)
                    log(f"WARN Gemini {model} HTTP {code}; retry in {wait}s ({attempt + 1}/3)")
                    time.sleep(wait)
                    continue
                log(f"WARN Gemini {model} failed: {str(exc)[:200]}")
                break
            except (ValueError, KeyError, IndexError) as exc:  # bad/blocked JSON: one more try
                last = exc
                log(f"WARN Gemini {model} bad response: {exc}")
                if attempt < 1:
                    continue
                break
    raise RuntimeError(f"all Gemini models failed: {last}")


'''
    t = once(t, 'def clean(value: object) -> str:', WRAPPER + 'def clean(value: object) -> str:', 'clean def')

    # 2) no English-news fallback unless ALLOW_FALLBACK=1
    t = once(t, '    rows: list[dict] = []\n    if gem_key:', '    rows: list[dict] = []\n    ai_ok = False\n    if gem_key:', 'rows init')
    t = once(t, 'rows = ai_rows(pool, gem_key, edition, now)', 'rows = ai_rows(pool, gem_key, edition, now)\n            ai_ok = True', 'ai call')
    t, n = re.subn(r'if len\(rows\) < 4:\n\s+log\("Using rule-based fallback \(no AI\) notes\."\)\n\s+rows = fallback_rows\(pool, edition, now\)',
                   lambda m: ('if not ai_ok and len(rows) < 4:\n'
                              '        if os.getenv("ALLOW_FALLBACK") == "1":\n'
                              '            log("Using rule-based fallback (no AI) notes.")\n'
                              '            rows = fallback_rows(pool, edition, now)\n'
                              '        else:\n'
                              '            log("ERROR Gemini notes could not be created. Nothing published (no English-news fallback). The next scheduled run will retry.")\n'
                              '            return 6'), t, count=1)
    if n != 1:
        sys.exit('ERROR pipeline: fallback block not found')
    t = once(t, 'if raj < 3:', 'if raj < 3 and os.getenv("ALLOW_FALLBACK") == "1":', 'raj topup')

    # 3) never publish one day twice
    t = once(t, '"select": "source_url"})', '"select": "source_url,edition_date"})', 'select')
    t = once(t, '    existing = {r.get("source_url") for r in json.loads(body) if isinstance(r, dict)}',
             '    prior = [r for r in json.loads(body) if isinstance(r, dict)]\n'
             '    existing = {r.get("source_url") for r in prior}\n'
             '    if sum(1 for r in prior if r.get("edition_date") == edition.isoformat()) >= 5:\n'
             '        log(f"Edition {edition} already published. Nothing to do.")\n'
             '        return 0', 'existing')

    # 4) wider pre-filter (Gemini judges importance)
    t = once(t, 'if s < (3 if cat == "rajasthan" else 4) or len(kept) >= size:', 'if s < 2 or len(kept) >= size:', 'pool threshold')

    P.write_text(t, encoding='utf-8')
    print('patched automation/publish_ca_v2.py')

# ---------- workflow ----------
y = Y.read_text(encoding='utf-8')
if 'GEMINI_FALLBACK_MODELS' in y:
    print('skip workflow (already v5)')
else:
    shutil.copy(Y, str(Y) + '.before-ca-v5')
    old_cron = '    - cron: "30 2 * * *"   # 08:00 IST'
    if y.count(old_cron) != 1 or y.count('GEMINI_MODEL: gemini-3.5-flash-lite') != 1:
        sys.exit('ERROR workflow: expected lines not found')
    y = y.replace(old_cron, '    - cron: "30 2 * * *"   # 08:00 IST\n    - cron: "30 4 * * *"   # 10:00 IST (retry)\n    - cron: "30 6 * * *"   # 12:00 IST (retry)')
    y = y.replace('GEMINI_MODEL: gemini-3.5-flash-lite',
                  'GEMINI_MODEL: gemini-3.5-flash-lite\n          GEMINI_FALLBACK_MODELS: gemini-3.5-flash')
    Y.write_text(y, encoding='utf-8')
    print('patched .github/workflows/current-affairs-v2.yml')

print('\nDONE. python -m py_compile automation/publish_ca_v2.py')
print('Phir: git add automation .github && git commit -m "Current affairs v5: Gemini retries, no English fallback" && git push')
print("SQL Editor mein aaj ka kharab edition hatao:  delete from public.current_affairs where edition_date = '2026-12-20';")
print('Phir Actions > Publish Daily Current Affairs v2 > Run workflow.')
