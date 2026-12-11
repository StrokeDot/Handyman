"""Marks on the play slider: where each action starts (SPEC-001 item 1)."""
from clips import Clip, ClipTimeline, timeline_marks
from page_curl import Timeline


def test_marks_show_where_the_cover_opens_and_each_turn_starts():
    tl = ClipTimeline(3, 30, start_hold=1.0, turn_seconds=1.0, pause=0.5, open_seconds=1.0)
    m = timeline_marks(tl)
    assert [lab for _, lab in m] == ['Open', '1', '2', '3']
    assert [f for f, _ in m] == [30, tl.turn_start(0), tl.turn_start(1), tl.turn_start(2)]


def test_marks_follow_an_edited_timeline_with_turn_backs():
    clips = [Clip('turn', 10, 20), Clip('turn', 40, 20), Clip('turn_back', 70, 20), Clip('turn', 100, 20)]
    m = timeline_marks(ClipTimeline.from_clips(clips, 30))
    assert m == [(10, '1'), (40, '2'), (70, '<'), (100, '2')]


def test_marks_on_the_classic_timeline():
    tl = Timeline(2, 30, 1.0, 1.0, 0.5, 1.0, 0.0)
    assert [lab for _, lab in timeline_marks(tl)] == ['1', '2']


def test_export_part_by_turns_and_seconds():
    from clips import export_range
    tl = ClipTimeline(5, 30, start_hold=1.0, turn_seconds=1.0, pause=0.5, open_seconds=1.0)
    s = [tl.turn_start(k) for k in range(5)]
    assert export_range(tl, 'all', 0, 0) == (0, tl.frames - 1)
    assert export_range(tl, 'turns', 1, 2) == (0, s[2] - 1)                 # "until page 2", with the opening
    assert export_range(tl, 'turns', 2, 4) == (s[1], s[4] - 1)              # three turnings
    assert export_range(tl, 'turns', 4, 5) == (s[3], tl.frames - 1)         # to the end after the last turn
    assert export_range(tl, 'turns', 5, 2) == (s[4], tl.frames - 1)         # "to" before "from": just that turn
    assert export_range(tl, 'seconds', 0, 10) == (0, min(300, tl.frames - 1))
    assert export_range(tl, 'seconds', 2.0, 1.0) == (60, 60)


def test_close_and_open_again_anywhere():
    """SPEC-001 item 4: open, turn, close as it is, open again at another page, turn, close."""
    clips = [Clip('open', 0, 30), Clip('turn', 40, 20), Clip('turn', 70, 20), Clip('close', 100, 30),
             Clip('open', 140, 30), Clip('turn', 180, 20), Clip('close', 210, 30),
             Clip('open', 250, 30, page=14), Clip('close', 290, 30)]
    tl = ClipTimeline.from_clips(clips, 30)
    # the cover: closed, open, closed again (pages kept), open, closed, open, closed
    assert tl.opening(0) == 0.0 and tl.opening(35) == 1.0 and tl.opening(129) == 0.0
    assert tl.opening(170) == 1.0 and tl.opening(240) == 0.0 and tl.opening(280) == 1.0
    turned = lambda f: [round(tl.progress(f, k), 3) for k in range(tl.turns)]
    assert turned(129)[:2] == [1.0, 1.0]           # closed as it was: two pages stayed turned
    assert turned(205)[:3] == [1.0, 1.0, 1.0]      # reopened where it was closed, one more turn
    assert sum(turned(285)) == 7.0                 # opened at page 14: 7 pages turned
    assert tl.turns == 7
    assert [lab for _, lab in timeline_marks(tl)][:4] == ['Open', '1', '2', 'Close']


def test_clip_options_are_saved():
    from clips import clip_from_dict, clip_to_dict
    c = clip_from_dict(clip_to_dict(Clip('open', 5, 30, page=14)))
    assert c.kind == 'open' and c.params == {'page': 14}


def test_close_with_pages_back_is_one_block():
    """Owner: deleting "close" left the page-back flips behind (book stuck on page 1). Now the flip
    back and the closing are one block: delete it and the turns are as before."""
    turns = [Clip('turn', 10, 20), Clip('turn', 40, 20), Clip('turn', 70, 20)]
    close = Clip('close', 100, 80, riffle=True)
    tl = ClipTimeline.from_clips(turns + [close], 30)
    assert tl.opening(95) == 1.0
    end = tl.frames - 1
    assert [tl.progress(end, k) for k in range(3)] == [0.0, 0.0, 0.0] and tl.opening(end) == 0.0
    tl = ClipTimeline.from_clips(turns, 30)                  # the block deleted
    assert [tl.progress(200, k) for k in range(3)] == [1.0, 1.0, 1.0]


def test_dragging_a_step_in_the_list_moves_it_in_time():
    """Owner report 2026-12-11: Close dragged up to step 7 still played at the end."""
    from timeline_edit import TimelineEditor
    clips = [Clip('open', 0, 30)] + [Clip('turn', 40 + 60 * k, 50) for k in range(4)]
    clips.append(Clip('close', clips[-1].start + 60, 90))
    ed = TimelineEditor(clips)
    n = len(clips)
    order = list(range(3)) + [n - 1] + list(range(3, n - 1))   # close moved after turn 2
    assert ed.reorder(order)
    out = ed.clips()
    assert [c.kind for c in out] == ['open', 'turn', 'turn', 'close', 'turn', 'turn']
    starts = [c.start for c in out]
    assert starts == sorted(starts)
    assert all(b.start >= a.start + a.duration for a, b in zip(out, out[1:]))
    assert [c.duration for c in out] == [30, 50, 50, 90, 50, 50]


def test_changing_a_start_time_keeps_the_list_in_time_order():
    from timeline_edit import TimelineEditor
    ed = TimelineEditor([Clip('turn', 0, 30), Clip('turn', 40, 30), Clip('close', 80, 30)])
    ed.select(2)
    ed.trim(2, start=20)
    assert [c.kind for c in ed.clips()] == ['turn', 'close', 'turn']
    assert ed.selected == 1
