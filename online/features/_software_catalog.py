"""Static starting candidates for software_manager; no discovery or installation.

PackageIdentifier and vendor links were read from Microsoft's public
microsoft/winget-pkgs manifests on SOURCE_CHECKED_DATE. Manifest URLs identify
the evidence inspected, not a version to install. A live package-manager show
and current official vendor information must precede a recommendation/plan.
This helper does not import Mark configuration, inspect hardware, or perform I/O.
"""
from __future__ import annotations

from copy import deepcopy


PREPARED_DATE = "2026-10-25"
SOURCE_CHECKED_DATE = "2026-10-25"
_MANIFEST_BASE = "https://github.com/microsoft/winget-pkgs/blob/master/manifests/"


def _candidate(package_id, name, vendor_url, manifest_path, fit, tradeoff, requirements_url=None):
    item = {"package_id": package_id, "name": name, "vendor_url": vendor_url,
            "package_source": "winget", "source_manifest_url": _MANIFEST_BASE + manifest_path,
            "fit": fit, "tradeoff": tradeoff}
    if requirements_url is not None:
        item["requirements_url"] = requirements_url
    return item


_CANDIDATES = {
    "video_editing": [
        _candidate(
            "Meltytech.Shotcut", "Shotcut", "https://shotcut.org/",
            "m/Meltytech/Shotcut/26.9.27/Meltytech.Shotcut.locale.en-US.yaml",
            "Timeline video editing, trimming, titles and filters.",
            "Complex effects and high-resolution footage can need proxies and preview scaling.",
            "https://shotcut.org/FAQ/#what-are-the-minimum-system-requirements"),
        _candidate(
            "KDE.Kdenlive", "Kdenlive", "https://kdenlive.org/",
            "k/KDE/Kdenlive/26.08.2/KDE.Kdenlive.locale.en-US.yaml",
            "Timeline video editing with multiple video and audio tracks.",
            "Timeline playback uses the CPU; proxies and reduced preview resolution can help.",
            "https://docs.kdenlive.org/en/getting_started/installation.html#minimum-system-requirements"),
    ],
    "screen_recording": [
        _candidate(
            "OBSProject.OBSStudio", "OBS Studio", "https://obsproject.com/",
            "o/OBSProject/OBSStudio/33.0.0/OBSProject.OBSStudio.locale.en-US.yaml",
            "Record or stream scenes combining screen, window, camera and audio sources.",
            "Sources, audio routing and recording quality need separate configuration."),
    ],
    "audio_editing": [
        _candidate(
            "Audacity.Audacity", "Audacity", "https://www.audacityteam.org/",
            "a/Audacity/Audacity/4.0.1.262721353/Audacity.Audacity.locale.en-US.yaml",
            "Record, edit, analyze and export audio.",
            "Check the required audio formats, effects and plugin workflow before choosing."),
    ],
    "image_editing": [
        _candidate(
            "GIMP.GIMP.3", "GIMP", "https://www.gimp.org/",
            "g/GIMP/GIMP/3/3.2.6.0/GIMP.GIMP.3.locale.en-US.yaml",
            "Photo retouching, image composition and pixel-based artwork.",
            "Check file-format compatibility and any required third-party plugins."),
        _candidate(
            "Inkscape.Inkscape", "Inkscape", "https://inkscape.org/",
            "i/Inkscape/Inkscape/1.4.4/Inkscape.Inkscape.locale.en-US.yaml",
            "Vector artwork, diagrams, icons and SVG editing.",
            "Check whether the task needs vector or pixel editing and verify export formats."),
    ],
    "coding": [
        _candidate(
            "Microsoft.VisualStudioCode", "Visual Studio Code", "https://code.visualstudio.com/",
            "m/Microsoft/VisualStudioCode/1.142.0/Microsoft.VisualStudioCode.locale.en-US.yaml",
            "Edit code and use language tooling and debugging extensions.",
            "Language runtimes, extensions and accounts may need separate setup."),
        _candidate(
            "Git.Git", "Git for Windows", "https://gitforwindows.org/",
            "g/Git/Git/2.56.0.3/Git.Git.locale.en-US.yaml",
            "Track source-code changes and work with Git repositories.",
            "Repository identity and remote credentials need separate setup."),
        _candidate(
            "GitHub.cli", "GitHub CLI", "https://cli.github.com/",
            "g/GitHub/cli/2.103.2/GitHub.cli.locale.en-US.yaml",
            "Use GitHub repositories, issues and pull requests from the terminal.",
            "GitHub authentication and repository access need separate setup."),
    ],
    "3d": [
        _candidate(
            "BlenderFoundation.Blender", "Blender", "https://www.blender.org/",
            "b/BlenderFoundation/Blender/5.2.3/BlenderFoundation.Blender.locale.en-US.yaml",
            "Create 3D models, animation and rendered scenes.",
            "Learning effort and rendering resources depend on the scene; check current requirements."),
    ],
    "documents": [
        _candidate(
            "TheDocumentFoundation.LibreOffice", "LibreOffice", "https://www.libreoffice.org/",
            "t/TheDocumentFoundation/LibreOffice/26.8.1.1/TheDocumentFoundation.LibreOffice.locale.en-US.yaml",
            "Create and edit documents, spreadsheets and presentations.",
            "Check layout and macro compatibility using copies of representative documents."),
    ],
}

TASKS = tuple(_CANDIDATES)

_NEXT_STEPS = (
    "Use the user's existing task context first; clarify only missing constraints such as file formats, project complexity, privacy, budget and experience.",
    "Use software_manager show for the exact package_id and winget source. Check current version, publisher, installer scope, architecture and terms; do not treat the cited manifest version as the requested version.",
    "Read current official vendor pages and requirements before recommending. Consider the laptop's available physical RAM, CPU, GPU, free storage and concurrent workloads; installed RAM alone does not predict performance.",
    "Explain the fit and tradeoff, obtain the user's package choice where needed, then prepare the exact installation plan. A shortlist does not authorize installation or account login.",
)


def shortlist(task: str) -> dict:
    """Return independent advisory data for one exact TASKS category.

    Unknown categories and unsupported input types raise ValueError. There is
    no fuzzy match, default selection, hardware estimate or live network call.
    """
    if not isinstance(task, str) or task not in _CANDIDATES:
        raise ValueError("Choose one exact software task: " + ", ".join(TASKS) + ".")
    return {
        "schema_version": 1, "task": task,
        "prepared_date": PREPARED_DATE, "source_checked_date": SOURCE_CHECKED_DATE,
        "static_seed": True, "live_check_performed": False,
        "availability_verified": False, "pricing_verified": False,
        "hardware_compatibility_verified": False, "installation_authorized": False,
        "selected_package_id": None,
        "advisory": (
            "Static starting candidates only. Ordering is not a ranking. This is not an exhaustive catalog, "
            "fresh availability/pricing research or hardware certification. Source URLs record the manifests "
            "inspected on source_checked_date; they do not pin an installation version. The function selects "
            "nothing, downloads nothing and installs nothing. Coding entries serve different roles and are not an install bundle."
        ),
        "candidates": deepcopy(_CANDIDATES[task]),
        "next_steps": list(_NEXT_STEPS),
    }
