# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Prepare the verified BGE-M3 model directory used by the official TEI image."""

import argparse
import hashlib
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

BASE = "https://modelscope.cn/models/BAAI/bge-m3/resolve/e44369c5623cc146f016da906583db4ee0e3488d"
FILES = {
    "config.json": "26159e7ad065073448460117eb24b7a4572f6f4e78eadff65dc0a11c052449fa",
    "tokenizer.json": "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08",
    "pytorch_model.bin": "b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38",
    "README.md": "0b81ccf9134e5874d620a86e6905062ea999e779c34eb1a7e65eaeb7fe00e450",
}


def sha256(path):
    with path.open("rb") as file:
        digest = hashlib.sha256()
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(directory, *, verify_only=False):
    if not verify_only:
        directory.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        target = directory / name
        if target.is_file() and sha256(target) == digest:
            print(f"Verified {name}", flush=True)
            continue
        if verify_only:
            raise ValueError(f"Missing file or checksum mismatch: {target}")
        print(f"Downloading {name}", flush=True)
        with NamedTemporaryFile(dir=directory, delete=False) as output:
            temporary = Path(output.name)
            try:
                with urlopen(f"{BASE}/{name}", timeout=120) as response:
                    shutil.copyfileobj(response, output)
                output.flush()
                if sha256(temporary) != digest:
                    raise ValueError(f"Checksum mismatch: {name}")
                temporary.chmod(0o644)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    prepare(args.directory, verify_only=args.verify_only)
