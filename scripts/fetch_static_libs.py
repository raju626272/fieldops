#!/usr/bin/env python
"""Fetches pinned third-party front-end libraries into src/static/lib (committed to Git for offline builds).
Source-map comments are stripped so WhiteNoise's manifest does not look for missing .map files."""
import re
import urllib.request
from pathlib import Path

LIBS = {
    "bootstrap.min.css": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css",
    "bootstrap.bundle.min.js": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js",
    "htmx.min.js": "https://cdn.jsdelivr.net/npm/htmx.org@2.0.4/dist/htmx.min.js",
    "anime.min.js": "https://cdn.jsdelivr.net/npm/animejs@3.2.2/lib/anime.min.js",
    "zxing.min.js": "https://cdn.jsdelivr.net/npm/@zxing/library@0.21.3/umd/index.min.js",  # M12 camera scanner
    "swagger-ui/swagger-ui.css": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.18.2/swagger-ui.css",
    "swagger-ui/swagger-ui-bundle.js": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.18.2/swagger-ui-bundle.js",
    "swagger-ui/swagger-ui-standalone-preset.js": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.18.2/swagger-ui-standalone-preset.js",
    "swagger-ui/favicon-32x32.png": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.18.2/favicon-32x32.png",
    "redoc/redoc.standalone.js": "https://cdn.jsdelivr.net/npm/redoc@2.2.0/bundles/redoc.standalone.js",
}
out = Path(__file__).resolve().parent.parent / "src" / "static" / "lib"
out.mkdir(parents=True, exist_ok=True)
for name, url in LIBS.items():
    dest = out / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = urllib.request.urlopen(url, timeout=60).read()
    if dest.suffix in {".js", ".css"}:
        text = raw.decode("utf-8")
        text = re.sub(r"/\*#\s*sourceMappingURL=[^*]*\*/|//#\s*sourceMappingURL=\S+", "", text)
        dest.write_text(text, encoding="utf-8")
        print(f"{name}: {len(text):,} chars")
    else:
        dest.write_bytes(raw)
        print(f"{name}: {len(raw):,} bytes")
(out / "VERSIONS.txt").write_text(
    "bootstrap 5.3.3 (MIT), htmx 2.0.4 (BSD-2), @zxing/library 0.21.3 (Apache-2.0), "
    "animejs 3.2.2 (MIT), swagger-ui-dist 5.18.2 (Apache-2.0), redoc 2.2.0 (MIT). "
    "Re-create with scripts/fetch_static_libs.py\n",
    encoding="utf-8",
)
