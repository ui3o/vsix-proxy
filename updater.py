import os
import gzip
import subprocess
import urllib.request
from pathlib import Path

RELEASE_TAG = os.environ.get("GITHUB_REF_NAME") or "latest"
DOWNLOAD_DIR = Path("./downloaded_vsix")

VSIX_URLS = {
    "golang.go@latest" : "https://marketplace.visualstudio.com/_apis/public/gallery/publishers/golang/vsextensions/go/latest/vspackage",
}


def build_filename(package_key: str) -> str:
    safe_name = package_key.replace("@", "-").replace("/", "_")
    if not safe_name.endswith(".vsix"):
        safe_name += ".vsix"
    return safe_name


def download_vsix_files(url_map: dict[str, str], target_dir: Path) -> list[Path]:
    target_dir.mkdir(parents=True, exist_ok=True)
    downloaded_files = []

    for package_key, url in url_map.items():
        try:
            filename = build_filename(package_key)
            dest_path = target_dir / filename

            print(f"Download: {package_key} -> {dest_path}")
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0",
                    "Accept-Encoding": "gzip, identity",
                },
            )

            with urllib.request.urlopen(req) as response:
                raw_data = response.read()
                if response.headers.get("Content-Encoding") == "gzip" or raw_data[:2] == b"\x1f\x8b":
                    raw_data = gzip.decompress(raw_data)

                with open(dest_path, "wb") as out_file:
                    out_file.write(raw_data)

            downloaded_files.append(dest_path)
        except Exception as e:
            print(f"Error during download ({package_key} - {url}): {e}")

    return downloaded_files


def upload_to_github_release(tag: str, files: list[Path]) -> None:
    if not files:
        print("There is no uploadable file.")
        return

    file_paths = [str(f) for f in files]

    check_cmd = ["gh", "release", "view", tag]
    release_exists = subprocess.run(check_cmd, capture_output=True).returncode == 0

    if release_exists:
        print(f"The '{tag}' release is already created. Override files and upload...")
        cmd = ["gh", "release", "upload", tag, *file_paths, "--clobber"]
    else:
        print(f"Teh '{tag}' release not exists. Create and upload...")
        cmd = [
            "gh",
            "release",
            "create",
            tag,
            *file_paths,
            "--title",
            f"VSIX Store ({tag})",
            "--notes",
            "Uploaded VSIX package.",
        ]

    result = subprocess.run(cmd, text=True, capture_output=True)
    if result.returncode == 0:
        print("Successful upload to GitHub Release!")
    else:
        print(f"Eroor during GitHub upload:\n{result.stderr}")


if __name__ == "__main__":
    downloaded = download_vsix_files(VSIX_URLS, DOWNLOAD_DIR)
    upload_to_github_release(RELEASE_TAG, downloaded)