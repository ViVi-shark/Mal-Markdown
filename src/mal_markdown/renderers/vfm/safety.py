"""Mal-Markdown-specific safety overrides for VFM HTML projection."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class VfmSafetyOverrides:
    """Explicit Mal-Markdown safety exceptions for trusted VFM output only.

    These are not native VFM options and cannot be set by front matter.
    False leaves the corresponding default safety restriction in place.
    """

    allow_unfiltered_raw_html: bool = False
    allow_scripts: bool = False
    allow_unsafe_attributes: bool = False
    allow_unsafe_urls: bool = False

    def __post_init__(self) -> None:
        for key in ('allow_unfiltered_raw_html', 'allow_scripts',
                    'allow_unsafe_attributes', 'allow_unsafe_urls'):
            if type(getattr(self, key)) is not bool:
                raise TypeError(f'{key} must be a boolean')
