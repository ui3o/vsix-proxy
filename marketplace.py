
#!/usr/bin/env python3

"""
VS Code Marketplace Downloader

Download VS Code extensions from the Marketplace.

Extension format:
    publisher.extension@version

Examples:
    ms-python.python@latest
    golang.go@0.59.0
    redhat.java@1.56.2026090208

Public API:
    get_extension(extension_id)
    get_extension_info(spec)
    download_extension(info, output_dir)
    download_vsix_files(extensions, output_dir)
"""

import re
import requests

from pathlib import Path


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Configuration
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

API_URL = (
    "https://marketplace.visualstudio.com/"
    "_apis/public/gallery/extensionquery"
)

PLATFORM = "linux-x64"

HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json;api-version=7.2-preview.1",
    "User-Agent": "Mozilla/5.0",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Parse extension specification
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def parse_extension_spec(spec: str) -> tuple[str, str]:
    """
    Parse publisher.extension@version.

    Examples:
        ms-python.python@latest
        golang.go@0.59.0
    """

    extension_id, separator, version = spec.strip().rpartition("@")

    if not separator:
        extension_id = spec.strip()
        version = "latest"

    if not extension_id or not version:
        raise ValueError(f"Invalid extension specification: {spec}")

    return extension_id, version


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Fetch extension metadata
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def get_extension(extension_id: str) -> dict:
    """Fetch extension information from Marketplace."""

    payload = {
        "filters": [
            {
                "criteria": [
                    {
                        "filterType": 7,
                        "value": extension_id,
                    }
                ],
                "pageNumber": 1,
                "pageSize": 1,
                "sortBy": 0,
                "sortOrder": 0,
            }
        ],
        "flags": 16863,
    }

    response = SESSION.post(
        API_URL,
        json=payload,
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    try:
        extension = data["results"][0]["extensions"][0]
    except (KeyError, IndexError, TypeError):
        raise ValueError(f"Extension not found: {extension_id}")

    return extension


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Check stable versions
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def is_stable_version(version: dict) -> bool:
    """Check whether an extension version is marked as a prerelease."""

    properties = version.get("properties", [])

    for prop in properties:
        if (
            prop.get("key") == "Microsoft.VisualStudio.Code.PreRelease"
            and prop.get("value", "").lower() == "true"
        ):
            return False

    return True


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Get requested version
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def get_version(extension: dict, requested_version: str) -> dict:
    """
    Find the requested extension version.

    latest:
        Select the latest stable version returned by Marketplace.

    pinned:
        Select the exact requested version.

    Platform priority:
        1. linux-x64
        2. universal
        3. Platform-independent package
    """

    versions = extension.get("versions", [])

    if not versions:
        raise ValueError("No versions available.")

    if requested_version == "latest":
        candidates = [
            version
            for version in versions
            if is_stable_version(version)
        ]

    else:
        candidates = [
            version
            for version in versions
            if version.get("version") == requested_version
        ]

        if not candidates:
            raise ValueError(
                f"Version {requested_version} not found."
            )

    if not candidates:
        raise ValueError("No stable versions available.")

    # Marketplace returns versions ordered by release.
    # Select the first matching version before choosing its platform.
    selected_version = candidates[0]["version"]

    candidates = [
        version
        for version in candidates
        if version["version"] == selected_version
    ]

    # Prefer Linux x64, then universal, then platform-independent.
    for target in ("linux-x64", "universal", None):
        for version in candidates:
            if version.get("targetPlatform") == target:
                return version

    raise ValueError(
        f"No compatible package found for {PLATFORM}."
    )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Get extension information
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def get_extension_info(spec: str) -> dict:
    """Retrieve extension metadata and requested version."""

    extension_id, requested_version = parse_extension_spec(spec)

    extension = get_extension(extension_id)

    version = get_version(
        extension,
        requested_version,
    )

    return {
        "id": extension_id,
        "requested": requested_version,
        "publisher": extension["publisher"]["publisherName"],
        "name": extension["extensionName"],
        "display_name": extension.get("displayName", ""),
        "description": extension.get("shortDescription", ""),
        "version": version["version"],
        "platform": version.get("targetPlatform") or "universal",
        "files": version.get("files", []),
    }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Display extension information
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def print_extension_info(info: dict) -> None:
    """Display extension metadata."""

    print(f"\nExtension:   {info['id']}")
    print(f"Name:        {info['display_name']}")
    print(f"Publisher:   {info['publisher']}")
    print(f"Requested:   {info['requested']}")
    print(f"Version:     {info['version']}")
    print(f"Platform:    {info['platform']}")
    print(f"Description: {info['description']}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Download extension
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def download_extension(
    info: dict,
    output_dir: Path,
) -> Path:
    """Download an extension VSIX package."""

    vsix_url = next(
        (
            file["source"]
            for file in info["files"]
            if file.get("assetType")
            == "Microsoft.VisualStudio.Services.VSIXPackage"
        ),
        None,
    )

    if not vsix_url:
        raise ValueError(
            f"VSIX package not found: {info['id']}"
        )

    # Keep filenames filesystem-safe.
    filename = (
        f"{info['publisher']}."
        f"{info['name']}-"
        f"{info['version']}-"
        f"{info['platform']}.vsix"
    )

    filename = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)

    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / filename
    temporary_path = output_path.with_suffix(".vsix.part")

    print(f"[DOWNLOAD] {filename}")

    try:
        with SESSION.get(
            vsix_url,
            stream=True,
            timeout=60,
        ) as response:

            response.raise_for_status()

            with temporary_path.open("wb") as file:
                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):
                    if chunk:
                        file.write(chunk)

        temporary_path.replace(output_path)

    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise

    print(f"[OK] Saved to {output_path}")

    return output_path


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Download multiple extensions
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def download_vsix_files(
    extensions: list[str],
    output_dir: Path,
) -> list[dict]:
    """
    Download multiple VS Code extensions.

    Args:
        extensions:
            List of extension specifications.

        output_dir:
            Directory where VSIX files will be saved.

    Returns:
        List of successfully downloaded extensions.

        Each item contains:
            {
                "id": "ms-python.python",
                "requested": "latest",
                "version": "2025.x",
                "path": Path("downloaded_vsix/ms-python.python-...vsix")
            }
    """

    output_dir = Path(output_dir)

    downloaded = []
    failed = []

    print(f"\nFound {len(extensions)} extensions.")
    print(f"Target platform: {PLATFORM}")
    print(f"Output directory: {output_dir.resolve()}")

    for spec in extensions:

        print("\n" + "=" * 65)

        try:
            # Fetch extension information.
            info = get_extension_info(spec)

            print_extension_info(info)

            # Download VSIX.
            output_path = download_extension(
                info,
                output_dir,
            )

            # Store download information.
            downloaded.append({
                "id": info["id"],
                "requested": info["requested"],
                "version": info["version"],
                "path": output_path,
            })

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            OSError,
        ) as error:

            print(f"[ERROR] {spec}: {error}")
            failed.append(spec)

    # Summary.
    print("\n" + "=" * 65)
    print("DOWNLOAD SUMMARY")
    print("=" * 65)

    print(f"Total:      {len(extensions)}")
    print(f"Successful: {len(downloaded)}")
    print(f"Failed:     {len(failed)}")

    if failed:
        print("\nFailed extensions:")
        for extension in failed:
            print(f"  - {extension}")

    print(f"\nOutput: {output_dir.resolve()}")
    print("=" * 65)

    return downloaded


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Standalone execution
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(
        description="VS Code Marketplace Downloader"
    )

    parser.add_argument(
        "extensions",
        nargs="*",
        help="Extension IDs in publisher.extension@version format.",
    )

    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("artifacts"),
        help="Download directory (default: artifacts).",
    )

    args = parser.parse_args()

    if not args.extensions:
        print("Usage: python marketplace.py publisher.extension@latest")
        raise SystemExit(1)

    download_vsix_files(
        args.extensions,
        args.output_dir,
    )
