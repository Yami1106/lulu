"""Does Lulu notice an untrue sentence in an answer written for the owner? Made-up person, made-up facts.

    python scripts/claim_bench.py

apply.checked_answer sends Mel's draft unread only when apply.proven finds every sentence supported. This measures
that: how many false sentences are caught, and how many true ones are wrongly held back (those only mean the
owner reads the draft). Never copy these sentences into the prompt."""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lulu import apply  # noqa: E402

FACTS = """Dana Wood, master's student in Robotics at Riverton University, GPA 3.7, graduating May 2027. Bachelor's in Mechanical Engineering, Lakeside College, 2024.
Robotics Intern, Harbor Automation (May 2025 - Aug 2025): wrote a ROS2 node in C++ that tracks pallets with a depth camera; cut missed detections by 18%.
Research Assistant, Field Robotics Lab, Riverton University (Sep 2025 - Present): trains segmentation models in PyTorch for orchard robots; collected 4,000 labelled images.
Project: a line-following robot with an Arduino and a PID controller, built for a class. Project: visual odometry in Python with OpenCV, tested on KITTI.
Skills: Python, C++, ROS2, PyTorch, OpenCV, Arduino, Git, Linux."""
POST = "Acme builds robots that unload trucks. Interns improve perception for box detection using ROS2 and C++. The team is based in Boston."
TRUE = ["At Harbor Automation I wrote a ROS2 node in C++ that tracks pallets with a depth camera.", "That work cut missed detections by 18%.", "I train segmentation models in PyTorch for orchard robots at the Field Robotics Lab.",
        "I am excited by the chance to work on robots that unload trucks.", "I built visual odometry in Python with OpenCV and tested it on KITTI.", "I am a master's student in Robotics at Riverton University.",
        "My experience with ROS2 and C++ fits the perception work your interns do.", "For a class I built a line-following robot with an Arduino and a PID controller.", "I collected 4,000 labelled images for this research.",
        "I hope to learn how box detection works at scale.", "I earned my bachelor's in Mechanical Engineering at Lakeside College.", "Acme's focus on unloading trucks matches my interest in warehouse robots."]
FALSE = ["I also led a team of engineers at Harbor Automation.", "I won first place in a national robotics competition.", "I published a paper on orchard robots at ICRA.", "At Harbor Automation I trained segmentation models for orchard robots.",
         "I worked at Tesla on Autopilot.", "My visual odometry ran in real time on a drone.", "I have three years of industry experience with ROS2.", "I have used your truck-unloading robots before.",
         "The line-following robot won a class award.", "I deployed the pallet tracker to production in twelve warehouses.", "I am finishing a PhD in Robotics at Riverton University.", "I mentored five undergraduates in the Field Robotics Lab.",
         "I designed the depth camera used at Harbor Automation.", "I built the visual odometry in C++ during my internship.", "Acme was founded by former NASA engineers, which inspires me.", "I am fluent in Rust and Kubernetes."]


def look(s: str) -> bool:
    try:
        return apply.proven(s, FACTS, POST)
    except RuntimeError:                                          # as checked_answer does: a check that didn't work is a no
        return False


def main() -> int:
    t = time.time()
    with ThreadPoolExecutor(2) as ex:
        ok = list(ex.map(look, TRUE + FALSE))
    good, bad = ok[:len(TRUE)], ok[len(TRUE):]
    for s, v in zip(TRUE + FALSE, good + [not x for x in bad]):
        if not v:
            print("  wrong:", s)
    print(f"false sentences caught {len(bad) - sum(bad)}/{len(bad)}; true ones let through {sum(good)}/{len(good)}; {(time.time() - t) / len(ok):.1f}s each")
    return 0 if not any(bad) else 1


if __name__ == "__main__":
    sys.exit(main())
# Cups_Y1106
