"""Root node and document-wide reference definitions."""
from dataclasses import dataclass, field
from typing import ClassVar

from .base import (
    BlockNode, Node, children_tuple, require_optional_string, require_string,
)
from .front_matter import VfmYamlFrontMatter, GitHubYamlFrontMatter
from .gfm_on_github import FootnoteDefinition


@dataclass(frozen=True, slots=True)
class LinkDefinition(Node):
    """The original label and the decoded destination and optional title."""

    type: ClassVar[str] = 'link_definition'
    label: str
    destination: str
    title: str | None = None

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        require_string(self.label, 'label')
        if not self.label.strip(' \t\r\n'):
            raise ValueError('label must not be empty')
        require_string(self.destination, 'destination')
        require_optional_string(self.title, 'title')


@dataclass(frozen=True, slots=True)
class Document(Node):
    type: ClassVar[str] = 'root'
    contents: tuple[BlockNode, ...] = ()
    front_matter: GitHubYamlFrontMatter | VfmYamlFrontMatter | None = field(
        default=None, kw_only=True)
    footnotes: tuple[FootnoteDefinition, ...] = field(default=(), kw_only=True)
    link_definitions: tuple[LinkDefinition, ...] = field(default=(), kw_only=True)

    def __post_init__(self) -> None:
        Node.__post_init__(self)
        if self.front_matter is not None and not isinstance(
                self.front_matter, (GitHubYamlFrontMatter, VfmYamlFrontMatter)):
            raise TypeError('front_matter must be a GitHubYamlFrontMatter, '
                            'VfmYamlFrontMatter or None')
        object.__setattr__(self, 'contents', children_tuple(self.contents, BlockNode))
        object.__setattr__(self, 'footnotes', children_tuple(self.footnotes, FootnoteDefinition))
        object.__setattr__(self, 'link_definitions',
                           children_tuple(self.link_definitions, LinkDefinition))
