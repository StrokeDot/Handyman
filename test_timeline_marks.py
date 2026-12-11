"""Marks on the play slider: where each action starts (SPEC-001 item 1)."""
from clips import Clip, ClipTimeline, riffle_frames, timeline_marks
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


def test_a_turn_after_close_opens_the_book_first():
    """Owner report 2026-12-11: after Close, the next turn flipped a page on the shut cover."""
    from clips import open_before_turns
    fps = 30
    clips = [Clip('open', 0, 30), Clip('turn', 40, 50), Clip('close', 100, 30),
             Clip('turn', 140, 50), Clip('turn', 200, 50)]
    out, added = open_before_turns(clips, fps)
    assert added == 1
    assert [c.kind for c in out] == ['open', 'turn', 'close', 'open', 'turn', 'turn']
    assert out[3].start == 140 and not out[3].params          # opens where it was closed
    assert out[4].start >= out[3].start + out[3].duration      # the turn waits for the cover
    tl = ClipTimeline.from_clips(out, fps)
    assert tl.opening(out[4].start) > 0.99                     # the book is open for that turn
    again, more = open_before_turns(out, fps)
    assert more == 0                                           # nothing added twice


def test_close_with_the_cover_following_the_pages():
    from clips import riffle_frames
    fps = 30
    turns = [Clip('turn', 40 + 60 * k, 50) for k in range(3)]
    at = turns[-1].end + 10
    close = Clip('close', at, riffle_frames(4, fps), riffle=True, cover_follows=True)
    tl = ClipTimeline.from_clips([Clip('open', 0, 30)] + turns + [close], fps)
    cover = [c for c, way in tl._cover_events if way < 0][0]
    last_page = max(c.start for ev in tl._sheet_events for c, way in ev if way < 0 and c.start >= at)
    assert cover.start > last_page                          # the cover goes right after the last page
    assert cover.end <= close.end                           # ... within the block, no extra wait
    assert tl.opening(close.end) < 0.01


def test_pictures_are_kept_in_motioncrafts_own_folder(tmp_path, monkeypatch):
    """Owner report 2026-12-11: a moved picture folder emptied the pages."""
    import os
    import paths
    import picture_store
    monkeypatch.setattr(paths, 'user_dir', lambda: tmp_path / 'data')
    (tmp_path / 'data').mkdir()
    pic = tmp_path / 'Young Arthur.png'
    pic.write_bytes(b'not really a png')
    kept = picture_store.keep(str(pic))
    assert os.path.dirname(kept) == str(tmp_path / 'data' / 'pictures')
    assert picture_store.keep(str(pic)) == kept                # stored once
    assert picture_store.keep(kept) == kept
    pic.unlink()                                               # the original is moved away
    assert open(kept, 'rb').read() == b'not really a png'
    assert picture_store.keep_layers([{'image': kept, 'x': 0.5}])[0]['image'] == kept
    assert picture_store.keep(str(tmp_path / 'gone.png')) == str(tmp_path / 'gone.png')


def _turned(tl, frame):
    return round(sum(tl.progress(frame, k) for k in range(tl.turns)))


def test_reopening_after_pages_back_goes_to_where_you_were():
    """Owner 2026-12-11: after closing with the pages back, the book reopens at the page reached."""
    fps = 30
    turns = [Clip('turn', 40 + 60 * k, 50) for k in range(7)]
    at = turns[-1].end + 10
    close = Clip('close', at, riffle_frames(8, fps), riffle=True, cover_follows=True)
    reopen = Clip('open', close.end + 20, 36)
    after = Clip('turn', reopen.end + 10, 50)
    tl = ClipTimeline.from_clips([Clip('open', 0, 30)] + turns + [close, reopen, after], fps)
    assert _turned(tl, close.end) == 0                    # the pages went back before the cover shut
    assert _turned(tl, reopen.end) == 7                   # ... and it reopens at page 14
    assert _turned(tl, after.end) == 8                    # the next turn shows pages 16-17


def test_go_to_page_flips_quickly_back_and_forward():
    fps = 30
    turns = [Clip('turn', 40 + 60 * k, 50) for k in range(7)]
    back = Clip('goto', turns[-1].end + 10, 45, page=2)
    fwd = Clip('goto', back.end + 20, 45, page=10)
    nxt = Clip('turn', fwd.end + 10, 50)
    tl = ClipTimeline.from_clips([Clip('open', 0, 30)] + turns + [back, fwd, nxt], fps)
    assert _turned(tl, back.start - 1) == 7
    assert _turned(tl, back.end) == 1                     # page 2 shows (pages 2-3)
    assert _turned(tl, fwd.end) == 5                      # page 10 shows (pages 10-11)
    assert _turned(tl, nxt.end) == 6
    marks = [lab for _, lab in timeline_marks(tl)]
    assert '→2' in marks and '→10' in marks and marks[-1] == '6'


def test_a_steps_page_can_be_changed():
    from timeline_edit import TimelineEditor
    ed = TimelineEditor([Clip('open', 0, 30), Clip('goto', 40, 45, page=4)])
    ed.set_param(0, 'page', 14)
    ed.set_param(1, 'page', 2)
    assert ed.clips()[0].params == {'page': 14} and ed.clips()[1].params == {'page': 2}
    ed.set_param(0, 'page', None)
    assert ed.clips()[0].params == {}
    assert ed.undo() and ed.clips()[0].params == {'page': 14}
