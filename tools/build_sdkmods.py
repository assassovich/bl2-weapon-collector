"""Build the three installable Willow2 Python SDK packages from this checkout."""
import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("weapon_collector", "pickup_as_trash_vendor", "field_storage")


def build(package: str, outdir: Path) -> Path:
    source = ROOT / package
    files = sorted(
        file for file in source.rglob("*")
        if file.is_file() and file.suffix in {".py", ".json", ".toml"}
        and not any(p.startswith(".") or p == "__pycache__" for p in file.relative_to(source).parts)
    )
    manifest = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))
    if source / "__init__.py" not in files or manifest["tool"]["sdkmod"]["supported_games"] != ["BL2"]:
        raise ValueError(f"Invalid package: {package}")
    archive = outdir / f"{package}.sdkmod"
    with NamedTemporaryFile(dir=outdir, suffix=".part", delete=False) as buf:
        temp = Path(buf.name)
    try:
        with ZipFile(temp, "w") as dest:
            for file in files:
                if file.is_symlink():
                    raise ValueError(f"Not packaging a symlink: {file}")
                member = file.relative_to(ROOT).as_posix()
                data = file.read_bytes()
                if file.suffix == ".py":
                    compile(data, member, "exec")
                elif file.suffix == ".json":
                    json.loads(data)
                info = ZipInfo(member)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                dest.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(temp) as package_zip:
            if package_zip.testzip() is not None:
                raise ValueError(f"Failed ZIP verification: {package}")
        temp.replace(archive)
    finally:
        temp.unlink(missing_ok=True)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for package in PACKAGES:
        path = build(package, args.output)
        print(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")


if __name__ == "__main__":
    main()
