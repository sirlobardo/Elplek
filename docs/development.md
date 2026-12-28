# Development

## Tests

```powershell
python -m pip install -e ".[test]"
python -m pytest -q
```

GitHub Actions runs the suite on Python 3.10 and 3.14 for every push.

## Comparisons with Elplek

`python-port/reference-cases/` holds the diagrams, Elplek's reports and exported files,
and the comparators `compare_*.py`. `pyplek check` runs them all, several at a time;
`-k text` picks some by name. Most of them also run as tests.

A new comparison follows the same steps:

1. Write the diagram with the port (`write_sld`), so that every parameter is known.
2. Write down the port's values before reading Elplek's.
3. Open the diagram in Elplek 0.995, run the calculation and keep its report or file.
4. Compare within the digits Elplek shows, and check that undoing the rule under test
   makes the comparison fail.
5. Record the result under its heading in `SOURCE_MAP.md` and, if it changes the summary,
   in `VALIDATION.md`.

## Conventions

- numpy is the only runtime dependency.
- Lines are at most 100 characters.
- The documentation is in English.
- Elplek's behaviour is followed even where it looks odd; where the port deliberately
  differs, `SOURCE_MAP.md` says why.

## This site

```powershell
python -m pip install -e ".[docs]"
mkdocs serve
```

`mkdocs build --strict` checks the links and the generated reference.

Each push to `python-port` puts the site at <https://sirlobardo.github.io/Elplek/>.

## Installers

`packaging/build.py` packs the window and the command line with PyInstaller, checks that the
packed programs calculate as this Python does and stay open, and makes the installer of the system
where it runs. For Windows it also needs [Inno Setup](https://jrsoftware.org/isinfo.php):

```powershell
python -m pip install ".[gui]" pyinstaller pillow
python packaging/build.py            # in dist; --folder stops before the installer
```

`packaging/freebsd.sh` makes the package for the FreeBSD where it runs, as root, and tries it.

The *Installers* workflow does this for Windows, macOS, Linux and FreeBSD, and builds the wheel and
tries it on OpenBSD, when `packaging` or `pyproject.toml` changes. It installs each result, tries
it, removes it and keeps the files with the run.

The tag of a version, as `v0.3.0`, does the same and then **publishes a release** with all files and
with the text of `packaging/release_notes.py`, which is that version's part of `CHANGELOG.md`. If one
system fails nothing is published, but for macOS on Intel, for which GitHub does not always have a
machine: the release then comes without that installer and says so. *Re-run failed jobs* on the
page of the run adds it later.
