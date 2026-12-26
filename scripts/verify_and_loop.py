#!/usr/bin/env python3
"""
Before Again v3.0 — Fail-Closed 10-Gate Anti-Cartoon Critic & Loop Controller.
Key v3.0 Upgrades:
  1. FAIL-CLOSED if assets/reference_frames/ is empty (NEVER awards 1.0 without references!).
  2. Sobel Gradient Flatness Detector (flat_pixel_ratio): immediately catches flat 2D
     PIL/OpenCV/Flash cartoon renders with uniform solid fills.
  3. Laplacian Micro-Texture Frequency check.
  4. Multi-angle Hollywood cut counter.
  5. Side-by-side contact sheet generation for visual review.
"""
import argparse
import json
import sys
from pathlib import Path
import cv2
import numpy as np


def find_ref_images(ref_dir: str):
    p = Path(ref_dir)
    if not p.exists():
        return []
    imgs = sorted(list(p.glob("ref_*.png")) + list(p.glob("ref_*.jpg")) + list(p.glob("ref_*.jpeg")))
    return imgs


def build_contact_sheet(rendered_frames, ref_paths, out_path):
    tiles = []
    target_w, target_h = 480, 201
    for i, r_frame in enumerate(rendered_frames[:6]):
        r_resized = cv2.resize(r_frame, (target_w, target_h))
        cv2.putText(r_resized, f"RENDER #{i+1}", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2)
        if ref_paths:
            ref_img = cv2.imread(str(ref_paths[i % len(ref_paths)]))
            if ref_img is not None:
                ref_resized = cv2.resize(ref_img, (target_w, target_h))
                cv2.putText(ref_resized, "REF (Before Again)", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
                tiles.append(np.hstack([r_resized, ref_resized]))
                continue
        tiles.append(r_resized)
    if tiles:
        cv2.imwrite(out_path, np.vstack(tiles))


def analyze_video(video_path: str, sample_count: int = 18):
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    duration = total / max(1.0, fps)

    if total <= 0:
        raise RuntimeError(f"Cannot read frames from {video_path}")

    indices = np.linspace(0, max(0, total - 1), min(sample_count, total), dtype=int)
    frames, lums, contrasts, blooms, tex_energies, flat_ratios, shot_diffs = [], [], [], [], [], [], []
    hist_accum = np.zeros((3, 64), dtype=np.float64)
    prev_gray = None

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ret, frame = cap.read()
        if not ret:
            continue
        frames.append(frame)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        grad_mag = np.sqrt(gx**2 + gy**2)

        lums.append(float(gray.mean()))
        contrasts.append(float(gray.std()))
        blooms.append(float(np.mean(gray > 215)))
        tex_energies.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        flat_ratios.append(float(np.mean(grad_mag < 3.0)))

        if prev_gray is not None:
            shot_diffs.append(float(np.mean(cv2.absdiff(gray, prev_gray))))
        prev_gray = gray

        for c in range(3):
            hist = cv2.calcHist([frame], [c], None, [64], [0, 256]).flatten()
            hist /= (hist.sum() + 1e-6)
            hist_accum[c] += hist

    cap.release()
    hist_accum /= max(1, len(frames))
    detected_cuts = int(sum(1 for d in shot_diffs if d > 28.0))

    return frames, {
        "width": w,
        "height": h,
        "aspect_ratio": round(w / max(1, h), 2),
        "fps": round(fps, 2),
        "duration_sec": round(duration, 2),
        "mean_luminance": round(float(np.mean(lums)), 2),
        "contrast_std": round(float(np.mean(contrasts)), 2),
        "highlight_bloom_ratio": round(float(np.mean(blooms)), 4),
        "texture_frequency_laplacian": round(float(np.mean(tex_energies)), 2),
        "flat_pixel_ratio": round(float(np.mean(flat_ratios)), 4),
        "detected_cinematic_cuts": detected_cuts,
        "color_hist": hist_accum.tolist(),
    }


def evaluate(stats: dict, ref_paths: list, expected_duration: float):
    issues = []
    score = 1.0

    # GATE 0 (FAIL-CLOSED): Reference frames MUST exist!
    if not ref_paths:
        issues.append(
            "[GATE 0 - FAIL CLOSED] No reference frames found in assets/reference_frames/. "
            "Cannot verify match against 'Before Again' trailer. Extract reference frames first!"
        )
        score -= 0.40

    # GATE 1: Cinemascope 2.39:1
    if abs(stats["aspect_ratio"] - 2.39) > 0.15:
        issues.append(f"[GATE 1] Aspect ratio {stats['aspect_ratio']}:1 != 2.39:1 Cinemascope.")
        score -= 0.10

    # GATE 2: 24 FPS Theatrical Cadence
    if abs(stats["fps"] - 24.0) > 1.5:
        issues.append(f"[GATE 2] FPS is {stats['fps']}; expected 24.0 FPS.")
        score -= 0.08

    # GATE 3: Duration Accuracy
    if expected_duration > 0 and abs(stats["duration_sec"] - expected_duration) > 1.5:
        issues.append(f"[GATE 3] Duration {stats['duration_sec']}s != requested {expected_duration}s.")
        score -= 0.10

    # GATE 4: Contrast Dynamic Range
    if stats["contrast_std"] < 38.0:
        issues.append("[GATE 4] Low contrast / washed-out lighting. Boost key/rim lighting & shadow depth.")
        score -= 0.15

    # GATE 5: Anti-2D-Cartoon Flatness Gate (Sobel Gradient Entropy)
    if stats["flat_pixel_ratio"] > 0.55:
        issues.append(
            f"[GATE 5 - FLAT CARTOON DETECTED] {stats['flat_pixel_ratio']*100:.1f}% of pixels have near-zero shading gradient. "
            "Flat 2D vector/PIL fills or untextured boxes detected. Switch to Cycles PBR + bump + volumetric fog!"
        )
        score -= 0.25

    # GATE 6: Micro-Texture Frequency
    if stats["texture_frequency_laplacian"] < 95.0:
        issues.append(f"[GATE 6] Micro-texture frequency ({stats['texture_frequency_laplacian']}) too low. Add PBR asphalt bump & rain.")
        score -= 0.15

    # GATE 7: Optical Bloom / Specular Peaks
    if stats["highlight_bloom_ratio"] < 0.012:
        issues.append("[GATE 7] Missing highlight bloom / anamorphic specular peaks.")
        score -= 0.12

    # GATE 8: Hollywood Multi-Angle Editing
    if stats["detected_cinematic_cuts"] < 3:
        issues.append(f"[GATE 8] Only {stats['detected_cinematic_cuts']} cinematic cuts detected (need >= 3).")
        score -= 0.12

    # GATE 9: Reference Color Histogram Correlation
    corr = None
    if ref_paths:
        ref_hist = np.zeros((3, 64), dtype=np.float64)
        valid = 0
        for p in ref_paths[:24]:
            im = cv2.imread(str(p))
            if im is None:
                continue
            valid += 1
            for c in range(3):
                h = cv2.calcHist([im], [c], None, [64], [0, 256]).flatten()
                h /= (h.sum() + 1e-6)
                ref_hist[c] += h
        if valid > 0:
            ref_hist /= valid
            rend_hist = np.array(stats["color_hist"])
            corr = float(np.mean([
                cv2.compareHist(ref_hist[c].astype(np.float32), rend_hist[c].astype(np.float32), cv2.HISTCMP_CORREL)
                for c in range(3)
            ]))
            if corr < 0.65:
                issues.append(f"[GATE 9] Color correlation ({corr:.2f}) < 0.65 vs Before Again trailer.")
                score -= 0.15

    score = round(max(0.0, score), 3)
    passed = score >= 0.88 and len(issues) == 0
    return {
        "passed": passed,
        "overall_match_score": score,
        "reference_frames_checked": len(ref_paths),
        "color_correlation": round(corr, 3) if corr is not None else "FAILED_MISSING_REFERENCES",
        "metrics": {k: v for k, v in stats.items() if k != "color_hist"},
        "issues_to_fix": issues,
        "next_action": "APPROVED_FOR_DELIVERY" if passed else "REWRITE_CODE_AND_RERENDER",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rendered", required=True)
    p.add_argument("--ref_dir", default="assets/reference_frames")
    p.add_argument("--contact_sheet", default="critic_contact_sheet.png")
    p.add_argument("--report", default="verification_report.json")
    p.add_argument("--expected_duration", type=float, default=15.0)
    a = p.parse_args()

    ref_paths = find_ref_images(a.ref_dir)
    frames, stats = analyze_video(a.rendered)
    build_contact_sheet(frames, ref_paths, a.contact_sheet)
    report = evaluate(stats, ref_paths, a.expected_duration)

    with open(a.report, "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["passed"] else 1)
