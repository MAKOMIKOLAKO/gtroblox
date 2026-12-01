"""License-filtered Commons reference retrieval. No Google/Street View scraping."""
from __future__ import annotations
import hashlib
import html
import logging
from pathlib import Path
import re
from .cache import HttpCache, AcquisitionError
from .schema import Reference

log = logging.getLogger(__name__)
COMMONS = "https://commons.wikimedia.org/w/api.php"


def plain(value):
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def allowed_license(value):
    value = value.lower().replace("-", " ")
    return ("cc by" in value or "cc0" in value or "public domain" in value) and not any(x in value for x in ("nc", "nd", "noncommercial"))


def identity_match(title, aliases):
    """Reject generic campus photos and wrong libraries returned by broad search."""
    def tokens(s):
        s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
        return set(re.findall(r"[a-z]{3,}", s.lower()))
    generic = {"file", "jpg", "jpeg", "png", "the", "and", "building", "library", "university", "institute", "technology", "georgia", "commons", "center"}
    title_words = tokens(title)
    for alias in aliases:
        significant = tokens(alias) - generic
        if significant and len(significant & title_words) >= min(2, len(significant)):
            return True
    return False


class ImageRetriever:
    def __init__(self, cache: HttpCache, directory: Path):
        self.cache, self.directory = cache, directory
        directory.mkdir(parents=True, exist_ok=True)

    def retrieve(self, feature, campus: str, limit=2) -> list[Reference]:
        queries = []
        tags = feature.tags
        filename = tags.get("wikimedia_commons", "")
        if filename.startswith("File:"):
            queries.append({"titles": filename})
        wikidata = tags.get("wikidata", "")
        if re.fullmatch(r"Q\d+", wikidata):
            try:
                entity = self.cache.json(f"https://www.wikidata.org/wiki/Special:EntityData/{wikidata}.json")
                claims = entity["entities"][wikidata].get("claims", {}).get("P18", [])
                for claim in claims[:2]:
                    image = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
                    if isinstance(image, str):
                        queries.append({"titles": "File:" + image})
            except (AcquisitionError, KeyError):
                log.warning("wikidata_image_unavailable", extra={"building_id": feature.id})
        aliases = list(dict.fromkeys(tags.get(k, "") for k in ("name", "loc_name", "short_name", "alt_name")))
        for alias in aliases:
            if len(alias) >= 5:
                queries.append({"generator": "search", "gsrsearch": alias + (" " + campus if len(alias.split()) < 3 else ""), "gsrnamespace": 6, "gsrlimit": 5})
        refs = []
        seen = set()
        for query in queries:
            if len(refs) >= limit:
                break
            try:
                data = self.cache.json(COMMONS, {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 960, **query})
                pages = list(data.get("query", {}).get("pages", {}).values())
                # Exterior photos take priority over photos of an unrelated interior/event.
                pages.sort(key=lambda p: (any(t in p.get("title", "").lower() for t in ("interior", "inside", "floor", "logo", "portrait")), p.get("index", 0)))
                for page in pages:
                    title = page.get("title", "")
                    if title in seen or any(t in title.lower() for t in ("interior", "inside", "floorplan", "logo", "portrait", "congressman", ".svg", ".tif", ".webm", ".pdf")):
                        continue
                    if "titles" not in query and not identity_match(title, aliases):
                        continue
                    info = page.get("imageinfo", [{}])[0]
                    meta = info.get("extmetadata", {})
                    get = lambda k: plain(meta.get(k, {}).get("value", ""))
                    license_name = get("LicenseShortName")
                    if not allowed_license(license_name):
                        continue
                    url = info.get("thumburl", info.get("url", ""))
                    if not url.startswith(("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")):
                        continue
                    payload = self.cache.get(url)
                    from PIL import Image
                    from io import BytesIO
                    image = Image.open(BytesIO(payload))
                    image.verify()
                    path = self.directory / (hashlib.sha256(title.encode()).hexdigest()[:16] + ".jpg")
                    image = Image.open(BytesIO(payload)).convert("RGB")
                    image.thumbnail((1280, 1280))
                    image.save(path, quality=90)
                    refs.append(Reference(title=title, page_url=info.get("descriptionurl", ""), image_url=url,
                                          license=license_name, license_url=get("LicenseUrl"), author=get("Artist"), local_path=str(path)))
                    seen.add(title)
                    if len(refs) >= limit:
                        break
            except (AcquisitionError, OSError, ValueError) as exc:
                log.warning("reference_unavailable", extra={"building_id": feature.id, "detail": str(exc)})
        return refs
