"""Packs the hand clips of the 3D hands templates into one small file for MotionCraft (own_moves.npz).

    python own_hands_pack.py <templates folder> <output folder> [live: only the hands, not the clips]

Every clip keeps its hands, ring, covers and book as they are; moving pages and the strap are kept as a few
base shapes and their weights (never more than TOLERANCE page widths off, about 0.05 mm). Clips marked
`"use": false` are left out.
"""
import json
import os
import sys

import numpy as np

Q, TOLERANCE = 16000.0, 3e-4


def squeeze(x):
    """(mean, weights, shapes) so that mean + weights @ shapes is x within TOLERANCE."""
    x = x.reshape(len(x), -1).astype(np.float32) / Q
    mean = x.mean(0)
    if len(x) == 1:
        return mean, np.zeros((1, 0), np.float32), np.zeros((0, x.shape[1]), np.float32)
    u, s, v = np.linalg.svd(x - mean, full_matrices=False)
    r = next((r for r in range(1, len(s) + 1) if np.abs((u[:, :r] * s[:r]) @ v[:r] + mean - x).max() < TOLERANCE), len(s))
    return mean, u[:, :r] * s[:r], v[:r]


def smooth(p, tris):
    """A direction per point: the average of its triangles'."""
    f = np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]])
    n = np.stack([sum(np.bincount(tris[:, c], f[:, ax], len(p)) for c in range(3)) for ax in range(3)], 1)
    return (n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-20)).astype(np.float32)


def live(src, out):
    """The hands for the live view (own_live.npz), ready for the graphics card: one point per place and
    picture spot, triangles, directions, and what each flesh shape moves (points and directions)."""
    with np.load(os.path.join(src, 'hands.npz')) as h, np.load(os.path.join(out, 'extra.npz')) as x:
        meta = json.loads(h['meta'].tobytes())
        data = {'strap_corner': x['strap_corner'], 'strap_uv': x['strap_uv'],
                'ring_pos': h['ring_pos'].astype(np.float32), 'ring_tris': h['ring_tris'].astype(np.uint32)}
        data['ring_nrm'] = smooth(data['ring_pos'], h['ring_tris'].astype(np.int64))
        for s in 'RL':
            pos, corner, uv = (h[f'{s}_skin_{k}'] for k in ('pos', 'corner', 'uv'))
            tris = corner.reshape(-1, 3).astype(np.int64)
            key = np.c_[corner.astype(np.int64), np.round(uv * 16384).astype(np.int64)]
            _u, first, tri = np.unique(key, axis=0, return_index=True, return_inverse=True)
            of, uvs, tri = corner[first].astype(np.int64), uv[first].astype(np.float32), tri.ravel().reshape(-1, 3)
            nrm = smooth(pos, tris)
            e1, e2 = pos[of[tri[:, 1]]] - pos[of[tri[:, 0]]], pos[of[tri[:, 2]]] - pos[of[tri[:, 0]]]
            d1, d2 = uvs[tri[:, 1]] - uvs[tri[:, 0]], uvs[tri[:, 2]] - uvs[tri[:, 0]]
            det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
            t = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) * np.sign(det)[:, None]
            tan = np.stack([sum(np.bincount(tri[:, c], t[:, ax], len(of)) for c in range(3)) for ax in range(3)], 1)
            tan -= nrm[of] * (tan * nrm[of]).sum(1, keepdims=True)
            tan /= np.linalg.norm(tan, axis=1, keepdims=True) + 1e-20
            side = np.bincount(tri.ravel(), np.repeat(np.sign(det), 3), len(of))
            data.update({f'{s}_pos': pos.astype(np.float32), f'{s}_nrm': nrm, f'{s}_of': of.astype(np.uint32),
                         f'{s}_uv': uvs, f'{s}_tri': tri.astype(np.uint32), f'{s}_bi': h[f'{s}_skin_bi'][of].astype(np.uint8),
                         f'{s}_bw': h[f'{s}_skin_bw'][of].astype(np.float32),
                         f'{s}_tan': np.c_[tan, np.where(side < 0, -1.0, 1.0)].astype(np.float32)})
            shapes = [(f'{s}_shape_{i}', h[f'{s}_shape_{i}_idx'], h[f'{s}_shape_{i}_d']) for i in range(len(meta[s]['shapes']))]
            if s == 'L' and 'press_idx' in x:
                shapes.append(('L_press', x['press_idx'], x['press_d']))
            for name, idx, d in shapes:
                q = pos.astype(np.float32).copy()
                q[idx] += d
                dn = smooth(q, tris) - nrm
                full = np.zeros_like(q)
                full[idx] = d
                keep = np.where((np.abs(full).max(1) > 1e-5) | (np.abs(dn).max(1) > 1e-3))[0]
                data.update({name + '_idx': keep.astype(np.uint32), name + '_d': np.c_[full[keep], dn[keep]].astype(np.float32)})
            print(s, 'points', len(of), 'triangles', len(tri), 'moved by shapes', sum(len(data[n + '_idx']) for n, _i, _d in shapes))
    np.savez(os.path.join(out, 'own_live.npz'), **data)


def main(src, out):
    info = json.load(open(os.path.join(src, 'templates.json'), encoding='utf-8'))
    data, clips, seen = {}, {}, {}

    def put(key, a):                                # the same thing in several clips is stored once
        h = (a.shape, a.tobytes())
        if h not in seen:
            seen[h] = key
            data[key] = a
        return seen[h]
    for c in info['clips']:
        if c.get('use', True) is False:
            continue
        with np.load(os.path.join(src, c['file'])) as z:
            n, name, parts = int(c['frames']), c['id'], {}
            for k in ('R_skin_mats', 'L_skin_mats', 'ring', 'book', 'front', 'back'):
                parts[k] = put(f'{name}/{k}', z[k][..., :3, :].astype(np.float32))
            for k in ('R_shapes', 'L_shapes'):
                parts[k] = put(f'{name}/{k}', z[k].astype(np.float32))
            for k in [f'sheet_{i}' for i in range(1, 11)] + (['strap'] if 'strap' in z.files else []):
                same = seen.get(raw := (k, z[k].shape, z[k].tobytes()))
                if same is None:
                    m, w, v = squeeze(z[k])
                    same = seen[raw] = [put(f'{name}/{k}/{p}', a.astype(np.float32 if p == 'w' else np.float16 if p == 'v' else np.float32))
                                        for p, a in (('m', m), ('w', w), ('v', v))]
                parts[k] = same
            clips[name] = dict(frames=n, fps=int(c['fps']), what=c['what'], parts=parts)
    data['clips'] = np.frombuffer(json.dumps(clips).encode(), np.uint8)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, 'own_moves.npz')
    np.savez_compressed(path, **data)
    print(len(clips), 'clips', round(os.path.getsize(path) / 1e6, 1), 'MB')
    worst = 0.0
    with np.load(path) as d:
        for name in ('turn_08_to_10', 'open_page12_lock', 'back_04_to_02'):
            z = np.load(os.path.join(src, 'clips', name + '.npz'))
            for k, p in clips[name]['parts'].items():
                if isinstance(p, list):
                    m, w, v = (d[q] for q in p)
                    worst = max(worst, float(np.abs(m + w @ v.astype(np.float32) - z[k].reshape(len(z[k]), -1) / Q).max()))
    print('worst page or strap difference', round(worst, 5), 'page widths')
    live(src, out)


if __name__ == '__main__':
    (live if 'live' in sys.argv[3:] else main)(*sys.argv[1:3])
