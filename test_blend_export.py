"""Saving the book as a Blender file (blend_export.py): the parts that need no Blender."""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import blender_bridge as bb  # noqa: E402

STAND_INS = ('bpy', 'bmesh', 'book_scene')
before = {n: sys.modules.pop(n, None) for n in STAND_INS}
sys.modules.update(bpy=MagicMock(), bmesh=MagicMock())
import blend_export as be  # noqa: E402
for n in STAND_INS:                        # leave nothing behind for test_scene_mock.py's own stand-in
    sys.modules.pop(n, None)
    if before[n] is not None:
        sys.modules[n] = before[n]


def test_stored_shapes_follow_the_movement_within_the_tolerance():
    frames = list(range(60))
    shapes = [np.array([np.cos(f / 59 * np.pi), np.sin(f / 59 * np.pi), 0.0]) for f in frames]
    kept = be.thin(frames, shapes)
    assert kept[0] == 0 and kept[-1] == 59
    got = np.array([[np.interp(f, kept, [shapes[k][c] for k in kept]) for c in range(3)] for f in frames])
    assert np.abs(got - np.array(shapes)).max() <= be.TOLERANCE + 1e-12
    straight = [np.array([f * 0.1, 0.0, 0.0]) for f in frames]
    assert be.thin(frames, straight) == [0, 59]               # a straight move needs only its ends


def test_a_rest_is_stored_once_and_each_shape_hands_over_to_the_next():
    assert be.breakpoints([0, 0, 0, 1, 2, 2, 2]) == [0, 2, 3, 4, 6]
    points = [(0, 0), (2, 0), (3, 1), (4, 2), (6, 2)]
    values = be.shape_values(points)
    for f, want in points:
        at = {s: np.interp(f, sorted(v), [v[x] for x in sorted(v)]) for s, v in values.items()}
        assert at == {s: float(s == want) for s in values}


def test_the_design_file_keeps_only_the_owners_opening():
    opening = {'kind': 'open', 'start': 48, 'duration': 90, 'smoothness': 0.4}
    v = dict(fps=60, cam={'move': 'push', 'lens': 35}, hand=True, recorded_clips=[{}], start_closed=True,
             clip_list=[opening, {'kind': 'turn', 'start': 198, 'duration': 126}])
    d = bb.opening_only(v)
    assert d['clip_list'] == [dict(opening, start=30)]
    assert d['hand'] is False and d['recorded_clips'] == [] and d['cam'] == {'move': 'none', 'lens': 35}
    assert len(v['clip_list']) == 2 and opening['start'] == 48          # the owner's settings are untouched
    plain = bb.opening_only(dict(v, clip_list=None, open_seconds=0, start_closed=False))
    assert plain['start_closed'] and plain['clip_list'][0]['duration'] == 90


def test_a_blend_job_runs_the_blender_file_script_and_it_ships():
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / 'job.json'
        for engine in ('journal', None):
            job.write_text(json.dumps({'book': {'engine': engine}, 'blend_path': 'x.blend'}), encoding='utf-8')
            assert bb.scene_script(job) == bb.BLEND_SCRIPT
        job.write_text(json.dumps({'book': {'engine': 'journal'}}), encoding='utf-8')
        assert bb.scene_script(job) == bb.JOURNAL_SCRIPT
    assert bb.BLEND_SCRIPT.exists()
