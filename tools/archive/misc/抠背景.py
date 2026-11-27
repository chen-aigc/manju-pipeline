# -*- coding: utf-8 -*-
"""
参考图背景抠除（纯 Pillow + numpy，零依赖）

思路：
  1. 从图像四边采样，得到背景主色集合
  2. 计算每个像素到最近背景色的距离（在 Lab 空间更准，这里用加权 RGB + 亮度）
  3. 从边缘做连通域泛洪，只保留"和边缘连通且颜色接近底色"的区域
  4. 边缘羽化 + 合成到纯灰背景
"""
import sys
import os
import numpy as np
from PIL import Image, ImageFilter

sys.stdout.reconfigure(encoding='utf-8')


def rgb_to_lab_like(a):
    """用一个廉价的类 Lab 变换（比纯 RGB 更贴近人眼）"""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # 线性化
    def lin(c):
        c = c / 255.0
        return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = lin(r), lin(g), lin(b)
    x = r * 0.4124 + g * 0.3576 + b * 0.1805
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = r * 0.0193 + g * 0.1192 + b * 0.9505
    # 简化：只取 Y（亮度）+ 归一化色度
    s = x + y + z + 1e-6
    return np.stack([y * 100, (x / s) * 100, (y / s) * 100], axis=-1)


def border_seeds(rgb, band=6):
    """取四边 band 像素宽的条带作为背景种子"""
    h, w = rgb.shape[:2]
    parts = [
        rgb[:band, :, :].reshape(-1, 3),
        rgb[-band:, :, :].reshape(-1, 3),
        rgb[:, :band, :].reshape(-1, 3),
        rgb[:, -band:, :].reshape(-1, 3),
    ]
    return np.concatenate(parts, axis=0)


def simple_kmeans(data, k=4, iters=8):
    """极简 kmeans，用于把背景种子聚成几类"""
    n = data.shape[0]
    if n < k:
        return data
    idx = np.linspace(0, n - 1, k).astype(int)
    centers = data[idx].copy()
    for _ in range(iters):
        d = ((data[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                centers[j] = data[m].mean(0)
    return centers


def flood_from_border(candidate, seed_mask):
    """
    candidate: bool HxW，颜色接近背景的像素
    seed_mask: bool HxW，边缘种子
    从种子出发做 4 邻域泛洪，得到与边缘连通的背景区域
    """
    from collections import deque
    h, w = candidate.shape
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    ys, xs = np.where(seed_mask & candidate)
    for y, x in zip(ys, xs):
        if not visited[y, x]:
            visited[y, x] = True
            q.append((y, x))
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and candidate[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))
    return visited


def process(src, dst, tol=18.0, band=8, feather=2, bg=(128, 128, 128), debug_prefix=None):
    im = Image.open(src).convert('RGB')
    W, H = im.size
    rgb = np.asarray(im, dtype=np.float32)
    lab = rgb_to_lab_like(rgb)

    # 1. 背景种子
    seeds_rgb = border_seeds(rgb, band)
    seeds_lab = border_seeds(lab, band)
    centers = simple_kmeans(seeds_lab, k=4)

    # 2. 每个像素到最近背景中心的距离
    d = np.stack([((lab - c) ** 2).sum(-1) for c in centers], axis=0).min(0)
    candidate = d < tol * tol

    # 3. 边缘种子掩码
    seed_mask = np.zeros((H, W), dtype=bool)
    seed_mask[:band, :] = True
    seed_mask[-band:, :] = True
    seed_mask[:, :band] = True
    seed_mask[:, -band:] = True

    # 4. 泛洪
    bgmask = flood_from_border(candidate, seed_mask)

    # 5. 羽化
    mask_img = Image.fromarray((bgmask * 255).astype(np.uint8), mode='L')
    if feather > 0:
        mask_img = mask_img.filter(ImageFilter.GaussianBlur(feather))
    m = np.asarray(mask_img, dtype=np.float32)[..., None] / 255.0

    # 6. 合成：背景处替换为灰色
    out = rgb * (1 - m) + np.array(bg, dtype=np.float32) * m
    out = np.clip(out, 0, 255).astype(np.uint8)
    Image.fromarray(out).save(dst)

    removed = float(bgmask.mean()) * 100
    print('  %-22s %dx%d  背景占比 %.1f%%  -> %s'
          % (os.path.basename(src), W, H, removed, os.path.basename(dst)))

    if debug_prefix:
        # 存一张掩码图方便排查
        Image.fromarray((bgmask * 255).astype(np.uint8)).save(debug_prefix + '_mask.png')

    return removed


if __name__ == '__main__':
    src_dir = r'D:\deepseek文件区\manju\assets\characters'
    out_dir = r'D:\deepseek文件区\manju\assets\characters_gray'
    os.makedirs(out_dir, exist_ok=True)

    # 只处理真正在用的三张定妆照
    targets = ['林越.png', '月白.png', '老者.png', '林越妻子.png']

    print('=' * 70)
    print('参考图背景抠除（纯灰底）')
    print('=' * 70)
    for name in targets:
        p = os.path.join(src_dir, name)
        if not os.path.exists(p):
            print('  跳过（不存在）:', name)
            continue
        out = os.path.join(out_dir, name.replace('.png', '_gray.png'))
        try:
            process(p, out, tol=20.0, band=8, feather=2)
        except Exception as ex:
            print('  失败 %s: %s' % (name, ex))
    print()
    print('输出目录:', out_dir)
