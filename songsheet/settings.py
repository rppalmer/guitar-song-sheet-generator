"""Your own settings, read from a .env file in the project folder.

Each line is NAME=value. Blank lines and lines starting with # are skipped. A value may be
wrapped in quotes. A setting already set in the shell wins over the file, so you can change
one for a single run. Anything not set falls back to the default below.

See .env.example for the list.
"""

import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT / ".env"

DEFAULT_OUTPUT_FOLDER = PROJECT / "output"
DEFAULT_LARGEST = 12.0
DEFAULT_SMALLEST = 8.0
LOWEST_SIZE = 7.0  # below this the text is too small to read on a music stand
SIZE_STEP = 0.5


def read_env_file(path):
    """The NAME=value pairs in a .env file, or nothing if there is no file."""
    values = {}
    if not path.exists():
        return values
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name.strip()] = value
    return values


def get(name, env_file=None):
    """A setting's value: the shell first, then the .env file. None if neither sets it."""
    if os.environ.get(name):
        return os.environ[name]
    return read_env_file(env_file or ENV_FILE).get(name) or None


def output_folder(env_file=None):
    value = get("SONGSHEET_OUTPUT_FOLDER", env_file)
    return Path(value).expanduser() if value else DEFAULT_OUTPUT_FOLDER


def _size(name, default, env_file):
    value = get(name, env_file)
    if value is None:
        return default
    try:
        return float(value.removesuffix("pt"))
    except ValueError:
        raise SystemExit(f"{name} in .env should be a number, like 10.5. It is {value!r}.")


def font_sizes(smallest=None, env_file=None):
    """Text sizes to try, largest first, in half-point steps.
    The tool uses the first one at which the song fits on one page.
    smallest, if given (the --smallest option), overrides the .env setting."""
    largest = _size("SONGSHEET_LARGEST_FONT", DEFAULT_LARGEST, env_file)
    if smallest is None:
        smallest = _size("SONGSHEET_SMALLEST_FONT", DEFAULT_SMALLEST, env_file)
    if smallest < LOWEST_SIZE:
        raise SystemExit(f"The smallest text size can't go below {LOWEST_SIZE:g}pt. It is {smallest:g}pt.")
    if largest < smallest:
        raise SystemExit(f"The largest text size ({largest:g}pt) is below the smallest ({smallest:g}pt).")
    sizes, size = [], largest
    while size >= smallest - 1e-9:
        sizes.append(round(size, 2))
        size -= SIZE_STEP
    return sizes
