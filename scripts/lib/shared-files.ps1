# Shared files (S1, docs/plans/2026-10-24-plugin-split.md): files that more than one plugin or skill
# needs at run time. An installed plugin cannot read files above its own folder, so each user gets
# a byte-identical copy. Source is the single place to edit; Copy is generated.
#   scripts/sync-shared-files.ps1  writes every Copy from its Source
#   scripts/check-skills.ps1       fails when a Copy differs from its Source or is missing
# Paths are relative to the repo root. Dot-sourced; defines $AmSharedFiles.
# Order: run scripts/sync-design-tokens.ps1 first (it updates the mod's template.html), then this.
$AmSharedFiles = @(
    # am-model-viewer skill: build-viewer.mjs builds the page from these. The mod is the source; its own
    # tests (skills/am-model-viewer/tests) test the source copy.
    @{ Source = 'mods/am-model-viewer/viewer/build.mjs';       Copy = 'skills/am-model-viewer/viewer/build.mjs' },
    @{ Source = 'mods/am-model-viewer/viewer/template.html';   Copy = 'skills/am-model-viewer/viewer/template.html' },
    @{ Source = 'mods/am-model-viewer/viewer/viewer-core.mjs'; Copy = 'skills/am-model-viewer/viewer/viewer-core.mjs' },
    @{ Source = 'mods/am-model-viewer/viewer/demo.json';       Copy = 'skills/am-model-viewer/viewer/demo.json' },
    # Publishing a page as a claude.ai artifact (docs/publishing-artifacts.md). Each skill that publishes gets its own copy,
    # because an installed skill cannot read files above its own folder. Add one line here for each such skill.
    @{ Source = 'docs/publishing-artifacts.md';                Copy = 'skills/am-markup-intake/references/publishing-artifacts.md' }
    # JSON helper for Windows PowerShell 5.1 (no 2 MB limit, arrays stay arrays). The scripts/lib file is the source.
    @{ Source = 'scripts/lib/am-json.ps1'; Copy = 'skills/am-schedule-view/scripts/lib/am-json.ps1' }
)
