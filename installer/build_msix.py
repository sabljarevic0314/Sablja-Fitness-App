"""Package build/windows_release into an unsigned .msix for Microsoft Store upload."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = ROOT / "build" / "windows_release"
STAGE_DIR = ROOT / "build" / "msix_stage"
DIST_DIR = ROOT / "dist"
ICON_PATH = ROOT / "assets" / "icon.png"

STORE_IDENTITY_NAME = "Sabljarevic.SabljaFitness"
STORE_PUBLISHER = "CN=D5F1707A-42C6-4E43-90CA-79E7A2DDF8CC"
STORE_PUBLISHER_DISPLAY = "Sabljarevic"
APP_DISPLAY_NAME = "Sablja Fitness"
APP_EXE = "sablja-fitness-app.exe"


def _read_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"(\d+\.\d+\.\d+)"', text, re.MULTILINE)
    if not m:
        raise RuntimeError("Could not find version in pyproject.toml")
    return m.group(1)


def _find_makeappx() -> Path:
    kits_root = Path(r"C:\Program Files (x86)\Windows Kits\10\bin")
    candidates = sorted(kits_root.glob("*/x64/makeappx.exe"), reverse=True)
    if not candidates:
        raise FileNotFoundError("makeappx.exe not found under Windows Kits 10")
    return candidates[0]


def _generate_logos(images_dir: Path) -> None:
    images_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(ICON_PATH) as src:
        icon = src.convert("RGBA")
        for name, size in (
            ("StoreLogo.png", (50, 50)),
            ("Square44x44Logo.png", (44, 44)),
            ("Square44x44Logo.targetsize-24_altform-unplated.png", (24, 24)),
            ("Square150x150Logo.png", (150, 150)),
        ):
            icon.resize(size, Image.Resampling.LANCZOS).save(images_dir / name)

        wide = Image.new("RGBA", (310, 150), (0, 0, 0, 0))
        badge = icon.resize((120, 120), Image.Resampling.LANCZOS)
        wide.paste(badge, ((310 - 120) // 2, (150 - 120) // 2), badge)
        wide.save(images_dir / "Wide310x150Logo.png")


def _write_manifest(stage_dir: Path, version_4part: str) -> None:
    manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<Package
  xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap rescap">

  <Identity
    Name="{STORE_IDENTITY_NAME}"
    Publisher="{STORE_PUBLISHER}"
    Version="{version_4part}"
    ProcessorArchitecture="x64" />

  <Properties>
    <DisplayName>{APP_DISPLAY_NAME}</DisplayName>
    <PublisherDisplayName>{STORE_PUBLISHER_DISPLAY}</PublisherDisplayName>
    <Logo>Images\\StoreLogo.png</Logo>
  </Properties>

  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>

  <Resources>
    <Resource Language="en-us" />
  </Resources>

  <Applications>
    <Application
      Id="SabljaFitness"
      Executable="{APP_EXE}"
      EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements
        DisplayName="{APP_DISPLAY_NAME}"
        Description="Offline-first calorie counter, macro tracker, and fitness guide built on official food-composition databases."
        BackgroundColor="transparent"
        Square150x150Logo="Images\\Square150x150Logo.png"
        Square44x44Logo="Images\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Images\\Wide310x150Logo.png" />
      </uap:VisualElements>
    </Application>
  </Applications>

  <Capabilities>
    <Capability Name="internetClient" />
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"""
    (stage_dir / "AppxManifest.xml").write_text(manifest, encoding="utf-8")


def main() -> None:
    if not (BUILD_DIR / APP_EXE).exists():
        raise FileNotFoundError(f"Missing {BUILD_DIR / APP_EXE}; build windows_release first.")

    version = _read_version()
    version_4part = f"{version}.0"

    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    shutil.copytree(BUILD_DIR, STAGE_DIR)

    _generate_logos(STAGE_DIR / "Images")
    _write_manifest(STAGE_DIR, version_4part)

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    out_msix = DIST_DIR / f"SabljaFitnessApp-{version}.msix"
    makeappx = _find_makeappx()

    cmd = [str(makeappx), "pack", "/d", str(STAGE_DIR), "/p", str(out_msix), "/o"]
    subprocess.run(cmd, check=True)
    print(f"Created {out_msix} ({out_msix.stat().st_size / (1024 * 1024):.1f} MB)")


if __name__ == "__main__":
    main()
