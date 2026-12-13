"""Stage a job's GLB and either its registered PNG or its HDRI."""
import argparse
import json
import shutil
import struct
import urllib.request
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile


def valid_asset(path, kind):
    if not path.is_file():
        return False
    with path.open('rb') as asset:
        header = asset.read(12)
    if kind == 'hdr':
        return header.startswith((b'#?RADIANCE', b'#?RGBE')) and path.stat().st_size > 1024
    if len(header) != 12:
        return False
    magic, version, size = struct.unpack('<4sII', header)
    return magic == b'glTF' and version == 2 and size == path.stat().st_size and size > 20


def fetch(urls, path, kind):
    if valid_asset(path, kind):
        return
    for url in urls:
        scratch = None
        try:
            with NamedTemporaryFile(dir=path.parent, delete=False) as downloaded:
                scratch = Path(downloaded.name)
                with urllib.request.urlopen(url, timeout=45) as response:
                    shutil.copyfileobj(response, downloaded)
            if not valid_asset(scratch, kind):
                raise ValueError(f'올바른 {kind} 파일이 아니에요')
            scratch.replace(path)
            print('받음', url)
            size_mb = path.stat().st_size / 1e6
            print(f'::notice title={kind} 받음::{url.rsplit("/", 1)[-1]} ({size_mb:.1f}MB)')
            return
        except (OSError, ValueError, HTTPException) as error:
            print('실패', url, error)
        finally:
            if scratch is not None:
                scratch.unlink(missing_ok=True)
    raise SystemExit(f'{path.name} 파일을 받지 못했어요')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path)
    parser.add_argument('assets', type=Path)
    args = parser.parse_args()
    job = json.loads(args.job.read_text(encoding='utf-8'))
    model, background = job['model'], job['background']
    for asset in (model, background):
        if asset.get('license', '').upper().startswith('CC BY') and not asset.get('credit', '').strip():
            raise SystemExit('CC BY 에셋에는 캡션에 넣을 credit이 필요해요')
    args.assets.mkdir(parents=True, exist_ok=True)

    if model.get('procedural') != 'airplane':
        fetch([model['url']] if model.get('url') else [], args.assets / 'model.glb', 'glb')

    if name := background.get('png'):
        directory = Path(__file__).resolve().parent / 'backgrounds'
        source = (directory / name).resolve()
        if name != Path(name).name or source.parent != directory or source.suffix.lower() != '.png' or not source.is_file():
            raise SystemExit('kkuk/backgrounds에 등록된 PNG 파일 이름을 입력하세요')
        destination = args.assets / 'bg.png'
        if source != destination.resolve():
            shutil.copyfile(source, destination)
        print(f'::notice title=등록된 PNG 배경::{name}')
        return

    urls = []
    if name := background.get('polyhaven'):
        urls.append(f'https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/4k/{name}_4k.hdr')
    if fallback := background.get('fallback_url'):
        urls.append(fallback)
    fetch(urls, args.assets / 'bg.hdr', 'hdr')


if __name__ == '__main__':
    main()
