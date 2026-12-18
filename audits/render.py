"""Compare HTML fragments, full pages and streamed output for each input grammar."""
import re
import warnings

from mal_markdown import HtmlRenderer, UnsupportedNodeWarning, parse_ast, render_html
from tests.conformance.test_gfm import CASES as GFM
from tests.conformance.test_stage2_blocks import CASES as COMMONMARK


def main() -> None:
    for spec, cases in (("commonmark", COMMONMARK), ("gfm", GFM), ("gfm-on-github", GFM)):
        renderer = HtmlRenderer(spec=spec, unsupported="error")
        mapped = HtmlRenderer(spec=spec, unsupported="error", line_numbers=True)
        pretty = HtmlRenderer(spec=spec, unsupported="error", line_numbers=True, pretty=True)
        for case in cases:
            source = case["markdown"]
            document = parse_ast(source, spec=spec)
            with_lines = parse_ast(source, spec=spec, line_numbers=True)
            with warnings.catch_warnings(record=True) as notices:
                warnings.simplefilter("always", UnsupportedNodeWarning)
                body = render_html(document, spec=spec, full_document=False)
                assert not notices
            page = renderer.render(document, full_document=True, title="Test")
            assert page.endswith("<article>" + body + "</article></body></html>")
            assert "".join(renderer.iter_html(with_lines, full_document=False)) == body
            assert "".join(renderer.iter_html(with_lines, full_document=True, title="Test")) == page
            marked = mapped.render(with_lines, full_document=True, title="Test")
            assert re.sub(r' data-source-line="[1-9]\d*"', '', marked) == page
            formatted = pretty.render(with_lines, full_document=True, title="Test")
            assert formatted == "".join(pretty.iter_html(with_lines, full_document=True,
                                                        title="Test"))
        print(f"{spec}: {len(cases)} examples passed")


if __name__ == "__main__":
    main()
