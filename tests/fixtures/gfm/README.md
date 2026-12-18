# GitHub Flavored Markdown examples

`spec-0.29-gfm.json` contains 677 examples from the [published GFM spec](https://github.github.com/gfm/)
by GitHub and contributors, based on CommonMark by John MacFarlane.
The [source snapshot](https://github.com/github/cmark-gfm/blob/0.29.0.gfm.13/test/spec.txt)
has Git blob ID `d42f3369ec269414f5285e1270fcf1fc488b1c07`.

We extracted the examples into JSON and converted visible tab markers to tabs.
After comparing with the published page, we used the page's examples for
324, 398, 426, 434–436, 473–475, 477, 491, 493, 544, 549, 629, 633–635 and 648–650.
The source layout is otherwise retained, including meaningful whitespace.
See `../../conformance/test_gfm.py` for separate checks of combined extensions.
The fixture and its adaptations are licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
