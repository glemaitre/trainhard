"""Configure Sphinx for the trainhard library."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import trainhard

project = "trainhard"
copyright = "2026, Guillaume Lemaitre"
author = "Guillaume Lemaitre"
release = trainhard.__version__
version = ".".join(release.split(".")[:2])

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "numpydoc",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinx_gallery.gen_gallery",
    "matplotlib.sphinxext.plot_directive",
]

autosummary_generate = True
numpydoc_show_class_members = False
autodoc_typehints = "signature"

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

html_theme = "pydata_sphinx_theme"
html_title = "trainhard"
html_baseurl = "https://glemaitre.github.io/trainhard/"
html_theme_options = {
    "sidebar_includehidden": True,
    "show_nav_level": 1,
    "navigation_depth": 3,
    "collapse_navigation": False,
}

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
    "pandas": ("https://pandas.pydata.org/pandas-docs/stable/", None),
}

sphinx_gallery_conf = {
    "doc_module": "trainhard",
    "examples_dirs": ["../examples"],
    "gallery_dirs": ["auto_examples"],
    "filename_pattern": r"plot_",
    "backreferences_dir": "reference/generated",
}


def _hide_empty_section_navigation(app, _pagename, _templatename, context, _doctree):
    """Remove section navigation when the current section has no links."""
    if "sidebar-nav-bs.html" not in context.get("sidebars", []):
        return

    options = app.builder.theme_options
    includehidden = options["sidebar_includehidden"]
    suppress = context["suppress_sidebar_toctree"](includehidden=includehidden)
    if not suppress:
        navigation = context["generate_toctree_html"](
            "sidebar",
            show_nav_level=options["show_nav_level"],
            maxdepth=options["navigation_depth"],
            collapse=options["collapse_navigation"],
            includehidden=includehidden,
            titles_only=True,
        )
        suppress = navigation.find("a") is None

    if suppress:
        context["sidebars"] = [
            item for item in context["sidebars"] if item != "sidebar-nav-bs.html"
        ]


def setup(app):
    app.connect("html-page-context", _hide_empty_section_navigation, priority=900)
