# -*- coding: utf-8 -*-
"""背景抠除 v2：RGB 欧氏距离 + 多阈值对比"""
import sys
import os
import numpy as np
from PIL import Image, ImageFilter
from collections import deque

sys.stdout.reconfigure(encoding='utf-8')


def border_pixels(rgb, band):
    h, w = rgb.shape[:2]
    return np.concatenate([
        rgb[:band, :, :].reshape(-1, 3),
        rgb[-band:, :, :].reshape(-1, 3),
        rgb[:, :band, :].reshape(-1, 3),
        rgb[:, -band:, :].reshape(-1, 3),
    ], axis=0)


def kmeans(data, k=5, iters=10, seed=0):
    rng = np.random.default_rng(seed)
    n = data.shape[0]
    centers = data[rng.choice(n, size=min(k, n), replace=False)].copy()
    for _ in range(iters):
        d = ((data[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(len(centers)):
            m = lab == j
            if m.any():
                centers[j] = data[m].mean(0)
    return centers


def flood(candidate, seeds, connectivity=4):
    h, w = candidate.shape
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    ys, xs = np.where(seeds & candidate)
    for y, x in zip(ys, xs):
        if not visited[y, x]:
            visited[y, x] = True
            q.append((y, x))
    nb = ((1, 0), (-1, 0), (0, 1), (0, -1)) if connectivity == 4 else (
        (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
    while q:
        y, x = q.popleft()
        for dy, dx in nb:
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and candidate[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))
    return visited


def cut(src, dst, tol, band=10, feather=3, bg=(128, 128, 128), k=5, show=False):
    im = Image.open(src).convert('RGB')
    rgb = np.asarray(im, dtype=np.float32)
    H, W = rgb.shape[:2]

    seeds_rgb = border_pixels(rgb, band)
    centers = kmeans(seeds_rgb, k=k)

    d = np.stack([((rgb - c) ** 2).sum(-1) for c in centers], axis=0).min(0)
    candidate = d < (tol * tol)

    seed_mask = np.zeros((H, W), dtype=bool)
    seed_mask[:band, :] = True
    seed_mask[-band:, :] = True
    seed_mask[:, :band] = True
    seed_mask[:, -band:] = True

    bgmask = flood(candidate, seed_mask)

    mask_img = Image.fromarray((bgmask * 255).astype(np.uint8), 'L')
    if feather > 0:
        mask_img = mask_img.filter(ImageFilter.GaussianBlur(feather))
    m = np.asarray(mask_img, dtype=np.float32)[..., None] / 255.0

    out = rgb * (1 - m) + np.array(bg, dtype=np.float32) * m
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(dst)
    return float(bgmask.mean()) * 100


if __name__ == '__main__':
    src_dir = r'D:\deepseek文件区\manju\assets\characters'
    out_dir = r'D:\deepseek文件区\manju\assets\characters_gray\_sweep'
    os.makedirs(out_dir, exist_ok=True)

    name = '林越.png'
    src = os.path.join(src_dir, name)

    # 先看背景种子颜色分布
    im = Image.open(src).convert('RGB')
    rgb = np.asarray(im, dtype=np.float32)
    s = border_pixels(rgb, 10)
    print('背景种子像素数:', len(s))
    print('  均值 RGB:', s.mean(0).round(1))
    print('  标准差  :', s.std(0).round(1))
    print('  min/max :', s.min(0).round(0), s.max(0).round(0))
    print()

    print('阈值扫描（%）：')
    for tol in (8, 12, 16, 20, 25, 30, 40, 55):
        dst = os.path.join(out_dir, '林越_tol%02d.png' % tol)
        pct = cut(src, dst, tol=tol, band=10, feather=3)
        print('  tol=%-3d  背景占比 %5.1f%%' % (tol, pct))
    print()
    print('输出:', out_dir)
