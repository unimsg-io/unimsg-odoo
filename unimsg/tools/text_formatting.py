import re

from markupsafe import Markup

from odoo.tools import plaintext2html


def format_markup_to_html(body_html: str | None) -> Markup:
    """Convert chat markup to HTML.

    ``*bold*`` -> ``<b>``, ``_italic_`` -> ``<i>``, ``~strike~`` -> ``<s>`` and
    ```` ```monospace``` ```` -> ``<code>``. Italic only applies when surrounded by
    word boundaries so that URLs containing underscores are not broken.

    Args:
        body_html: plain text body, may be empty.

    Returns:
        The formatted HTML, empty when there is no body.
    """
    if not body_html:
        return Markup()
    text = str(plaintext2html(body_html))  # stringify for the regexes
    text = re.sub(r"\*(.*?)\*", r"<b>\1</b>", text)
    text = re.sub(r"\b_([^_\s][^_]*?[^_\s])_\b", r"<i>\1</i>", text)
    text = re.sub(r"~(.*?)~", r"<s>\1</s>", text)
    text = re.sub(r"```(.*?)```", r"<code>\1</code>", text)
    return Markup(text)
