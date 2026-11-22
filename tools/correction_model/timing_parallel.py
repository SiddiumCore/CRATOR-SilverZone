"""Time the correction check as the run uses it: several worker processes side by side (the runner starts up to 12,
each with two threads sharing one onnxruntime session), every thread checking its own sheets: the window's cut
(page_crop) and correction_marks.marks with a prepared template part (made once per process); the JPEG decode is
done before and left out. The processes are pinned to a set of logical processors (P: 0-15, the P-cores with their
second threads; E: 16-27, the E-cores) or not pinned. Prints the median and p95 of every check, all threads pooled,
and per process. Usage: timing_parallel.py <model.onnx> <processes> <threads> <P|E|none> [sheets per thread]
[--module <scratch module, e.g. cm_draft>]. Run under HEAVY.lock. Everything it writes stays in the work folder."""
import multiprocessing as mp
import os
import statistics
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
CPUS = {"P": list(range(0, 16)), "E": list(range(16, 28)), "none": None}


def worker(args):
    model, cpus, threads, names, draft, barrier = args
    import cv2

    cv2.setNumThreads(1)
    import onnxruntime as ort
    import psutil

    import sheets as q

    import importlib

    cm = importlib.import_module(draft) if draft else importlib.import_module("src.generic.correction_marks")
    from src.generic import printed_check as pc

    if cpus:
        psutil.Process().cpu_affinity(cpus)
    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    o.inter_op_num_threads = 1
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.add_session_config_entry("session.intra_op.allow_spinning", "0")
    o.log_severity_level = 3
    cm._SESSION["session"] = ort.InferenceSession(str(q.WORK / model), o, providers=["CPUExecutionProvider"])
    prepared = cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS)
    work = []
    for n in names:
        b = q.batch_of(n)
        image = cv2.imread(str(q.BATCH_DIR[b] / n), cv2.IMREAD_COLOR)
        m = q.matrix(b, n)
        if image is not None and m is not None:
            work.append((image, m))
    # warm up
    for image, m in work[:3]:
        cm.marks(pc.page_crop(image, m, q.WINDOW), q.VALUE_RECTS, q.IGNORE_RECTS, None, prepared)
    times = [[] for _ in range(threads)]

    def run(k):
        for image, m in work[k::threads] * 3:  # each sheet three times (fewer scans held in memory)
            t0 = time.perf_counter()
            crop = pc.page_crop(image, m, q.WINDOW)
            cm.marks(crop, q.VALUE_RECTS, q.IGNORE_RECTS, None, prepared)
            times[k].append(1000 * (time.perf_counter() - t0))

    barrier.wait()
    ts = [threading.Thread(target=run, args=(k,)) for k in range(threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return [v for part in times for v in part]


def main():
    import sheets as q

    model, procs, threads, where = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    per = int(sys.argv[5]) if len(sys.argv) > 5 and not sys.argv[5].startswith("--") else 20
    draft = sys.argv[sys.argv.index("--module") + 1] if "--module" in sys.argv else ""
    names = sorted(q.split()["aligned"], key=lambda n: q.h01("wpq-time|" + n))[:procs * threads * per]
    ctx = mp.get_context("spawn")
    manager = ctx.Manager()
    barrier = manager.Barrier(procs)
    if where == "Pcore":  # one process on each physical P-core (logical 0, 2, 4, ...), its sibling left idle
        cpus = [[2 * i] for i in range(procs)]
    elif where == "Ecore":  # one process on each E-core
        cpus = [[16 + i] for i in range(procs)]
    else:
        cpus = [CPUS[where]] * procs
    jobs = [(model, cpus[i], threads, names[i::procs], draft, barrier) for i in range(procs)]
    with ctx.Pool(procs) as pool:
        results = pool.map(worker, jobs)
    allv = sorted(v for r in results for v in r)
    print(f"{draft or 'worktree'} {model} {procs} processes x {threads} threads on {where}: {len(allv)} checks; median "
          f"{statistics.median(allv):.1f} ms, p95 {allv[int(0.95 * len(allv))]:.1f} ms; per process medians "
          f"{', '.join(f'{statistics.median(r):.1f}' for r in results)}", flush=True)


if __name__ == "__main__":
    main()
