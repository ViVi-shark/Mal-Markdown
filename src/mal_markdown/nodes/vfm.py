"""Queries on semantic nodes used by VFM figure parsing and rendering."""
from .base import InlineNode
from .inline import HtmlInline, Image


def _comment(node: InlineNode) -> bool:
    return (isinstance(node, HtmlInline) and node.text.startswith('<!--')
            and node.text.endswith('-->'))


def lone_image_index(contents: tuple[InlineNode, ...]) -> int | None:
    """A single direct image, optionally adjacent to HTML comments.

    Text (even a space) and reference images prevent VFM figure conversion.
    Raw HTML safety affects emission, not recognition.
    """
    found = None
    for index, node in enumerate(contents):
        if _comment(node):
            continue
        if not isinstance(node, Image) or node.reference or found is not None:
            return None
        found = index
    return found
