import os
import subprocess
import tarfile
from pathlib import Path
from marketplace import download_vsix_files

EXTENSIONS = [
    "alefragnani.project-manager@latest",
    "arpaad.go-pretty-preview@latest",
    "bruno-api-client.bruno@latest",
    "charliermarsh.ruff@latest",
    "dbcode.dbcode@latest",
    "detachhead.basedpyright@latest",
    "eamodio.gitlens@latest",
    "esbenp.prettier-vscode@latest",
    "golang.go@0.59.0",
    "hediet.vscode-drawio@latest",
    "humao.rest-client@latest",
    "ms-python.debugpy@latest",
    "ms-python.pylint@latest",
    "ms-python.python@latest",
    "ms-python.vscode-python-envs@latest",
    "ms-vscode.makefile-tools@latest",
    "oracle.sql-developer@latest",
    "pascalreitermann93.vscode-yaml-sort@latest",
    "redhat.java@1.56.2026090208",
    "redhat.vscode-yaml@latest",
    "sonarsource.sonarlint-vscode@latest",
    "vmware.vscode-spring-boot@latest",
    "vscjava.vscode-gradle@latest",
    "vscjava.vscode-java-debug@latest",
    "vscjava.vscode-java-dependency@latest",
    "vscjava.vscode-java-test@latest",
    "vscjava.vscode-maven@latest",
    "wholroyd.jinja@latest",
    "yzhang.markdown-all-in-one@latest",
]

RELEASE_TAG = os.environ.get("GITHUB_REF_NAME") or "latest"
DOWNLOAD_DIR = Path("./downloaded_vsix")
ARCHIVE_NAME = "all-extensions.tar.gz"

def create_tar_gz_bundle(items: list[dict], target_dir: Path, archive_name: str) -> Path | None:
    """Becsomagolja az összes letöltött .vsix fájlt egyetlen .tar.gz archívumba."""
    if not items:
        return None

    archive_path = target_dir / archive_name
    print(f"Creating bundle archive: {archive_path}...")

    with tarfile.open(archive_path, "w:gz") as tar:
        for item in items:
            file_path: Path = item["path"]
            tar.add(file_path, arcname=file_path.name)

    return archive_path


def build_release_notes(items: list[dict], archive_name: str | None = None) -> str:
    """Markdown táblázatot készít a letöltött csomagokból és a tényleges verzióikból."""
    lines = []
    if archive_name:
        lines.extend([
            f"**All-in-one bundle:** `{archive_name}`",
            "",
        ])

    lines.extend([
        "### Included VSIX Packages",
        "",
        "| Extension ID | Requested | Resolved Version | File |",
        "| :--- | :--- | :--- | :--- |",
    ])
    for item in items:
        lines.append(
            f"| `{item['id']}` | `{item['requested']}` | **{item['version']}** | `{item['path'].name}` |"
        )
    return "\n".join(lines)


def upload_to_github_release(tag: str, items: list[dict], extra_files: list[Path] | None = None) -> None:
    if not items:
        print("There is no uploadable file.")
        return

    file_paths = [str(item["path"]) for item in items]
    archive_name = None

    if extra_files:
        for ef in extra_files:
            if ef and ef.exists():
                file_paths.append(str(ef))
                archive_name = ef.name

    notes_content = build_release_notes(items, archive_name=archive_name)
    notes_file = DOWNLOAD_DIR / "release_notes.md"
    notes_file.write_text(notes_content, encoding="utf-8")

    check_cmd = ["gh", "release", "view", tag]
    release_exists = subprocess.run(check_cmd, capture_output=True).returncode == 0

    if release_exists:
        print(f"The '{tag}' release already exists. Overriding files and updating notes...")
        upload_cmd = ["gh", "release", "upload", tag, *file_paths, "--clobber"]
        res_upload = subprocess.run(upload_cmd, text=True, capture_output=True)
        if res_upload.returncode != 0:
            print(f"Error during asset upload:\n{res_upload.stderr}")
            return

        edit_cmd = ["gh", "release", "edit", tag, "--notes-file", str(notes_file)]
        res_edit = subprocess.run(edit_cmd, text=True, capture_output=True)
        if res_edit.returncode == 0:
            print("Successful upload and release notes update!")
        else:
            print(f"Error updating release notes:\n{res_edit.stderr}")
    else:
        print(f"The '{tag}' release does not exist. Creating and uploading...")
        create_cmd = [
            "gh",
            "release",
            "create",
            tag,
            *file_paths,
            "--title",
            f"VSIX Store ({tag})",
            "--notes-file",
            str(notes_file),
        ]
        res_create = subprocess.run(create_cmd, text=True, capture_output=True)
        if res_create.returncode == 0:
            print("Successful release creation and upload!")
        else:
            print(f"Error during GitHub release creation:\n{res_create.stderr}")


if __name__ == "__main__":
    downloaded = download_vsix_files(EXTENSIONS, DOWNLOAD_DIR)
    bundle_path = create_tar_gz_bundle(downloaded, DOWNLOAD_DIR, ARCHIVE_NAME)
    upload_to_github_release(RELEASE_TAG, downloaded, extra_files=[bundle_path] if bundle_path else None)