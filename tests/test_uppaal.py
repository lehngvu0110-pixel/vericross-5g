import subprocess, sys, xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_uppaal_models_are_generated_and_well_formed(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "uppaal" / "build_uppaal.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for name, design in (("vericross.xml", "0"), ("vericross_tight.xml", "0"), ("vericross_naive.xml", "1")):
        d = xml.dom.minidom.parse(str(ROOT / "uppaal" / name))
        assert len(d.getElementsByTagName("template")) == 6
        assert len(d.getElementsByTagName("query")) == 6
        decl = d.getElementsByTagName("declaration")[0].firstChild.data
        assert f"const int DESIGN = {design};" in decl
