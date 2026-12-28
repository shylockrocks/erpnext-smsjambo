import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "fake_frappe"))  # the stand-in "frappe"
sys.path.insert(0, str(HERE.parent))  # the app itself
