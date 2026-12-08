# Contributing to while25

Thanks for helping. Bug reports, examples, docs fixes and code are all welcome.

## Before you start

- **Found a bug?** Open an issue with the bug form. A few lines of code that show it help most.
- **Want a feature?** Open an issue first so we can agree on the shape before you write code.
- **Found a security problem?** Do not open an issue. See [SECURITY.md](SECURITY.md).
- **Have a question?** Ask in [Discord](https://discord.gg/S3KhztGQy) or read the
  [documentation](https://www.while25.com/docs).

## Set up

```bash
git clone https://github.com/Aayush2504/while25-sdk.git
cd while25-sdk
python -m venv .venv && source .venv/bin/activate
pip install -e . -r requirements-dev.txt
pytest -q
```

Python 3.11 or newer. The package has no runtime dependencies; keep it that way.

## Making a change

1. Fork the repo and make a branch.
2. Add or update a test in `tests/` for what you changed.
3. Run `pytest -q` and make sure it passes.
4. Open a pull request and fill in the template.

Keep each pull request to one change. Public functions need type hints and a docstring.
If you change how something behaves, update the docs page that describes it.

## How changes land

This repo is published from our main source tree. When we accept your pull request we
apply it there, and it shows up here in the next sync with you credited as co-author.
The pull request is closed at that point rather than merged.

## Code of conduct

By taking part you agree to follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## License

By contributing you agree that your work is licensed under the [Apache License 2.0](LICENSE),
the same license as the project.
