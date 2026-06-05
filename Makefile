.PHONY: sbom clean

sbom:
	python scripts/gen_sbom.py

clean:
	rm -f dist/sbom.json dist/sbom.xml

.DEFAULT_GOAL := sbom
