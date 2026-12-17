"""Build the Sareo wheel, corresponding sources and Linux kit from the release tree."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
KIT = "Sareo-Beta01.3"
FILES = (
    "LICENSE", "LICENSE-STATUS.md", "MANIFEST.in", "README.md", "README.en.md",
    "requirements.lock", "pyproject.toml", "run.sh", "packaging/yanjaro.desktop",
    "packaging/install.sh", "packaging/launch.sh", "packaging/build-audio.sh",
    "scripts/build-beta.py", "docs/development.md", "docs/use.md", "docs/sound.md",
    "docs/screens.md", "docs/start.md", "docs/start.en.md", "docs/Yanjaro-rc4.md",
)


def archive(path, members):
    with zipfile.ZipFile(path, "w") as out:
        for name, file in sorted(members.items()):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.external_attr = (0o100755 if os.access(file, os.X_OK) else 0o100644) << 16
            out.writestr(info, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sums(files):
    return "".join(f"{digest(file)}  {name}\n" for name, file in sorted(files.items()))


def build(audio, destination):
    destination.mkdir(parents=True, exist_ok=True)
    names = list(FILES)
    if (ROOT / ".git").exists():
        extra = subprocess.check_output(["git", "ls-files", "yanjaro", "tests", "docs/images",
                                         ".github/ISSUE_TEMPLATE"], cwd=ROOT, text=True).splitlines()
    else:
        extra = [p.relative_to(ROOT).as_posix()
                 for directory in ("yanjaro", "tests", "docs/images", ".github/ISSUE_TEMPLATE")
                 for p in (ROOT / directory).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    names.extend(extra)
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work) / "src"
        kit = Path(work) / KIT
        kit.mkdir()
        for name in names:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        source = destination / (KIT + "-source.zip")
        archive(source, {n: stage / n for n in names})
        subprocess.run([sys.executable, "-c", "from setuptools.build_meta import build_wheel; "
                        "import sys; build_wheel(sys.argv[1])", str(kit)], cwd=stage, check=True,
                       env={**os.environ, "SOURCE_DATE_EPOCH": "1735689600"})
        wheel, = kit.glob("*.whl")
        with zipfile.ZipFile(wheel) as package:
            expected = {n for n in names if n.startswith("yanjaro/")}
            actual = {n for n in package.namelist() if n.startswith("yanjaro/")}
            if actual != expected or any(package.read(n) != (stage / n).read_bytes() for n in expected):
                raise ValueError("Wheel does not match the corresponding sources")
        shutil.copy2(wheel, destination / wheel.name)
        for name in ("LICENSE", "LICENSE-STATUS.md"):
            shutil.copy2(stage / name, kit / name)
        for name in ("install.sh", "launch.sh"):
            shutil.copy2(stage / "packaging" / name, kit / name)
        shutil.copytree(audio, kit / "audio")
        (kit / "requirements-beta.lock").write_text((stage / "requirements.lock").read_text()
            + f"./{wheel.name} --hash=sha256:{digest(wheel)}\n")
        ru = (stage / "docs/start.md").read_text().split("## Первое прослушивание", 1)[1]
        ru = ru.split("[Сообщить о проблеме]", 1)[0].strip()
        en = (stage / "docs/start.en.md").read_text().split("```bash", 1)[1]
        (kit / "INSTALL.md").write_text(
            "# Sareo Beta 01.3 · Linux x86-64\n\n"
            "Из распакованного каталога выполните `bash install.sh`. "
            "Run `bash install.sh` from the extracted directory.\n\n"
            "Manjaro x86-64, PipeWire, D-Bus, FFmpeg, ffprobe, uv and Python 3.13. "
            "Python dependencies require internet access or a populated uv cache.\n\n"
            "## Первое прослушивание\n\n" + ru + "\n\n## Launch\n\n```bash" + en)
        files = {p.relative_to(kit).as_posix(): p for p in kit.rglob("*") if p.is_file()}
        (kit / "SHA256SUMS").write_text(sums(files))
        files["SHA256SUMS"] = kit / "SHA256SUMS"
        installer = destination / (KIT + "-linux-x86_64.zip")
        archive(installer, {KIT + "/" + n: p for n,p in files.items()})
        installer.with_suffix(".zip.sha256").write_text(sums({installer.name: installer}))
        print(digest(installer), installer)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: build-beta.py AUDIO_DIRECTORY OUTPUT_DIRECTORY")
    build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
