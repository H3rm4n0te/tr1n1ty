"""Grader for task `csvq` (build a CSV query CLI from scratch): runs the 62-point automated checklist, scaled to 20."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def grade(w):
    try:
        subprocess.run([sys.executable, os.path.join(HERE, "hidden", "csvq_check.py"), w], capture_output=True, text=True, timeout=600)
        g = json.load(open(os.path.join(w, "grade.json")))
    except Exception as e:
        print(f"csvq: 0/20  (grader error: {e})")
        return {"task": "csvq", "points": 0, "max": 20}
    pts = round(g["auto_points"] * 20 / 62, 2)
    print(f"csvq: {pts}/20  (auto {g['auto_points']}/62, core {g['core_pass']}/14, stretch {g['stretch_pass']}/4)")
    return {"task": "csvq", "points": pts, "max": 20, "auto_points": g["auto_points"]}


if __name__ == "__main__":
    grade(sys.argv[1])
