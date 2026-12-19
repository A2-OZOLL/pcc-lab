# Contributing

Thanks for looking. This is a small project and it wants to stay small enough to
read.

## Before you start

- Run the tests: `python -m pytest`.
- Run the linter: `python -m ruff check src tests`.
- Install the package in editable mode: `pip install -e .[dev]`.

Both commands must pass before a pull request is worth reviewing. CI runs them
on Python 3.10 through 3.14.

## What makes a good change

- A test that fails before your change and passes after it.
- No new dependencies. The package uses the standard library only, and that is a
  feature: the verifier and the checker should be auditable.
- If you change the certificate format, bump `CERTIFICATE_VERSION` and update
  `docs/certificates.md`.
- If you change what is trusted, update `docs/trusted-base.md`. A change that
  makes the trusted base bigger needs an explicit note in the pull request.

## What is out of scope

- Claiming more than the certificate proves. The README's "What it does not
  prove" section is a contract, not marketing.
- Adding a feature that makes the checker depend on the verifier. The point of
  the checker is that it does not.

## Good first issues

The issue tracker has a `good first issue` label. Each one names the file to
touch, the behaviour to produce, and the test that should exist afterwards.

## Licence

By contributing you agree that your contribution is licensed under the MIT
licence, and your commit keeps your name on it.
