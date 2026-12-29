"""Download only publicly served Agent artifacts, pin SHA256, and test offline."""
import hashlib
import pathlib
import sys
import urllib.request

FILES = {
    'linux': {
        'action_runtime.py':'11473d101c1f1ec8f73c8b46848a5b35a62ba7f507ed66e3660c544f7753dd51',
        'agent.py':'0018d73ce45c65684888012af25d3fc6b4402dc579b1e747d6791f6a172cc8b3',
        'shell_support.py':'306819ba9b3b720f2a29d7cc85634105ff3558a0fc8f2950f4e62899f869a3d7',
    },
    'macos': {
        'action_runtime.py':'8cd1692a87a5a8dd6c0442c7a1f09b9074321876e458e1a066bd2abaf4ae7cd0',
        'agent.py':'73dfae0a6c9c7c9cffa8f7550df5195bb20e0c9b01c2ac737d6d8ad264ade0b8',
        'maintenance.py':'1bd339b94d0132e2ec156b3bd040f9452b0c8914d050c37b099ebde3bee6e1d6',
        'shell_support.py':'b4af6f291beaff7529524008f39dc4925bc427b8fc4c657c96669fa6de764ac8',
    },
    'windows': {
        'agent.ps1':'87b5381bd9377e07ab63c6856ee9e2918ac43350a4d397fbe1dc4d3f489e7ef5',
        'agent.windows-current.ps1':'33ba1ea441a1e2d180be5e9b7068c6a317bb94979566c48a3445e776b90f974d',
    },
}

def download(platform, target):
    target = pathlib.Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for file, expected in FILES[platform].items():
        url = 'https://agent.awkh.art/agent/' + platform + '/' + file
        req = urllib.request.Request(url, headers={'User-Agent': 'AWKH-public-release-QA/1.0'})
        with urllib.request.urlopen(req, timeout=25) as response:
            data = response.read(1_000_001)
        if len(data) > 1_000_000 or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f'{platform}/{file}: release fingerprint mismatch')
        (target/file).write_bytes(data)
        print(f'{platform}/{file}: exact release artifact verified')

if __name__ == '__main__':
    download(sys.argv[1], sys.argv[2])
