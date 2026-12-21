Installation
============

From the repository (standalone wheel)::

   pip install ./trainhard

The pixi workspace already installs the library editable
(``trainhard = { path = "trainhard", editable = true }`` in the root
``pixi.toml``).

Runtime dependencies
--------------------

* ``fitparse``
* ``numpy``
* ``pandas``

There is no FastAPI, SQLAlchemy, or httpx requirement. Optional extras
``trainhard[test]`` and ``trainhard[doc]`` cover pytest and Sphinx.

Build the docs
--------------

From the repository root::

   pixi run docs

Output: ``trainhard/doc/_build/html``.
