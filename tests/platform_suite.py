"""CLI and OS integration tests, selected from the full unittest suite."""


def load_tests(loader, tests, pattern):
    # Keep this module outside the test_*.py discovery pattern to avoid double runs.
    return loader.loadTestsFromNames([
        'tests.unit.test_source.SourceReaderTests',
        'tests.integration.test_cli',
        'tests.integration.test_highlight.HighlightCliTests',
        'tests.integration.test_highlight_edits.RangeCliTests',
        'tests.integration.test_api_cli_contract.EmbeddedCliTests',
        'tests.integration.test_code_quality.ResourceTests',
        'tests.integration.test_code_quality.TypeContractTests.test_typed_package_marker',
        'tests.integration.test_robustness.AtomicOutputTests',
        'tests.integration.test_streaming.StreamingTests.test_cli_streams_without_dumps',
        'tests.integration.test_streaming.StreamingTests.test_cli_partial_serialization_preserves_existing_file',
        'tests.integration.test_json_encoder.JsonEncoderTests.test_cli_deep_output',
        'tests.integration.test_specs.SpecTests.test_cli_and_streaming',
        'tests.integration.test_locations.LineTests.test_cli_and_apis',
        'tests.integration.test_front_matter.FrontMatterTests.test_html_and_cli',
        'tests.integration.test_vfm_phase2.VfmPhase2Tests.test_errors_and_cli_atomicity',
        'tests.integration.test_vfm_phase2.VfmPhase2Tests.test_cli_options_and_validation',
        'tests.integration.test_gfm_on_github.GitHubTests.test_api_cli_and_json',
        'tests.integration.test_render.RenderCliTests',
        'tests.integration.test_render_options.RenderOptionsCliTests',
        'tests.integration.test_render_gfm.GitHubRendering.test_cli_profiles',
    ])
