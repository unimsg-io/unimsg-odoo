from odoo.tests import BaseCase, tagged

from odoo.addons.unimsg.tools.text_formatting import format_markup_to_html


@tagged("unimsg", "post_install", "-at_install")
class TestTextFormatting(BaseCase):
    def test_format_markup_to_html(self):
        link = (
            '<a href="%s" target="_blank" rel="noreferrer noopener">%s</a>'
        )
        url1 = "https://example.com?access_token=abc123_def456"
        url2 = "https://example.com?token=abc_123"
        cases = [
            ("*bold*", "<p><b>bold</b></p>"),
            ("~strikethrough~", "<p><s>strikethrough</s></p>"),
            ("```monospace```", "<p><code>monospace</code></p>"),
            (
                "Here is _some text_ in italics",
                "<p>Here is <i>some text</i> in italics</p>",
            ),
            (f"Visit {url1}", f"<p>Visit {link % (url1, url1)}</p>"),
            (
                f"This is _italic_ and visit {url2}",
                f"<p>This is <i>italic</i> and visit {link % (url2, url2)}</p>",
            ),
            (
                "Both _first_ and _second_ are italic",
                "<p>Both <i>first</i> and <i>second</i> are italic</p>",
            ),
            (
                "_italic_text_with_underscores_",
                "<p>_italic_text_with_underscores_</p>",
            ),
            (
                "*Bold* and _italic_ with url_param=value",
                "<p><b>Bold</b> and <i>italic</i> with url_param=value</p>",
            ),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                self.assertEqual(format_markup_to_html(body), expected)

    def test_empty_body(self):
        self.assertEqual(format_markup_to_html(False), "")
        self.assertEqual(format_markup_to_html(None), "")
