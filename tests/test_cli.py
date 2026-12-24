import json
from vericross.cli import main


def test_prove_exit_code(capsys):
    assert main(["prove", "--json"]) == 0
    props = json.loads(capsys.readouterr().out)["properties"]
    assert [p["pid"] for p in props] == ["P1a", "P1b", "P1c", "P2a", "P2b", "P3a", "P3b", "P4a", "P4b", "P5a", "P5b", "P5c"]
    assert all(p["ok"] for p in props)


def test_simulate_json(capsys):
    assert main(["simulate", "--samples", "200000", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4


def test_envelope_command(tmp_path):
    import json, subprocess, sys
    out = tmp_path / "env.png"
    r = subprocess.run([sys.executable, "-m", "vericross", "envelope", "--out", str(out), "--json"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert out.exists() and len(d["networks"]) == 4
    caps = [n["recommended"]["crossings_per_hour"] for n in d["networks"]]
    assert caps[0] >= caps[1] >= caps[2] >= caps[3]          # mang tot hon -> giu cho ngan hon -> cong suat cao hon
