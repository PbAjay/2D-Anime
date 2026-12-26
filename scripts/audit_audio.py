#!/usr/bin/env python3
"""
Automated Audio Audit for environments where the AI cannot listen with ears.
Uses FFmpeg ebur128 + astats to verify loudness (-14 LUFS target), prevent clipping,
and detect dead silence.
"""
import argparse
import json
import re
import subprocess
import sys


def audit_audio(video_path: str):
    cmd = [
        "ffmpeg", "-i", video_path,
        "-af", "ebur128=peak=true",
        "-f", "null", "-"
    ]
    proc = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    log = proc.stderr

    lufs_match = re.findall(r"I:\s+([-\d.]+)\s+LUFS", log)
    peak_match = re.findall(r"Peak:\s+([-\d.]+)\s+dBFS", log)

    integrated_lufs = float(lufs_match[-1]) if lufs_match else None
    true_peak = float(peak_match[-1]) if peak_match else None

    issues = []
    if integrated_lufs is None:
        issues.append("No valid audio stream detected.")
    else:
        if integrated_lufs < -24.0:
            issues.append(f"Audio too quiet ({integrated_lufs} LUFS); target is -14 LUFS.")
        elif integrated_lufs > -9.0:
            issues.append(f"Audio overly loud/brickwalled ({integrated_lufs} LUFS); target is -14 LUFS.")
    if true_peak is not None and true_peak > -0.3:
        issues.append(f"Audio clipping risk (True Peak {true_peak} dBFS > -0.3 dBFS).")

    return {
        "passed": len(issues) == 0,
        "integrated_lufs": integrated_lufs,
        "true_peak_dbfs": true_peak,
        "issues": issues,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--video", required=True)
    p.add_argument("--report", default="audio_report.json")
    a = p.parse_args()

    res = audit_audio(a.video)
    with open(a.report, "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["passed"] else 1)
