# Contributing to piravel-console

Read the Piravel constitution first:
https://github.com/Laozofficial/piravel/blob/main/docs/design.md

Rules that apply here specifically:

- This package never imports the framework. Commands that need the framework live in
  the framework and register through the `piravel.commands` entry point.
- Command names and option syntax match Laravel's Artisan. If Artisan has a flag for it,
  use the same flag.
- Public API is camelCase and methods take `this`.
- Every user-facing error message says what to do next.
- `pytest` passes before a pull request.
