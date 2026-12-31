"""Доверенная точка входа без импорта модулей из текущего каталога."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if len(sys.argv) > 1 and sys.argv[1] == '--gui':
    del sys.argv[1]
    from sciencestudio.ui.app import main
elif len(sys.argv) > 1 and sys.argv[1] == '--legacy-gui':
    del sys.argv[1]
    from sciencestudio.gui import main
else:
    from sciencestudio.__main__ import main
raise SystemExit(main())
