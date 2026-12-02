#!/usr/bin/env python3
"""Build the offline ARM64 HighGo probe and host migration tool from a sealed native release."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LIBRARIES = ("ld-linux-aarch64.so.1 libc.so.6 libm.so.6 libdl.so.2 libpthread.so.0 librt.so.1 "
             "libutil.so.1 libresolv.so.2 libnss_dns.so.2 libnss_files.so.2 libgcc_s.so.1 libstdc++.so.6 "
             "libz.so.1 libbz2.so.1.0 liblzma.so.5 libffi.so.8 libexpat.so.1 libuuid.so.1 libcrypt.so.1 "
             "libssl.so.3 libcrypto.so.3 libsqlite3.so.0 libreadline.so.8 libtinfo.so.6 libgdbm.so.6 "
             "libgdbm_compat.so.4 libgssapi_krb5.so.2 libkrb5.so.3 libk5crypto.so.3 libcom_err.so.2 "
             "libkrb5support.so.0 libkeyutils.so.1 libnsl.so.2").split()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-release", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New .tar.gz path")
    args = parser.parse_args()
    release = args.native_release.resolve()
    manifest = dict(line.split("  ", 1)[::-1] for line in (release / "SHA256SUMS").read_text().splitlines())
    output = args.output.resolve()
    if output.exists() or not output.name.endswith(".tar.gz"):
        parser.error("output must be a new .tar.gz path")
    with tempfile.TemporaryDirectory(prefix="highgo-migration-") as tmp:
        root = Path(tmp) / output.name.removesuffix(".tar.gz")
        root.mkdir()

        def copy_runtime(src, destination):
            if src.is_dir():
                for child in src.iterdir():
                    if child.name not in {"__pycache__", "test", "tests", "site-packages", "tkinter", "idlelib", "turtledemo", "ensurepip"}:
                        copy_runtime(child, destination / child.name)
                return
            original = src.resolve()
            name = original.relative_to(release).as_posix()
            if name not in manifest or digest(original) != manifest[name]:
                raise ValueError(f"Runtime file differs from sealed manifest: {name}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, destination)

        runtime = release / "runtime"
        python = runtime / "usr/local/python3.11.15"
        for part in ("bin/python3.11", "lib/libpython3.11.so.1.0", "lib/python3.11"):
            copy_runtime(python / part, root / "runtime/python" / part)
        for part in ("psycopg", "dotenv", "typing_extensions.py", "psycopg-3.2.13.dist-info",
                     "python_dotenv-1.2.4.dist-info", "typing_extensions-4.16.0.dist-info"):
            source = Path("lib/python3.11/site-packages") / part
            copy_runtime(python / source, root / "runtime/python" / source)
        for name in LIBRARIES:
            source = runtime / "usr/lib/aarch64-linux-gnu" / name
            if source.exists():
                copy_runtime(source, root / "runtime/lib" / name)
        copy_runtime(runtime / "opt/highgo/lib", root / "runtime/highgo")
        shutil.copy2(ROOT / "deploy/host-platform/sitecustomize.py",
                     root / "runtime/python/lib/python3.11/site-packages/sitecustomize.py")
        for name in ("traffic-db", "runtime-python", "hg_probe.py", "cutover.py", "site_discovery.py"):
            shutil.copy2(ROOT / "deploy/highgo-migration" / name, root / name)
        shutil.copy2(ROOT / "deploy/native-platform/highgo_cutover.py", root / "highgo_cutover.py")
        shutil.copy2(ROOT / "docs/HIGHGO_MIGRATION_20261202.md", root / "README.md")

        dockerfile = Path(tmp) / "Dockerfile"
        dockerfile.write_text("""FROM scratch
COPY runtime /tool/runtime
COPY hg_probe.py highgo_cutover.py /tool/
ENV PYTHONHOME=/tool/runtime/python PSYCOPG_IMPL=python HIGHGO_LIBRARY_DIR=/tool/runtime/highgo HOST_RUNTIME_LOADER=/tool/runtime/lib/ld-linux-aarch64.so.1
ENTRYPOINT ["/tool/runtime/lib/ld-linux-aarch64.so.1","--library-path","/tool/runtime/highgo:/tool/runtime/lib:/tool/runtime/python/lib","--preload","/tool/runtime/highgo/libpq.so.5","/tool/runtime/python/bin/python3.11","-s","-B","/tool/hg_probe.py","/config/highgo.env"]
""")
        image_id = Path(tmp) / "iid"
        tag = "traffic-highgo-probe:20261202-arm64"
        subprocess.run(["docker", "build", "--platform", "linux/arm64", "--network", "none", "--iidfile", str(image_id),
                        "-t", tag, "-f", str(dockerfile), str(root)], check=True)
        (root / "IMAGE_ID").write_text(image_id.read_text().strip() + "\n")
        image = root / "hg-probe-image.tar"
        subprocess.run(["docker", "save", "-o", str(image), tag], check=True)
        (root / "IMAGE_SHA256").write_text(f"{digest(image)}  {image.name}\n")
        with tarfile.open(output, "x:gz", compresslevel=4) as archive:
            archive.add(root, arcname=root.name)
    output.with_name(output.name + ".sha256").write_text(f"{digest(output)}  {output.name}\n")
    print(output)


if __name__ == "__main__":
    main()
