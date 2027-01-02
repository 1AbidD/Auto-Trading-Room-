"""Builds latih_qwen35.ipynb from the bot's own prompt code, soal.py and the cells below.
Run from agent_desk:  .venv/Scripts/python ../../riset/fase9_cara_melatih_ai/latihan/buat_notebook.py"""
import base64, gzip, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; DESK = HERE.parents[2] / "hfm_trading_bot/agent_desk"; EXAM = HERE.parent / "ujian"
sys.path[:0] = [str(DESK), str(HERE), str(EXAM)]
import numpy as np
import soal

def exam():
    """The same 72 rules and 32 chart pairs as ujian_ai.py, as ready prompts."""
    src = (EXAM / "ujian_ai.py").read_text(encoding="utf-8"); ns = {"np": np}
    exec(src[src.index("def questions"):src.index("t0 = time.time()")], ns)
    sch = {"type": "object", "required": ["rationale", "action"], "properties": {"rationale": soal.RULE["properties"]["rationale"], "action": {"type": "string", "enum": ["BUY", "SELL", "HOLD"]}}}
    rules = [(k, soal.messages("You are the trader on a research desk. Follow the rule exactly.", q, sch), t) for k, q, t in ns["questions"]()]
    import cermin
    from desk import agents, practice, store
    got, pairs = [], []
    def rec(system, prompt, schema, tier="quick"): got.append(soal.messages(system, prompt, soal.TRADE)); return {"action": "HOLD"}
    for r in cermin.moments(store.Store(str(DESK / "runtime/practice")).meeting_scores()[282:], 4):
        i = cermin.index(r); c = float(cermin.frames["M5"]["close"].iloc[i]); two = [practice._snapshot(f, i) for f in (cermin.frames, cermin.mirror(cermin.frames, c))]
        for pid in agents.FOREX_LEGENDS:
            for s in two: cermin.vote(rec, s, pid)
            pairs.append((pid, got[-2], got[-1]))
    return {"aturan": rules, "cermin": pairs}

def split(text):
    """Cells are separated by lines '#%% code' or '#%% md'."""
    for kind, body in re.findall(r"^#%% (code|md)\n(.*?)(?=^#%% |\Z)", text, re.S | re.M): yield kind, body.strip("\n")

pack = base64.b64encode(gzip.compress(json.dumps(exam()).encode(), 9, mtime=0)).decode()
files = {"desk/__init__.py": "# sel ini menulis bagian kode HFM Desk\n", "desk/config.py": "from pathlib import Path\nROOT = Path('.')\n",
         **{f"desk/{n}.py": (DESK / f"desk/{n}.py").read_text(encoding="utf-8") for n in ("llm", "agents", "market")},
         "soal.py": (HERE / "soal.py").read_text(encoding="utf-8"), "ujian.b64": pack}
cells = []
for kind, body in split((HERE / "sel.py").read_text(encoding="utf-8")):
    if body == "BERKAS":
        cells += [("code", f"%%writefile {n}\n{t}") for n, t in files.items()]
    else: cells.append((kind, body))
nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"accelerator": "GPU", "colab": {"gpuType": "A100", "machine_shape": "hm", "provenance": []}, "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
      "cells": [{"cell_type": "code", "id": f"sel{i:02d}", "metadata": {}, "execution_count": None, "outputs": [], "source": b.splitlines(True)} if k == "code"
                else {"cell_type": "markdown", "id": f"sel{i:02d}", "metadata": {}, "source": b.splitlines(True)} for i, (k, b) in enumerate(cells)]}
out = HERE / "latih_qwen35.ipynb"; out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print(out.name, f"{out.stat().st_size / 1024:.0f} KB,", len(cells), "sel")
