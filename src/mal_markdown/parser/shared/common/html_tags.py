"""Recognize standalone HTML tags on a single Markdown line."""

import re

from ....shared.html_tags import CLOSE_TAG, OPEN_TAG

COMPLETE_TAG_LINE = re.compile(rf"(?:{OPEN_TAG}|{CLOSE_TAG})[ \t]*")
