"""The production hotfix against production's current code, on Railway's own machines and Postgres 18 (HOTFIX_TEST=1, staging only).
Both run from sealed copies in scripts/hotfix_src with made-up notices, in scratch databases that are dropped afterwards. The staging
site, its data and the quarantine schema are not touched. Prints [HOTFIX] lines."""
import os, sys, subprocess, tarfile, time, shutil
P = lambda *a: print("[HOTFIX]", *a, flush=True)
def main():
    if os.environ.get("HOTFIX_TEST") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hotfix_src"); W = "/tmp/hf"; os.makedirs(W, exist_ok=True); t0 = time.time()
    u = os.environ["DATABASE_URL"].replace("postgres://", "postgresql://", 1).split("?")[0]; env = {**os.environ, "LT_ROOT": u.rsplit("/", 1)[0] + "/postgres", "PYTHONPATH": ""}
    for f, o in (("gen.py.txt", "gen.py"), ("load.py.txt", "run.py")): shutil.copy(os.path.join(here, f), os.path.join(W, o))
    for a in (("d1.csv", "75000", "1"), ("d2.csv", "76000", "1", "0.015", "0.015")): subprocess.run([sys.executable, "gen.py", *a], cwd=W, check=True)
    P("files made", {f: os.path.getsize(os.path.join(W, f)) for f in ("d1.csv", "d2.csv")}, f"{time.time() - t0:.0f}s", "cpus", os.cpu_count())
    for tag in os.environ.get("HOTFIX_TAGS", "old,new").split(","):
        with tarfile.open(os.path.join(here, tag + ".tgz")) as z: z.extractall(os.path.join(W, tag), filter="data")
        p = subprocess.Popen([sys.executable, "-u", "run.py", os.path.join(W, tag), tag], cwd=W, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); import threading; t = threading.Timer(1030, p.kill); t.start()
        for ln in p.stdout: P(ln.rstrip().replace(env["LT_ROOT"], "[db]")[:1500])
        t.cancel(); P(tag, "exit", p.wait())
    shutil.rmtree(W, ignore_errors=True); P(f"done in {time.time() - t0:.0f}s; scratch databases dropped")
if __name__ == "__main__": main()
