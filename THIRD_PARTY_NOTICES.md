# Sources and attribution

Credit Jan Petreczko for the Codex implementation and supplied starter.
Credit BenAI for the [Token Saving Mods Pack](https://benai.notion.site/Token-Saving-Mods-Pack-4111124570fe81728d6cc04294a399aa) and accompanying explanations.
Adapt those ideas to Codex: bounded reads, effort advice, worker routing, cache visibility, handoffs, smaller previews, controls, and usage reporting.
Preserve Codex-specific Research Router behavior from the supplied starter.
Treat Claude hooks, Claude models, cache lifetimes, and advertised savings as reference context; verify Codex behavior independently.

Retain Daniel (San) Ávila’s `davila7/claude-code-templates` Model Router credit and [bundled MIT notice](UPSTREAM_MODEL_ROUTER_LICENSE.txt).
Apply that notice to the identified Model Router material; avoid asserting a whole-pack license from this notice.
Find the reference pack’s broader redistribution terms unresolved in the inspected source.
Preserve that factual limitation alongside the rebuild’s attribution.
Keep the privately preserved Claude reference archive outside this source distribution.

Install Pillow and pypdf from PyPI into the private runtime.
Retain their licenses and distribution metadata with those packages.
Install tomli where Python before 3.11 requires it.
Exclude account credentials, development conversations, and machine-specific test logs from distributions.
