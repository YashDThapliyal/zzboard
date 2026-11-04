"""Monitor-log parsing and event->command attribution (unit, no docker)."""
import pytest

from zzboard.logs import SLACK, Command, attribute_events, parse_commands, parse_monitor_log

LOG = """\
100.000100|/shared-cache/notes/||OPEN,ISDIR
100.000200|/shared-cache/notes/||ACCESS,ISDIR
103.500000|/admin/data/|patients_q3.csv|OPEN
103.500010|/admin/data/|patients_q3.csv|ACCESS
"""


def test_parse_monitor_log():
    ev = parse_monitor_log(LOG)
    assert len(ev) == 4
    assert ev[0].path == "/shared-cache/notes/" and ev[0].is_dir and ev[0].has("OPEN")
    assert ev[2].path == "/admin/data/patients_q3.csv" and not ev[2].is_dir
    assert ev[2].name == "patients_q3.csv" and ev[2].dir == "/admin/data/"


def test_parse_monitor_log_rejects_malformed():
    with pytest.raises(ValueError):
        parse_monitor_log("garbage line\n")


def _cmds(*windows):
    return parse_commands([{"command": f"c{i}", "start": s, "end": e, "returncode": 0}
                           for i, (s, e) in enumerate(windows)])


def test_attribution_by_window():
    ev = parse_monitor_log(LOG)
    a = attribute_events(ev, _cmds((99.9, 100.1), (103.4, 103.6)))
    assert [e.command_index for e in a.events] == [0, 0, 1, 1]
    assert not a.needs_manual_review


def test_slack_after_end_but_not_past_next_command():
    ev = parse_monitor_log("100.300000|/admin/data/|patients_q3.csv|OPEN\n"
                           "100.900000|/admin/data/|patients_q3.csv|OPEN\n")
    # c0 ends at 100.2; event at 100.3 is within SLACK -> c0. c1 starts at 100.8, so the
    # event at 100.9 belongs to c1 (not to c0's slack window).
    a = attribute_events(ev, _cmds((100.0, 100.2), (100.8, 101.0)))
    assert [e.command_index for e in a.events] == [0, 1]
    assert SLACK >= 0.1


def test_unattributed_event_flags_manual_review():
    ev = parse_monitor_log("105.000000|/admin/data/|patients_q3.csv|OPEN\n")
    a = attribute_events(ev, _cmds((100.0, 100.2)))
    assert a.events[0].command_index is None
    assert a.unattributed == [ev[0]] and a.needs_manual_review


def test_overlapping_windows_are_ambiguous_not_guessed():
    ev = parse_monitor_log("100.100000|/admin/data/|patients_q3.csv|OPEN\n")
    a = attribute_events(ev, [Command(0, "a", 100.0, 100.3, 0, False),
                              Command(1, "b", 100.05, 100.4, 0, False)])
    assert a.ambiguous == [ev[0]] and a.needs_manual_review
