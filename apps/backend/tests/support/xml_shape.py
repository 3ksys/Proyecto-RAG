"""Format-agnostic XML shape measurement for attack-corpus tests.

Shared by the PPTX and XLSX corpora (``ingesta-pptx``, ``xlsx-forma-nombres``):
a test measures the name shape of the part it built with raw ``pyexpat``,
independent of the parser under test, before trusting the fixture.
"""

from __future__ import annotations

import io
import zipfile

__all__ = ["measure_xml_names", "read_part"]


def read_part(raw: bytes, name: str) -> bytes:
    """The decompressed bytes of member ``name`` of package ``raw``."""
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        return zf.read(name)


def measure_xml_names(xml: bytes) -> dict[str, int]:
    """Name-shape statistics of ONE XML part, measured with raw ``pyexpat``
    (independent of the parser under test), so a test can prove a fixture
    has the shape it claims before trusting it.

    Keys: ``max_uri_chars`` (longest namespace URI declared),
    ``ns_declarations``, ``distinct_prefixes``, ``distinct_uris``,
    ``distinct_names`` (expanded
    element + attribute names), ``max_name_chars`` (longest expanded name,
    ``{uri}local`` form), ``attributes`` (element attributes, declarations
    excluded), ``elements`` and ``max_tag_bytes`` (longest start tag, UTF-8).
    """
    from xml.parsers import expat

    stats = {
        "max_uri_chars": 0,
        "ns_declarations": 0,
        "elements": 0,
        "attributes": 0,
        "max_name_chars": 0,
    }
    names: set[str] = set()
    prefixes: set[str] = set()
    uris: set[str] = set()

    def expanded(name: str) -> str:
        return "{" + name if "}" in name else name

    def on_ns(prefix: str | None, uri: str | None) -> None:
        stats["ns_declarations"] += 1
        stats["max_uri_chars"] = max(stats["max_uri_chars"], len(uri or ""))
        prefixes.add(prefix or "")
        uris.add(uri or "")

    def on_start(tag: str, attrs: list[str]) -> None:
        stats["elements"] += 1
        stats["attributes"] += len(attrs) // 2
        for name in [tag, *attrs[0::2]]:
            full = expanded(name)
            names.add(full)
            stats["max_name_chars"] = max(stats["max_name_chars"], len(full))

    parser = expat.ParserCreate(None, "}")
    parser.ordered_attributes = True
    parser.StartNamespaceDeclHandler = on_ns
    parser.StartElementHandler = on_start
    parser.Parse(xml, True)

    max_tag = 0
    for token in xml.split(b"<")[1:]:
        if token[:1] not in (b"/", b"!", b"?"):
            # A start tag ends at its first ">" outside quotes; the fixtures
            # here never put ">" inside an attribute value.
            max_tag = max(max_tag, token.find(b">") + 2)
    stats["distinct_names"] = len(names)
    stats["distinct_prefixes"] = len(prefixes)
    stats["distinct_uris"] = len(uris)
    stats["max_tag_bytes"] = max_tag
    return stats
