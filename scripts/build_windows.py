"""Build, extract and test a Windows x64 release before exporting its ZIP."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "Physalia-Windows-x64"


def main():
    if sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Use Windows x64 Python.")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        staging = Path(scratch)
        subprocess.run([sys.executable, "-m", "PyInstaller", "Physalia.spec",
                        "--distpath", staging, "--workpath", staging / "work",
                        "--log-level", "WARN"], cwd=ROOT, check=True)
        folder = staging / "Physalia"
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            shutil.copyfile(ROOT / name, folder / name)
        shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python-LICENSE.txt")
        for file in folder.rglob("*"):
            # Physalia does not need Pillow's ImageMath extension (GHSA-rr9w-vmjp-9cg9).
            if file.name.lower().startswith("_imagingmath"):
                raise RuntimeError("Unexpected Pillow ImageMath extension in distribution")
            if (file.name in {"app_config.json", "logs", "generated", ".env"}
                    or file.name.endswith((".operator.json", ".inventory.json", "_passwords.txt", ".log"))):
                raise RuntimeError(f"Unexpected private file in distribution: {file.name}")
        archive = Path(shutil.make_archive(str(staging / NAME), "zip", staging, "Physalia"))
        unpacked = staging / "展開 test"
        with zipfile.ZipFile(archive) as package:
            package.extractall(unpacked)
        subprocess.run([sys.executable, ROOT / "tests/windows_smoke.py",
                        unpacked / "Physalia/Physalia.exe"], check=True, timeout=150)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        archive.replace(output / archive.name)
        (output / "SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
        print(output / archive.name, digest)


if __name__ == "__main__":
    main()
