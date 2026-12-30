"""Shared test helpers.

Tests never read or write the repo's own ``docs/`` or ``logs/``. They build a
throwaway workspace instead: a copy of the scripts and the shared naming doc,
plus two products:

- ``acme``  - a small valid product from ``tests/fixtures/acme``.
- ``blank`` - the shipped empty product template from ``templates/product``,
  copied the same way the setup command copies it.
"""

import importlib.util
import shutil
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SCRIPTS = (
    "validate-analytics-docs.py",
    "run-daily-validation.py",
    "run-posthog-catalog-validation.py",
)
PRODUCT_DOCS = ("event-schema.md", "event-catalog.md")


def build_workspace(products=("acme", "blank")):
    """Create a temporary workspace and return its root path."""
    root = Path(tempfile.mkdtemp(prefix="analytics-os-test-"))
    (root / "scripts").mkdir()
    for script in SCRIPTS:
        shutil.copy(REPO_ROOT / "scripts" / script, root / "scripts" / script)

    shared = root / "docs" / "shared"
    shared.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "docs" / "shared" / "naming-and-event-types.md", shared)

    for product in products:
        target = root / "docs" / product
        target.mkdir(parents=True)
        source = REPO_ROOT / "templates" / "product" if product == "blank" else FIXTURES_DIR / product
        for doc in PRODUCT_DOCS:
            shutil.copy(source / doc, target / doc)
    return root


def remove_workspace(root):
    shutil.rmtree(root, ignore_errors=True)


def load_module(path, name):
    """Load a script as a module. Its REPO_ROOT resolves to the script's own workspace."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
