"""Install optional Ball Trail detectors locally. Keep model files out of Git."""
import hashlib
import io
import urllib.request
from zipfile import ZipFile

from blur import DIGEST, SOURCE_DIGEST, network as blur_network
from compare_v3 import CHECKPOINTS, network as v3_network
from net import MODELS

GITHUB = 'https://raw.githubusercontent.com/'
SOURCE = GITHUB + 'cogsys-tuebingen/blurball/2f0f5496f7ba4b5b1a36790749935121b2ce972d/'
WEIGHTS = [
    GITHUB+'wellcomez/blurball/ea3968bdb4fd13a16ec70701bd64df43da81d685/blurball_best',
    GITHUB+'alissonSCA/blurball/fa522169191e5fa7407248222ae22984e1e8a1dd/blurball_models/blurball_best',
]
DRIVE = 'https://drive.usercontent.google.com/download?id=1CfzE87a0f6LhBp0kniSl1-89zaLCZ8cA&export=download&confirm=t'
ZIP_DIGEST = '8de68d34ea2457e368e22947f1309143d60a6a7f9ddccd31cd526d4c4571bcc4'


def valid(file, digest):
    if not file.is_file():
        return False
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == digest


def download(urls, digest, limit):
    for url in urls:
        try:
            with urllib.request.urlopen(url, timeout=120) as reply:
                data = reply.read(limit+1)
            if len(data)<=limit and hashlib.sha256(data).hexdigest() == digest:
                return data
            print('Unexpected file or hash for', url)
        except OSError as exc:
            print(url, exc)
    raise ValueError('Unable to obtain a verified model file.')


def install(name, digest, fetch):
    target = MODELS/name
    if not valid(target, digest):
        if target.exists():
            raise FileExistsError(f'{target} has an unexpected hash. Kept existing file.')
        data = fetch()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Unexpected hash for {name}')
        tmp = target.with_suffix(target.suffix+'.part')
        tmp.write_bytes(data)
        tmp.replace(target)
    print('Verified', name)


def blurball():
    for name,digest,urls in (
        ('BlurBall.LICENSE.md','baacee1457206bea9c07ee9e515c2e56b0d6d06773f070718bd019c2e11db652',[SOURCE+'LICENSE.md']),
        ('blurball_impl.py',SOURCE_DIGEST,[SOURCE+'src/models/blurball.py']),
        ('blurball_best.pth',DIGEST,WEIGHTS)):
        install(name,digest,lambda: download(urls,digest,8_000_000))
    blur_network()


def tracknet():
    archive = None
    for model,digest in CHECKPOINTS.items():
        name = model+'_best.pt'
        if not valid(MODELS/name, digest):
            if archive is None:
                archive = download([DRIVE], ZIP_DIGEST, 135_000_000)
            with ZipFile(io.BytesIO(archive)) as z:
                install(name,digest,lambda: z.read('ckpts/'+name))
        print('Verified',model)
    v3_network()


if __name__=='__main__':
    MODELS.mkdir(parents=True, exist_ok=True)
    failures = []
    for setup in (blurball,tracknet):
        try:
            setup()
        except Exception as exc:
            failures.append(f'{setup.__name__}: {exc}')
    if failures:
        raise SystemExit('\n'.join(failures))
    print('BlurBall and TrackNetV3 ready on CUDA.')
