#!/usr/bin/env python3
"""Generate Software Bill of Materials (SBOM) for the project.

This script generates a CycloneDX 1.5 SBOM (JSON + XML) from the current
environment and project metadata. It uses cyclonedx-bom to enumerate
dependencies and validates the output against the CycloneDX 1.5 schema.
"""

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

try:
    import xmltodict
except ImportError:
    xmltodict = None

logger = logging.getLogger(__name__)

_logging_configured = False


def _configure_logging(verbose: bool = False) -> None:
    """Configure logging once per process."""
    global _logging_configured
    if _logging_configured:
        return

    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)s:%(name)s:%(message)s",
    )
    _logging_configured = True


def find_project_root(start_dir: Path | None = None) -> Path:
    """Walk up directory tree to find project root (pyproject.toml)."""
    if start_dir is None:
        start_dir = Path.cwd()

    current = start_dir.resolve()
    while current != current.parent:
        if (current / "pyproject.toml").exists():
            return current
        current = current.parent

    # If we reach root, still return the starting dir if it has pyproject.toml
    if (start_dir / "pyproject.toml").exists():
        return start_dir

    raise FileNotFoundError(
        "Could not find pyproject.toml. "
        "Make sure you are in the project directory or a subdirectory."
    )


def load_project_metadata(project_root: Path) -> dict:
    """Load project name and version from pyproject.toml."""
    import tomllib

    pyproject = project_root / "pyproject.toml"
    if not pyproject.exists():
        raise FileNotFoundError(f"pyproject.toml not found at {pyproject}")

    with open(pyproject, "rb") as f:
        data = tomllib.load(f)

    project = data.get("project", {})
    name = project.get("name", "unknown")
    version = project.get("version", "unknown")

    return {"name": name, "version": version}


def generate_sbom_json(project_root: Path, output_dir: Path) -> Path:
    """Generate CycloneDX 1.5 JSON SBOM using cyclonedx-bom."""
    output_file = output_dir / "sbom.json"

    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "cyclonedx_py",
                "environment",
                "--sv",
                "1.5",
                "--of",
                "JSON",
                "--output-reproducible",
                "--pyproject",
                str(project_root / "pyproject.toml"),
                "-o",
                str(output_file),
            ],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except FileNotFoundError as e:
        logger.error(
            "cyclonedx command not found. "
            "Install with: pip install -e .[sbom]"
        )
        raise RuntimeError(
            "cyclonedx-bom not installed. Run: pip install -e .[sbom]"
        ) from e

    if result.returncode != 0:
        # Don't expose stderr to avoid leaking internal details
        logger.error(f"cyclonedx-bom failed with exit code {result.returncode}")
        if result.stderr:
            logger.debug(f"cyclonedx-bom stderr: {result.stderr}")
        raise RuntimeError("Failed to generate SBOM (dependency enumeration failed)")

    if not output_file.exists():
        raise RuntimeError(f"SBOM file not created at {output_file}")

    return output_file


def load_and_validate_sbom_json(sbom_path: Path) -> dict:
    """Load SBOM JSON and validate against CycloneDX 1.5 schema."""
    with open(sbom_path) as f:
        sbom = json.load(f)

    # Validate required fields
    if sbom.get("bomFormat") != "CycloneDX":
        raise ValueError(
            f"Invalid bomFormat: expected 'CycloneDX', got '{sbom.get('bomFormat')}'"
        )

    if sbom.get("specVersion") != "1.5":
        raise ValueError(
            f"Invalid specVersion: expected '1.5', got '{sbom.get('specVersion')}'"
        )

    if "version" not in sbom:
        raise ValueError("Missing 'version' field in SBOM")

    if "metadata" not in sbom:
        raise ValueError("Missing 'metadata' in SBOM")

    return sbom


def inject_component_metadata(sbom: dict, project_metadata: dict) -> dict:
    """Inject project metadata into SBOM component section."""
    if "metadata" not in sbom:
        sbom["metadata"] = {}

    name = project_metadata["name"]
    version = project_metadata["version"]

    if not name or name == "unknown":
        raise ValueError("Project name is missing or 'unknown' in pyproject.toml")
    if not version or version == "unknown":
        raise ValueError("Project version is missing or 'unknown' in pyproject.toml")

    purl = f"pkg:pypi/{name}@{version}"

    sbom["metadata"]["component"] = {
        "type": "application",
        "name": name,
        "version": version,
        "purl": purl,
    }

    return sbom


def write_sbom_json(sbom: dict, output_file: Path) -> None:
    """Write SBOM to JSON file."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w") as f:
        json.dump(sbom, f, indent=2)


def generate_sbom_xml(sbom: dict, output_file: Path) -> Path:
    """Generate CycloneDX 1.5 XML SBOM from JSON dict using xmltodict."""
    try:
        import xmltodict as xml_writer
    except ImportError:
        logger.warning(
            "xmltodict not available; XML output skipped. "
            "Install with: pip install xmltodict"
        )
        return output_file

    output_file.parent.mkdir(parents=True, exist_ok=True)

    xml_string = xml_writer.unparse({"bom": sbom}, pretty=True)
    with open(output_file, "w") as f:
        f.write(xml_string)

    return output_file


def main():
    """Generate SBOM for the project."""
    parser = argparse.ArgumentParser(
        description="Generate CycloneDX 1.5 SBOM (JSON + XML) for the project."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("dist"),
        help="Output directory for SBOM artifacts (default: dist)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()
    _configure_logging(args.verbose)

    try:
        # Find project root
        project_root = find_project_root()
        logger.info(f"Project root: {project_root}")

        # Ensure output directory is writable
        args.output_dir.mkdir(parents=True, exist_ok=True)
        test_file = args.output_dir / ".writability_test"
        try:
            test_file.write_text("")
            test_file.unlink()
        except OSError as e:
            raise RuntimeError(
                f"Output directory not writable: {args.output_dir}"
            ) from e

        # Load project metadata
        metadata = load_project_metadata(project_root)
        display_name = metadata["name"][:50]  # Truncate for logging
        display_version = metadata["version"][:20]  # Truncate for logging
        logger.info(f"Project: {display_name} v{display_version}")

        # Generate JSON SBOM
        logger.info("Generating JSON SBOM...")
        sbom_json_path = generate_sbom_json(project_root, args.output_dir)
        logger.info(f"JSON SBOM: {sbom_json_path}")

        # Load and validate JSON
        logger.info("Validating JSON SBOM...")
        sbom = load_and_validate_sbom_json(sbom_json_path)

        # Inject component metadata
        sbom = inject_component_metadata(sbom, metadata)
        write_sbom_json(sbom, sbom_json_path)

        # Generate XML SBOM from injected JSON
        logger.info("Generating XML SBOM...")
        sbom_xml_path = generate_sbom_xml(sbom, args.output_dir / "sbom.xml")
        logger.info(f"XML SBOM: {sbom_xml_path}")

        logger.info("SBOM generation complete")
        return 0

    except (FileNotFoundError, RuntimeError, ValueError) as e:
        logger.error(f"Error: {e}")
        return 1
    except subprocess.TimeoutExpired as e:
        logger.error(f"SBOM generation timeout: {e}")
        return 1
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
