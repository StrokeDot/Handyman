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
