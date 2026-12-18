"""CommonMark raw HTML tag grammar restricted to one physical line."""

import re

TAG_NAME = r"[A-Za-z][A-Za-z0-9-]*"
ATTRIBUTE_NAME = r"[A-Za-z_:][A-Za-z0-9_.:-]*"
ATTRIBUTE_VALUE = r'''(?:[^ \t\r\n"'=<>`]+|'[^']*'|"[^"]*")'''
ATTRIBUTE = rf"[ \t]+{ATTRIBUTE_NAME}(?:[ \t]*=[ \t]*{ATTRIBUTE_VALUE})?"
OPEN_TAG = rf"<{TAG_NAME}(?:{ATTRIBUTE})*[ \t]*/?>"
CLOSE_TAG = rf"</{TAG_NAME}[ \t]*>"
COMPLETE_TAG_LINE = re.compile(rf"(?:{OPEN_TAG}|{CLOSE_TAG})[ \t]*")
