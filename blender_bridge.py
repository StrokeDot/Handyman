"""Finds Blender and runs book_scene.py in the background. No Qt here, so it is testable."""
import glob
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import paths
import templates

SCENE_SCRIPT = paths.resource_dir() / 'book_scene.py'
JOURNAL_SCRIPT = paths.resource_dir() / 'journal_scene.py'
GLTF_SCRIPT = paths.resource_dir() / 'image_book_export.py'
BLEND_SCRIPT = paths.resource_dir() / 'blend_export.py'
HAND_BAKE_SCRIPT = paths.resource_dir() / 'hand_bake.py'
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

QUALITY = {'Draft (fastest)': 'draft', 'Final (recommended)': 'final', 'Photoreal (Cycles, slow)': 'cycles'}
BLEND = {'Ink on paper (blends in)': 'ink', 'Photo (keeps bright colours)': 'photo'}


def _version_key(path):
    nums = re.findall(r'\d+', str(path))
    return [int(n) for n in nums[-3:]] if nums else [0]


SEARCH = (r'C:\Program Files\Blender Foundation\Blender*\blender.exe',
          r'C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe',
          r'%LOCALAPPDATA%\Programs\Blender Foundation\Blender*\blender.exe',
          r'%ProgramFiles%\Blender Foundation\Blender*\blender.exe')


def version_from_path(path):
    """'5.3' from a path like .../Blender 5.3/blender.exe, or '' when the folder name has no version."""
    m = re.search(r'Blender[ _-]?(\d+\.\d+)', str(path or ''), re.I)
    return m.group(1) if m else ''


def find_blenders():
    """Every installed Blender as (version, path), newest first, each path once."""
    found, seen = [], set()
    for pattern in SEARCH:
        for p in glob.glob(os.path.expandvars(pattern)):
            key = os.path.normcase(os.path.abspath(p))
            if key not in seen:
                seen.add(key)
                found.append(p)
    found.sort(key=_version_key, reverse=True)
    return [(version_from_path(p) or '?', p) for p in found]


def fallback_blender(current):
    """The next installed Blender to try when `current` fails (the newest other one), or None."""
    if not current:
        return None
    cur = os.path.normcase(os.path.abspath(str(current)))
    others = [p for _v, p in find_blenders() if os.path.normcase(os.path.abspath(p)) != cur]
    older = [p for p in others if _version_key(p) < _version_key(current)]
    return (older or others or [None])[0]


def find_blender(saved=None):
    """The Blender to use: the one picked in Settings, else the most recent install, or None."""
    # CI and portable installs can point at Blender explicitly.
    env = os.environ.get('MOTIONCRAFT_BLENDER') or os.environ.get('HANDYMAN_BLENDER')
    if env and Path(env).is_file():
        return str(env)
    if saved and Path(saved).is_file():
        return str(saved)
    found = find_blenders()
    if found:
        return found[0][1]
    return shutil.which('blender')


def blender_version(path):
    try:
        out = subprocess.run([path, '-b', '--factory-startup', '--version'], capture_output=True,
                             text=True, timeout=60, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'Blender (\d+\.\d+(?:\.\d+)?)', out)
    return m.group(1) if m else None


def make_job(settings, book, images, out_dir, frames=None, width=None, height=None, quality=None,
             pages=None):
    """settings: plain dict of the UI choices (labels are translated here).
    book: a template from templates.py.
    pages: optional content sides (None | image path | {'kind':'text','text':...}); text is
           rasterised to a PNG and treated like an image, so the Blender scene is unchanged."""
    if pages is not None:
        import page_text
        images = page_text.sides_to_images(pages, str(Path(out_dir) / 'text'),
                                           float(book.get('page_aspect', 1.4)))
    scene_book = templates.for_scene(book)
    # Base paper is its own user-selectable texture. Page content is assigned per side only, so a
    # page carrying text or an illustration is never duplicated onto unassigned sides.
    scene_book['base_paper_image'] = scene_book.get('paper_image')
    return dict(
        images=[str(p) if p else None for p in images],
        out_dir=str(out_dir),
        width=int(width or settings['width']),
        height=int(height or settings['height']),
        fps=int(settings['fps']),
        start_hold=float(settings['start_hold']),
        turn_seconds=float(settings['turn_seconds']),
        pause=float(settings['pause']),
        end_hold=float(settings['end_hold']),
        curl=float(settings['curl']),
        cam=dict(settings['cam']),
        quality=quality or QUALITY[settings['quality']],
        blend=BLEND[settings['blend']],
        open_seconds=float(settings['open_seconds']) if settings['start_closed'] else 0.0,
        opening_style=str(settings.get('opening_style') or 'standard'),
        slide=bool(settings['start_closed']),
        open_at=float(settings.get('open_at', 0.04)),
        page_count=int(settings.get('page_count', 50)),
        turns=(int(settings['turns']) if settings.get('turns') is not None else None),
        smoothness=float(settings.get('smoothness', 1.0)),
        page_fits=list(settings.get('page_fits') or []),
        recorded_clips=list(settings.get('recorded_clips', [])),
        clip_list=list(settings['clip_list']) if settings.get('clip_list') else None,
        transform=dict(settings.get('transform') or {}),
        page_shape=str(settings.get('page_shape') or 'flat'),
        turn_style=str(settings.get('turn_style') or 'natural'),
        hand=bool(settings.get('hand')) and settings.get('opening_style') != 'cinematic',
        hand_left=bool(settings.get('hand_left', True)),
        hand_left_style='under' if settings.get('hand_left_style') == 'under' else 'on',
        hand_size=min(max(float(settings.get('hand_size') or 100) / 100.0, 0.4), 2.0),
        hand_skin=(scene_book.get('leather_image') if settings.get('hand_skin') == 'book-leather'
                   else settings.get('hand_skin') or None),
        hand_sleeve=settings.get('hand_sleeve') or None,
        book=scene_book,
        # A full-bleed page image (parchment included) must REPLACE the procedural paper: no inset,
        # no partial blend. The margin/strength only make sense for ink artwork printed onto paper.
        image_strength=0.92 if settings.get('blend') == 'Ink on paper (blends in)' else 1.0,
        margin=0.08 if settings.get('blend') == 'Ink on paper (blends in)' else 0.0,
        png_compression=15,
        frames=frames,
    )


def opening_only(settings):
    """The same settings with only the book's opening: no page turns, no hands. The opening is the
    owner's own (length, smoothness, page it opens at); a book that starts open gets a plain one."""
    fps = int(settings['fps'])
    clip = next((c for c in settings.get('clip_list') or [] if c.get('kind') == 'open'), None)
    clip = dict(clip or {'kind': 'open', 'smoothness': float(settings.get('smoothness', 1.0)),
                         'duration': round((float(settings.get('open_seconds') or 0) or 1.5) * fps)})
    clip['start'] = round(0.5 * fps)
    return dict(settings, clip_list=[clip], recorded_clips=[], hand=False, start_closed=True, end_hold=1.0,
                cam=dict(settings['cam'], move='none'))


def scene_script(job_path):
    """The Blender script for a job: the template decides which book engine draws it; a job with
    `blend_path` is saved as a Blender file instead."""
    try:
        job = json.loads(Path(job_path).read_text(encoding='utf-8'))
        engine = job['book'].get('engine')
        if job.get('blend_path'):
            return BLEND_SCRIPT
    except (OSError, ValueError, KeyError, AttributeError):
        engine = None
    return JOURNAL_SCRIPT if engine == 'journal' else SCENE_SCRIPT


def command(blender, job_path):
    return [blender, '-b', '--factory-startup', '-noaudio', '-P', str(scene_script(job_path)), '--',
            str(job_path)]


def command_gltf(blender, job_path):
    return [blender, '-b', '--factory-startup', '-noaudio', '-P', str(GLTF_SCRIPT), '--', str(job_path)]


def command_hand_bake(blender, job_path):
    """Blender works out the hands' movement for the live view (no rendering)."""
    return [blender, '-b', '--factory-startup', '-noaudio', '-P', str(HAND_BAKE_SCRIPT), '--', str(job_path)]


def hand_bake_key(job):
    """What the hands' movement depends on (not the picture size, quality or output folder)."""
    import hashlib
    skip = {'out_dir', 'width', 'height', 'quality', 'samples', 'frames', 'chunk', 'cam', 'blend',
            'mov', 'webm', 'keep_png', 'hand_bake_out', 'images'}
    keep = {k: v for k, v in job.items() if k not in skip}
    keep['page_total'] = len(job.get('images') or [])
    # (a new hand model, or new movement code, means baking again)
    stamp = []
    for rel in ('hand_scene.py', 'hand_capture.py', 'hand_bake.py', os.path.join('resources', 'hand', 'hand.blend'),
                os.path.join('resources', 'hand', 'rdr2_turns.npz')):
        try:
            p = HAND_BAKE_SCRIPT.parent / rel
            stamp.append(f'{os.path.getmtime(p)}:{os.path.getsize(p)}')
        except OSError:
            stamp.append('0')
    raw = json.dumps(keep, sort_keys=True, default=str) + '|'.join(stamp)
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:20]


def parse_line(line):
    """('progress', done, total) | ('total', n) | ('error', msg) | ('done',) | ('log', line)."""
    line = line.rstrip()
    if line.startswith('PROGRESS '):
        a, b = line.split()[1:3]
        return ('progress', int(a), int(b))
    if line.startswith('TOTAL '):
        return ('total', int(line.split()[1]))
    if line.startswith('ERROR '):
        return ('error', line[6:])
    if line == 'DONE':
        return ('done',)
    return ('log', line)



