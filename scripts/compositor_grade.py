#!/usr/bin/env python3
"""
Before Again v2.0 Optical Grading & Anamorphic Pass:
- Physically weighted dual-stage bloom (only true specular/emissive peaks > 0.85)
- Subtle horizontal anamorphic streaks (never fake solid bars)
- Teal-slate monsoon shadows + warm golden highlights split toning
- Edge chromatic aberration + subtle vignette + organic film grain
"""
import argparse
import cv2
import numpy as np


def apply_grade(frame: np.ndarray) -> np.ndarray:
    img = frame.astype(np.float32) / 255.0
    h, w, _ = img.shape

    lum = 0.2126 * img[:, :, 2] + 0.7152 * img[:, :, 1] + 0.0722 * img[:, :, 0]

    # 1. Soft Fog Glow (strict threshold so midtones stay crisp)
    bright = np.clip((lum - 0.84) / 0.16, 0.0, 1.0)[:, :, None] * img
    b1 = cv2.GaussianBlur(bright, (0, 0), sigmaX=10, sigmaY=10)
    b2 = cv2.GaussianBlur(bright, (0, 0), sigmaX=36, sigmaY=36)
    bloom = (0.38 * b1 + 0.28 * b2) * np.array([0.90, 0.96, 1.04], dtype=np.float32)

    # 2. Subtle Horizontal Anamorphic Streak (only on extreme > 0.93 peaks)
    peak = np.clip((lum - 0.93) / 0.07, 0.0, 1.0)[:, :, None] * img
    streak = cv2.GaussianBlur(peak, (0, 0), sigmaX=85, sigmaY=2)
    streak *= np.array([0.85, 0.92, 1.12], dtype=np.float32) * 0.42

    out = img + bloom + streak

    # 3. Split Toning (Deep Teal-Slate Shadows / Warm Amber Highlights)
    sh = np.clip(1.0 - lum * 1.45, 0.0, 1.0)[:, :, None]
    hi = np.clip((lum - 0.50) * 1.5, 0.0, 1.0)[:, :, None]
    out += sh * np.array([0.028, 0.012, -0.012], dtype=np.float32)
    out += hi * np.array([-0.010, 0.010, 0.026], dtype=np.float32)

    # 4. Subtle Vignette
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    vig = np.clip(1.0 - 0.20 * (dist ** 2), 0.72, 1.0)[:, :, None]
    out *= vig

    # 5. Subtle Edge Chromatic Aberration + Film Grain
    shift = max(1, int(w * 0.0012))
    b, g, r = cv2.split(np.clip(out, 0.0, 1.0))
    r = np.roll(r, shift, axis=1)
    b = np.roll(b, -shift, axis=1)
    out = cv2.merge([b, g, r])

    noise = np.random.normal(0, 0.009, out.shape).astype(np.float32)
    out = np.clip(out + noise, 0.0, 1.0)
    return (out * 255.0).astype(np.uint8)


def process_video(inp: str, outp: str):
    cap = cv2.VideoCapture(inp)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(outp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    n = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        writer.write(apply_grade(frame))
        n += 1
    cap.release()
    writer.release()
    print(f"Graded {n} frames -> {outp}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    process_video(a.input, a.output)
