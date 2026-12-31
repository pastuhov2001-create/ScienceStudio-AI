# ScienceStudio AI (v0.2.1)

Early-stage open-source project. Current interface language: Russian. Contributions and reproducible bug reports are welcome.

ScienceStudio AI is a local, Russian-language desktop research workspace for macOS Apple Silicon. It helps organize research projects, draft sections, record references and manually link claims to supporting evidence. It stores data in a local SQLite database. It includes version history, backup and restoration, local file attachments, a PySide6 interface and a CLI.

The application currently does not implement AI inference, external scholarly search, automatic evidence verification or article export. No paid services are required for the implemented functionality.

## Run from source
Tested previously on macOS with Python 3.14, Qt/PySide6 6.11.3.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-gui.txt
./launch_gui.command
```
The CLI script assumes Homebrew Python 3.14; use `python3.14 -B launcher.py --help` instead when necessary.

## Tests
Run `.venv/bin/python -B -m unittest discover -s tests -v` (set `QT_QPA_PLATFORM=offscreen` for headless Qt checks). Qt tests need PySide6; a historical backup test is skipped when backups are excluded. The optional native Tkinter test requires explicit opt-in.

## License
Original project code is licensed under the [MIT License](LICENSE). Third-party components retain their own licenses (see [notices](THIRD_PARTY_LICENSES.md)). No dependency binaries, private research databases or personal data are distributed.
