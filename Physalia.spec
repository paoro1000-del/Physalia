"""Build with python -m PyInstaller Physalia.spec in a clean Windows x64 venv."""
from pathlib import Path
import sys

root = Path(SPECPATH)
sys.path.insert(0, str(root))
from app import INTEGRATION_BUNDLE_FILES
from scripts.check_dependency_pins import pinned_requirements
from PyInstaller.utils.hooks import copy_metadata

assets = [
    *(str(path.relative_to(root)) for path in sorted((root / "physalia/challenges").iterdir())
      if path.suffix in (".js", ".css")),
    *INTEGRATION_BUNDLE_FILES, "VERSION", "THIRD_PARTY_NOTICES.md",
    "docs/quickstart_ja.md", "docs/quickstart_en.md", "physalia/stream_runtime.py",
    "web/index.html", "web/app.js", "web/json_utils.js", "web/style.css",
    "web/canary-client.js", "web/canary_homepage_client.js",
    "web/canary_homepage_index.html", "web/canary_homepage_style.css",
    "web/canary_homepage_readme_en.md", "web/canary_homepage_readme_ja.md",
    "web/canary_homepage_server.py", "images/00-0001_Main.jpg",
]
for index, name in enumerate((
    "canary_file", "encrypted_deep_nest", "decoy_database", "static_decoy_portal",
    "fake_trap", "ransomware_decoy_flood", "path_maze", "sparse_decoy",
    "data_dilution", "privilege_honeyword_session", "infinite_stream",
    "directory_maze", "encoding_maze",
), 1):
    assets.extend(f"images/01-{index:04}_{name}_{lang}.jpg" for lang in ("ja", "en"))

datas = [(str(root / asset), str(Path(asset).parent)) for asset in assets]
for package, _ in pinned_requirements(root / "requirements.txt"):
    datas.extend(copy_metadata(package))

a = Analysis([str(root / "app.py")], datas=datas)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Physalia", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Physalia", upx=False)
