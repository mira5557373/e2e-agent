import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def scripts_dir():
    """Return the scripts directory."""
    return Path(__file__).parent.parent / "scripts"


@pytest.fixture
def gen_sbom_script(scripts_dir):
    """Return the path to gen_sbom.py."""
    return scripts_dir / "gen_sbom.py"


@pytest.fixture
def temp_output_dir():
    """Provide a temporary directory for SBOM output."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def project_root():
    """Return the project root directory."""
    return Path(__file__).parent.parent


class TestGenSbomBasics:
    """Test basic imports and execution."""

    def test_gen_sbom_imports(self, gen_sbom_script):
        """Script should import without errors."""
        result = subprocess.run(
            [sys.executable, str(gen_sbom_script), "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        # Help should be available or script should load
        assert result.returncode in (0, 2), f"stderr: {result.stderr}"

    def test_gen_sbom_exit_code_on_success(self, gen_sbom_script, project_root):
        """Script should exit 0 on successful SBOM generation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                text=True,
                cwd=str(project_root),
                timeout=30,
            )
            assert result.returncode == 0, f"stderr: {result.stderr}"


class TestGenSbomOutput:
    """Test SBOM output format and content."""

    def test_gen_sbom_produces_valid_json(self, gen_sbom_script, project_root):
        """Output should be valid, parseable JSON."""
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom_json = Path(tmpdir) / "sbom.json"
            assert sbom_json.exists(), "sbom.json not created"
            assert sbom_json.stat().st_size > 0, "sbom.json is empty"

            with open(sbom_json) as f:
                data = json.load(f)
            assert isinstance(data, dict), "SBOM should be a JSON object"
            assert "metadata" in data, "SBOM missing metadata"

    def test_gen_sbom_writes_both_formats(self, gen_sbom_script, project_root):
        """Both JSON and XML formats should be created."""
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom_json = Path(tmpdir) / "sbom.json"
            sbom_xml = Path(tmpdir) / "sbom.xml"
            assert sbom_json.exists(), "sbom.json not created"
            assert sbom_xml.exists(), "sbom.xml not created"
            assert sbom_json.stat().st_size > 0, "sbom.json is empty"
            assert sbom_xml.stat().st_size > 0, "sbom.xml is empty"


class TestGenSbomMetadata:
    """Test SBOM metadata content."""

    def test_gen_sbom_includes_metadata_component(self, gen_sbom_script, project_root):
        """SBOM should include metadata.component with name and version."""
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom_json = Path(tmpdir) / "sbom.json"
            with open(sbom_json) as f:
                data = json.load(f)

            assert "metadata" in data, "Missing metadata"
            assert "component" in data["metadata"], "Missing metadata.component"
            component = data["metadata"]["component"]
            assert "name" in component, "Missing component.name"
            assert "version" in component, "Missing component.version"
            assert component["name"] == "e2e-agent", f"Expected name 'e2e-agent', got {component['name']}"
            assert component["version"], "Version should not be empty"
            assert "purl" in component or "bom-ref" in component, "Missing PURL or bom-ref"


class TestGenSbomDependencies:
    """Test dependency enumeration in SBOM."""

    def test_gen_sbom_includes_dependencies(self, gen_sbom_script, project_root):
        """SBOM should list ≥10 transitive dependencies."""
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom_json = Path(tmpdir) / "sbom.json"
            with open(sbom_json) as f:
                data = json.load(f)

            components = data.get("components", [])
            assert len(components) >= 10, f"Expected ≥10 dependencies, got {len(components)}"


class TestGenSbomSchema:
    """Test CycloneDX schema compliance."""

    def test_gen_sbom_conforms_to_schema(self, gen_sbom_script, project_root):
        """SBOM should conform to CycloneDX 1.5 JSON schema."""
        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom_json = Path(tmpdir) / "sbom.json"
            with open(sbom_json) as f:
                data = json.load(f)

            assert "bomFormat" in data, "Missing bomFormat"
            assert data["bomFormat"] == "CycloneDX", f"Expected 'CycloneDX', got {data['bomFormat']}"
            assert "specVersion" in data, "Missing specVersion"
            assert data["specVersion"] == "1.5", f"Expected '1.5', got {data['specVersion']}"
            assert "version" in data, "Missing version field"


class TestGenSbomFlags:
    """Test CLI flags and options."""

    def test_gen_sbom_supports_output_dir_flag(self, gen_sbom_script, project_root):
        """Script should respect --output-dir flag."""
        with tempfile.TemporaryDirectory() as tmpdir:
            result = subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                text=True,
                cwd=str(project_root),
                timeout=30,
            )
            assert result.returncode == 0, f"Script failed: {result.stderr}"
            sbom_json = Path(tmpdir) / "sbom.json"
            assert sbom_json.exists(), f"SBOM not created in {tmpdir}"


class TestGenSbomErrorHandling:
    """Test error handling and exit codes."""

    def test_gen_sbom_exit_code_on_missing_pyproject(self, gen_sbom_script):
        """Script should return 1 if pyproject.toml not found."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Run from a directory without pyproject.toml
            result = subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                text=True,
                cwd=tmpdir,  # Empty directory
                timeout=30,
            )
            # Script should fail because no pyproject.toml is found
            assert result.returncode != 0, "Script should fail without pyproject.toml"


class TestGenSbomIdempotency:
    """Test idempotent behavior."""

    def test_gen_sbom_idempotent(self, gen_sbom_script, project_root):
        """Running script twice should produce identical output."""
        import hashlib

        with tempfile.TemporaryDirectory() as tmpdir:
            # First run
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom1 = Path(tmpdir) / "sbom.json"
            hash1 = hashlib.sha256(sbom1.read_bytes()).hexdigest()

            # Clear and second run
            sbom1.unlink()
            subprocess.run(
                [sys.executable, str(gen_sbom_script), "--output-dir", tmpdir],
                capture_output=True,
                cwd=str(project_root),
                timeout=30,
            )
            sbom2 = Path(tmpdir) / "sbom.json"
            hash2 = hashlib.sha256(sbom2.read_bytes()).hexdigest()

            assert hash1 == hash2, "Two runs produced different SBOM content"
