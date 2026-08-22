"""Compatibility shim — prefer `trainhard.interfaces.http.app`."""

from trainhard.interfaces.http.app import app, create_app, serve

__all__ = ["app", "create_app", "serve"]
