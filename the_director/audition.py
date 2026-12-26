import json
import tkinter as tk
import subprocess

from tkinter import filedialog
from pathlib import Path
from datetime import datetime

from the_director.makeup import compare_faces
from the_director.llm import ask_director


def explain_report(report):
    prompt = f"""
    Analyze this facial geometry assessment:

    {json.dumps(report, indent=2)}

    Explain:
    1. Which detected facial features are preserved well?
    2. Which features have the largest deviations?
    3. Which areas should the artist inspect?
    4. What corrections might be appropriate?

    Use only the provided measurements.
    Scores are geometric deviations, not likeness percentages.
    Do not invent visual observations.
    Missing detections require manual review.
    Do not recommend unnecessary corrections.
    Keep your response concise.
    """

    return ask_director(prompt)


def main():
    root = tk.Tk()
    root.withdraw()

    source = filedialog.askopenfilename(
        title="Select original photograph"
    )

    stencil = filedialog.askopenfilename(
        title="Select corresponding stencil"
    ) if source else ""

    root.destroy()

    if not source or not stencil:
        print("Cancelled.")
        return

    output = Path("outputs") / datetime.now().strftime(
        "audition-%Y%m%d-%H%M%S-%f"
    )

    print("\nThe Makeup Department is analyzing...")

    try:
        report = compare_faces(source, stencil, output)
    except subprocess.CalledProcessError as error:
        print(error.stderr)
        return

    print("The Director is reviewing the assessment...")

    try:
        assessment = explain_report(report)
    except Exception as error:
        print(f"AI assessment failed: {error}")
        print(f"Geometry report still saved to: {output}")
        return

    print("\nTHE DIRECTOR'S ASSESSMENT\n")
    print(assessment)

    (output / "assessment.txt").write_text(
        assessment,
        encoding="utf-8"
    )

    print(f"\nReports saved to: {output.resolve()}")


if __name__ == "__main__":
    main()
