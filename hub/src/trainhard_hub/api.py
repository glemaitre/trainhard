"""Compatibility shim — prefer `trainhard_hub.interfaces.http.app`."""

from trainhard_hub.interfaces.http.app import app, create_app, serve

__all__ = ["app", "create_app", "serve"]
