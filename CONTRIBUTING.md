# Contributing

Thanks for contributing to `QuantAdvisorResearch`.

Documentation follows the [QuantStrategyLab documentation style guide](https://github.com/QuantStrategyLab/.github/blob/main/docs/STYLE_GUIDE.md).

## Ground Rules

- Prefer small pull requests with one clear purpose.
- Keep refactors separate from behavior, contract, workflow, or documentation changes.
- Keep broker execution, live allocation decisions and private credentials outside this research publisher.
- Add or update tests, examples, docs, or reproducible evidence when changing behavior or public contracts.
- Validate changes that touch automation, credentials, cloud resources, or broker/exchange-facing behavior with tests, dry-run, or read-only evidence before they reach production; do not rely on a worked example alone.

## Documentation Standards

- Keep `README.md` as the entry point for project purpose, boundary, repository layout, quick start, and links to deeper docs.
- Put long-form runbooks, artifact contracts, evidence notes, and architecture details under `docs/` when they outgrow the README.
- Document inputs, outputs, required permissions, risk controls, and validation commands for workflows or scripts that touch external systems.
- Write documentation in English and link each guide from the [documentation index](docs/README.md).

## Branching and Pull Requests

- Create a topic branch for each change.
- Open a pull request with a concise summary, scope boundary, and concrete validation notes.
- Wait for CI to pass before merging.
- Do not include generated artifacts, private data, credentials, account identifiers, or local environment files unless the repository explicitly documents them as public examples.

## Local Verification

Run the lightweight whitespace check for every change and the repository test command when code, contracts, workflows, or examples change:

```bash
git diff --check
python -m pip install -e '.[test]'
python -m pytest -q
```

For documentation-only changes, check Markdown links and headings before opening the pull request.
