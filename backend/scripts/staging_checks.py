"""Staging only: confirm staging-specific settings without printing any secret."""
import os
v = os.environ.get("JWT_SECRET", "")
print("[STAGINGCHECK] JWT_SECRET length", len(v), "is_unrendered_template", v.startswith("$" + "{{"), "password_gate_set", bool(os.environ.get("PREVIEW_PASSWORD")), flush=True)
