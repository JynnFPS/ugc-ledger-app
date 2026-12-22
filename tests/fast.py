# Every check in deeptest.py, in 5 parts at once. Run: python3 tests/fast.py
# A part is a run of whole screens (each starts with its own new_page). Plain values and helpers from earlier parts come along.
import ast, pathlib, re, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent; PARTS = 5
src = (HERE / "deeptest.py").read_text(); tree = ast.parse(src)
fn = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "main"); wth = next(n for n in fn.body if isinstance(n, ast.AsyncWith)); body = wth.body
opens = lambda n: isinstance(n, ast.Assign) and "new_page(" in ast.unparse(n.value)
start = next(i for i, n in enumerate(body) if opens(n)); screens = []
for n in body[start:-1]:
    if opens(n) or not screens: screens.append([])
    screens[-1].append(n)
has_await = lambda n: any(isinstance(x, (ast.Await, ast.AsyncFor, ast.AsyncWith)) for x in ast.walk(n))
shared = lambda n: isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or isinstance(n, ast.Assign) and not has_await(n)
size = [sum(ast.unparse(n).count("await ") for n in s) for s in screens]; total = sum(size); parts = [[] for _ in range(PARTS)]; seen = 0
for s, z in zip(screens, size): parts[min(PARTS - 1, seen * PARTS // total)].append(s); seen += z
def program(k):
    early = [n for p in parts[:k] for s in p for n in s if shared(n)]; keep = [ast.parse(f"try:\n    pass\nexcept Exception: pass").body[0] for _ in early]
    for t, n in zip(keep, early): t.body = [n]
    wth.body = body[:start] + keep + [n for s in parts[k] for n in s] + [body[-1]]; return ast.unparse(tree)
with tempfile.TemporaryDirectory() as d:
    runs = []
    for k in range(PARTS):
        f = pathlib.Path(d) / f"part{k}.py"; f.write_text(program(k).replace("__file__", repr(str(HERE / "deeptest.py")))); runs.append(subprocess.Popen([sys.executable, str(f)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
    out = [r.communicate()[0] for r in runs]
ok = sum(int(m[1]) for o in out for m in re.finditer(r"^(\d+)/(\d+) passed", o, re.M)); al = sum(int(m[2]) for o in out for m in re.finditer(r"^(\d+)/(\d+) passed", o, re.M))
for o, r in zip(out, runs):
    for l in o.splitlines():
        if l.startswith("FAILED"): print(l[:600])
    if not re.search(r"^\d+/\d+ passed", o, re.M): print("A PART STOPPED:\n" + o[-900:])
print(f"{ok}/{al} passed"); sys.exit(ok != al or any(not re.search(r"^\d+/\d+ passed", o, re.M) for o in out))
