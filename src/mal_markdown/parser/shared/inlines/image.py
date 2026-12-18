"""Construct links and images from a bracket's already parsed child nodes."""
from ....nodes import Image, InlineNode, Link
from .link import LinkTarget


def resource_node(
    image: bool, target: LinkTarget, children: tuple[InlineNode, ...], line: int | None,
) -> Link | Image:
    node_type = Image if image else Link
    return node_type(contents=children, destination=target.definition.destination,
                     title=target.definition.title, line=line)
