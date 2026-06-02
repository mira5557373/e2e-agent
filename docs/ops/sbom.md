# Software Bill of Materials (SBOM) Generation

## Purpose

The SBOM (Software Bill of Materials) documents all direct and transitive Python dependencies used by `e2e-agent`. This transparency is essential for supply-chain security and regulatory compliance.

**Consumers:**
- **Dependabot** — automated dependency vulnerability alerts
- **Snyk** — continuous vulnerability scanning
- **Internal compliance teams** — audits, licensing checks
- **Release engineering** — inclusion in release checksums and attestations

## Format & Version

- **Format:** CycloneDX 1.5 (open standard, machine-readable)
- **Outputs:**
  - `dist/sbom.json` — JSON format for programmatic access
  - `dist/sbom.xml` — XML format for legacy tooling
- **Reproducibility:** SBOMs are byte-identical across runs (timestamps omitted, sorted output)

## Regeneration

### Quick Start

```bash
# Install SBOM dependencies (one-time)
pip install -e ".[sbom]"

# Generate SBOM
python scripts/gen_sbom.py

# Or via Makefile (if available)
make sbom
```

### Advanced Options

```bash
# Output to custom directory
python scripts/gen_sbom.py --output-dir /path/to/output

# Verbose logging
python scripts/gen_sbom.py --verbose
```

## Exit Codes

- `0` — SBOM generation succeeded
- `1` — SBOM generation failed (missing dependencies, validation error, I/O error)
- `2` — Usage error (invalid arguments)

## Output Location

Generated artifacts are written to `dist/`:
- `dist/sbom.json` — Main SBOM in JSON format (~120 KB)
- `dist/sbom.xml` — XML variant (~128 KB)

## Metadata

Both outputs include project metadata:
- **Name:** `e2e-agent`
- **Version:** read from `pyproject.toml`
- **PURL:** Package URL (e.g., `pkg:pypi/e2e-agent@0.1.0.dev0`)
- **Component type:** `application`

## Dependencies

The script requires:
- **cyclonedx-bom ≥4.0** — SBOM generation and CycloneDX 1.5 support
- **jsonschema ≥4.0** — schema validation
- **Python ≥3.11**

Install via: `pip install -e ".[sbom]"`

## Artifact Retention

### Main Branch

**Do NOT commit `dist/sbom.*` to the repository.** They are generated artifacts, not source code.
- Add `dist/` to `.gitignore` (should already be present)
- SBOMs are rebuilt during release workflows

### Release Process

SBOM files are generated on release tags:
1. CI triggers `make sbom` or `python scripts/gen_sbom.py`
2. Artifacts are uploaded to the release notes or S3
3. SHA256 hashes are included in release checksums for integrity verification

### Retention Policy

- **Main / dev branches:** Not retained (regenerated on demand)
- **Release tags:** Retained in release artifacts, not in git
- **Local development:** Artifacts in `dist/` can be safely deleted; regenerate with `make clean && make sbom`

## Schema Validation

The script validates the JSON output by checking required CycloneDX 1.5 fields:
- `bomFormat` == "CycloneDX"
- `specVersion` == "1.5"
- `version` field present
- `metadata` section present

Validation is performed by default. If validation fails:
1. Check the error message for which field is missing or invalid
2. Verify `pyproject.toml` exists and is readable
3. Ensure the installed `cyclonedx-bom` version is ≥4.0 (check with `pip show cyclonedx-bom`)

## Troubleshooting

### Error: `cyclonedx-bom not installed`

```bash
pip install -e ".[sbom]"
```

### Error: `Could not find pyproject.toml`

The script walks the directory tree from `cwd` upward to find `pyproject.toml`. Make sure:
- You run the script from the project root or any subdirectory
- `pyproject.toml` exists in the project root

### Error: `Failed to generate SBOM` with no details

Enable verbose logging:
```bash
python scripts/gen_sbom.py --verbose
```

Then check the output for module import or dependency resolution errors.

### Dependency count seems low

Ensure your environment has all dependencies installed:
```bash
pip install -e ".[sbom]"
# Then regenerate
python scripts/gen_sbom.py
```

### SBOM has incorrect version or name

Verify `pyproject.toml`:
```bash
python -c "import tomllib; print(tomllib.loads(open('pyproject.toml', 'rb').read())['project'])"
```

The script reads:
- `project.name` → SBOM metadata component name
- `project.version` → SBOM metadata component version

## Integration Points

### CI/CD Pipeline

SBOM generation is part of the release pipeline (p5-m4+). Example GitHub Actions step:

```yaml
- name: Generate SBOM
  run: make sbom
  
- name: Upload SBOM
  uses: actions/upload-artifact@v3
  with:
    name: sbom
    path: dist/sbom.*
```

### Dependency Updates

When dependencies are upgraded:
1. Run `pip install -e ".[sbom]"` to update your environment
2. Regenerate SBOMs: `make sbom` or `python scripts/gen_sbom.py`
3. Commit the script changes (not the artifacts), CI will regenerate at release time

## References

- [CycloneDX Specification](https://cyclonedx.org/)
- [cyclonedx-bom Project](https://github.com/CycloneDX/cyclonedx-python/)
- [SBOM Spec §11](../superpowers/specs/2026-05-21-e2e-agent-design.md#supply-chain)
