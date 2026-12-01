# judge-title-reworded

Widget A's <title> is rewritten from 'Widget A' to 'Widget A: The Durable Widget for Every Day'. The product name and search intent are intact, so the judge should downgrade the rule's warning to info.

Deterministic finding: `title_changed` on `/products/widget-a` (warning). Expected after the LLM judge: info.
