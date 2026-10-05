#!/usr/bin/env python
"""Check registered routes."""
from backend.runtime_layer.api_server import app

print("Registered routes:")
for rule in app.url_map.iter_rules():
    if 'files' in str(rule):
        print(f"  {rule}")
