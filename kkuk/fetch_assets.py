"""작업 파일(job JSON)에 적힌 3D 모델·배경(HDRI)을 내려받는다. 사용: python fetch_assets.py JOB ASSET_DIR"""
import json, os, sys, urllib.request
job = json.load(open(sys.argv[1], encoding='utf-8')); D = sys.argv[2]; os.makedirs(D, exist_ok=True)

def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 10000: return True
    try:
        urllib.request.urlretrieve(url, path)
        ok = os.path.getsize(path) > 10000
        print(('받음 ' if ok else '너무 작음 ') + url); return ok
    except Exception as e:
        print('실패', url, e); return False

if job['model'].get('url'): get(job['model']['url'], f'{D}/model.glb')
bgj = job['background']; hdr = f'{D}/bg.hdr'
ok = False
if bgj.get('polyhaven'):  # Poly Haven(CC0) 4k 원본
    ok = get(f"https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/4k/{bgj['polyhaven']}_4k.hdr", hdr)
if not ok and bgj.get('fallback_url'):
    ok = get(bgj['fallback_url'], hdr)
if not ok: sys.exit('배경을 받지 못했어요')
