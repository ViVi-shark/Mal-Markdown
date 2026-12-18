# CommonMark official examples

Source: user-provided archive of https://github.com/commonmark/commonmark-spec
(commit `8a5f7646e9f67c3004f023d262b3e6b596afc2ed`, `spec.txt` metadata version 0.31.2, date 2024-01-28).

The JSON file is the unmodified output of the repository's official extraction command:

```sh
python test/spec_tests.py --spec spec.txt --dump-tests > spec-0.31.2.json
```

All 655 examples are retained, including original numbering, source line ranges,
sections, Markdown input, and expected HTML. Only the test-side block projection
is added by Mal Markdown. The official examples are derived from the CommonMark
specification, Copyright (C) 2014–16 John MacFarlane, CC BY-SA 4.0
(https://creativecommons.org/licenses/by-sa/4.0/). See accompanying LICENSE.
The test fixtures are not included in the installed runtime package.
