"""Fetch and verify local Windows runtime files; never add model files to Git."""

import argparse
import subprocess
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile

DEST = Path(__file__).resolve().parents[1] / ".video-local"
WHISPER_URL = "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/"
WHISPER_FILES = {
    "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
    "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
}
ASSETS = [
    (
        "https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/resolve/52d6c8ffea26cc873ac5ad116f8631268d7eb503/Qwen3VL-2B-Instruct-Q4_K_M.gguf",
        "089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae",
    ),
    (
        "https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/resolve/52d6c8ffea26cc873ac5ad116f8631268d7eb503/mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf",
        "f9a68fabba69c3b81e153367b2c7521030b0fa8bb0de400c9599c8e6725f9c82",
    ),
    (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13602/llama-b13602-bin-win-vulkan-x64.zip",
        "6b37667de08e30eb54b07c7dad41aef95b183389f60be59db6e3ebca63b4c4ac",
    ),
]


def verified(path, expected):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == expected


def fetch(url, expected, folder=DEST):
    target = folder / url.rsplit("/", 1)[-1]
    if not target.exists():
        partial = target.with_suffix(target.suffix + ".part")
        subprocess.run(
            [
                "curl.exe",
                "-fsSL",
                "--retry",
                "2",
                "--connect-timeout",
                "15",
                "--max-time",
                "900",
                url,
                "-o",
                str(partial),
            ],
            check=True,
        )
        if not verified(partial, expected):
            raise ValueError(f"Hash mismatch: {partial.name}")
        partial.rename(target)
    elif not verified(target, expected):
        raise ValueError(f"Hash mismatch: {target.name}")
    print("Verified", target.name)
    if target.suffix == ".zip" and not (DEST / "llama/llama-server.exe").exists():
        with ZipFile(target) as archive:
            archive.extractall(DEST / "llama")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--studio", action="store_true", help="Also prepare local faster-whisper")
    args = parser.parse_args()
    DEST.mkdir(exist_ok=True)
    for url, expected in ASSETS:
        fetch(url, expected)
    if args.studio:
        folder = DEST / "asr-small"
        folder.mkdir(exist_ok=True)
        for name, sha in WHISPER_FILES.items():
            fetch(WHISPER_URL + name, sha, folder)
