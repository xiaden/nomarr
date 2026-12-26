"""Curate's re-acquire list by album on real PostgreSQL: an album is the folder its files lie in.

Lidarr downloads whole albums, so the list, sending and dismissing all work on the folder.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.components.conversion.conversion_record_comp import (
    count_left_out,
    record_first_assessment,
    refresh_reacquire,
)
from nomarr.components.conversion.format_policy_comp import FormatPolicy
from nomarr.facades.format_conversion import FormatConversionFacade
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dto.lidarr_dto import LidarrAccepted, LidarrRequestRecord
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.helpers.time_helper import now_ms

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

LOWPASS = "lowpass"
LOW_BITRATE = "mp3 under 224k"
ARRIVAL = ("Abba/Arrival/01.opus", "Abba/Arrival/02.opus", "Abba/Arrival/03.opus")
GOLD = "Abba/Gold/01.opus"
ZED = ("Zed/One/01.opus", "Zed/One/02.opus")


@pytest.fixture(autouse=True)
def _empty_requests(db):
    session = db.lidarr._repo._session

    def empty() -> None:
        session.execute(text("DELETE FROM lidarr_requests"))
        session.commit()

    empty()
    yield
    empty()


@pytest.fixture()
def albums(db, seed_data) -> dict[str, SongIdentity]:
    """Songs in three folders: Arrival (two flagged lowpass, one for its bitrate), Gold, and Zed (one flagged)."""
    lib = seed_data["libraries"][0]
    library = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    paths = (*ARRIVAL, GOLD, *ZED)
    identities = db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=library,
                path=f"{lib.root_path}/{rel}",
                scan=SongScanUpdate(
                    normalized_path=rel, file_size=1, modified_time=now_ms().value, duration_seconds=60.0
                ),
            )
            for rel in paths
        ]
    )
    songs = dict(zip(paths, identities, strict=True))
    for rel in (ARRIVAL[0], ARRIVAL[1], GOLD, ZED[0]):
        db.library.set_conversion(songs[rel], source="mp3 128k", reacquire=LOWPASS)
    db.library.set_conversion(songs[ARRIVAL[2]], source="mp3 96k", reacquire=LOW_BITRATE)
    for rel in ARRIVAL[:2]:
        tags = {"title": rel[-8:-5], "artist": "Abba", "album": "Arrival"}
        db.library.replace_song_tags(
            songs[rel], [SongTagAssignment(name=k, value=v, source="file") for k, v in tags.items()]
        )
    return songs


def _facade(db) -> FormatConversionFacade:
    return FormatConversionFacade(db, None, None)  # type: ignore[arg-type]  # listing and dismissing use only the database


def _outcomes(db) -> dict[str, str]:
    every = ("next", "in_line", "searching", "grabbed", "failed")
    return {r.normalized_path: r.outcome for r in db.lidarr.list_requests(every)}


@pytest.mark.spec("20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with")
@pytest.mark.proves("Curate's re-acquire list shows the flagged songs by album")
def test_the_list_holds_albums_by_folder_with_the_songs_of_the_reason_and_pages_by_album(db, albums) -> None:
    uuid = albums[GOLD].library.library_uuid
    db.lidarr.save_requests([LidarrRequestRecord(uuid, GOLD, 7, "grabbed", "Abba - Gold [FLAC]")])

    first_page = {g.reason: g for g in _facade(db).reacquire(2)}
    lowpass = first_page[LOWPASS]

    assert [a.songs[0].path.rpartition("/")[0] for a in lowpass.albums] == [
        f"{albums[ARRIVAL[0]].library.root_path}/Abba/Arrival",
        f"{albums[ARRIVAL[0]].library.root_path}/Abba/Gold",
    ]
    arrival, gold = lowpass.albums
    assert [s.path.rpartition("/")[2] for s in arrival.songs] == [
        "01.opus",
        "02.opus",
    ]  # not the song of the other reason
    assert (arrival.name, arrival.artist) == ("Arrival", "Abba")
    assert (gold.name, gold.artist) == ("Gold", "")  # no tags: the folder's name
    assert gold.songs[0].outcome == "grabbed"
    # Totals are of the whole reason, not of the page; Gold was sent with success, so it cannot be sent again.
    assert (lowpass.total_albums, lowpass.total_songs) == (3, 4)
    assert (lowpass.sendable_albums, lowpass.sendable_songs) == (2, 3)
    low_bitrate = first_page[LOW_BITRATE]
    assert [(a.name, len(a.songs)) for a in low_bitrate.albums] == [("Arrival", 1)]
    assert (low_bitrate.total_albums, low_bitrate.total_songs) == (1, 1)

    # An album that is downloading brings its unsent songs too, so it is not offered; one with a failure is.
    for outcomes, sendable in ((("grabbed",), (1, 1)), (("grabbed", "failed"), (2, 2)), (("failed", "next"), (1, 1))):
        db.lidarr.save_requests(
            [LidarrRequestRecord(uuid, rel, 7, o, None) for rel, o in zip(ARRIVAL, outcomes, strict=False)]
        )
        group = _facade(db).reacquire(9, reason=LOWPASS)[0]
        assert (group.sendable_albums, group.sendable_songs) == sendable, outcomes

    second = {g.reason: g for g in _facade(db).reacquire(2, offset=2, reason=LOWPASS)}
    assert [a.name for a in second[LOWPASS].albums] == ["One"]
    assert not _facade(db).reacquire(2, offset=3, reason=LOWPASS)
    assert [g.reason for g in _facade(db).reacquire(2, search="gold")] == [LOWPASS]  # a search narrows the albums


@pytest.mark.spec("20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with")
@pytest.mark.proves("Sending an album covers every flagged song in it, whatever each was flagged for.")
def test_sending_an_album_puts_every_flagged_song_of_its_folder_in_line_but_keeps_what_was_grabbed(db, albums) -> None:
    uuid = albums[GOLD].library.library_uuid
    db.lidarr.save_requests([LidarrRequestRecord(uuid, ARRIVAL[0], 7, "grabbed", "x")])

    sent = db.lidarr.line_up_albums([(uuid, ARRIVAL[1])])

    assert sent == LidarrAccepted(albums=1, songs=2)  # the song grabbed before keeps that
    assert _outcomes(db) == {ARRIVAL[0]: "grabbed", ARRIVAL[1]: "next", ARRIVAL[2]: "next"}  # incl. the other reason
    # An album is named by any of its songs, also one not flagged (dismissed meanwhile); other folders stay out.
    assert db.lidarr.line_up_albums([(uuid, ZED[1])]) == LidarrAccepted(albums=1, songs=1)
    assert db.lidarr.line_up_albums([]) == LidarrAccepted(albums=0, songs=0)
    assert GOLD not in _outcomes(db)


@pytest.mark.spec("20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with")
@pytest.mark.proves("one album or a whole list at a time")
def test_sending_a_whole_reason_also_takes_the_other_songs_of_those_folders_so_no_album_is_half_in_line(
    db, albums
) -> None:
    sent = db.lidarr.line_up_flagged(LOW_BITRATE, "")

    assert sent == LidarrAccepted(albums=1, songs=3)  # Arrival's two songs of another reason come with its third
    assert _outcomes(db) == dict.fromkeys(ARRIVAL, "in_line")


@pytest.mark.spec("20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l")
@pytest.mark.proves("when it is dismissed, alone or with its album")
def test_a_song_is_dismissed_alone_or_with_every_flagged_song_of_its_album(db, albums) -> None:
    facade = _facade(db)
    token = {rel: encode_song_locator(song) for rel, song in albums.items()}

    assert facade.dismiss_reacquire(token[ARRIVAL[0]]) == 1
    assert db.library.get_conversion(albums[ARRIVAL[1]]) == ("mp3 128k", LOWPASS)  # its album mates stay

    assert facade.dismiss_reacquire_album(token[ARRIVAL[2]]) == 2  # both flagged songs left, whatever their reason
    assert db.library.get_conversion(albums[ARRIVAL[1]]) == (
        "mp3 128k; dismissed",
        None,
    )  # kept as dismissed, not erased
    assert db.library.get_conversion(albums[GOLD]) == ("mp3 128k", LOWPASS)  # another folder is untouched
    assert facade.dismiss_reacquire_album(token[ARRIVAL[2]]) == 0


SHORT_LOSSLESS = "flac 16-bit 22.05kHz"  # sampled under 38 kHz: short of the default cutoff bar
MARKED = SHORT_LOSSLESS + "; no better copy"


def _requests(db, outcome: str, rels, album_id: int | None = 7) -> None:
    uuid = db.library.list_libraries()[0].library_uuid
    db.lidarr.save_requests([LidarrRequestRecord(uuid, rel, album_id, outcome, None) for rel in rels])


def _all_outcomes(db) -> dict[str, str]:
    every = ("next", "in_line", "searching", "grabbed", "arrived", "failed", "taken_in", "dropped")
    return {r.normalized_path: r.outcome for r in db.lidarr.list_requests(every)}


def _replaced(db, albums, rels) -> None:
    """The songs as a scan of the downloaded files leaves them: no source record, so no flag."""
    for rel in rels:
        db.library.set_conversion(albums[rel], source=None, reacquire=None)


@pytest.mark.spec("20261226-060352-a-finished-request-is-kept-until-the-new-files-of-its-folder-are-measure")
@pytest.mark.proves("The request is the only sign that the file came from Lidarr.")
def test_a_sent_request_of_a_song_no_longer_flagged_stays_as_taken_in_until_its_folder_is_measured(db, albums) -> None:
    _requests(db, "grabbed", ARRIVAL[:2])
    _requests(db, "arrived", [ARRIVAL[2]])
    _requests(db, "failed", [ZED[0]])
    _requests(db, "searching", [GOLD])
    _replaced(db, albums, [*ARRIVAL, GOLD, ZED[0]])

    db.lidarr.prune_requests()

    # Sent with success: kept as evidence. A failed one is dropped as before; the one being searched is left alone.
    assert _all_outcomes(db) == {**dict.fromkeys(ARRIVAL, "taken_in"), GOLD: "searching"}
    line_counts = db.lidarr.count_requests()
    assert "taken_in" not in line_counts
    assert "taken_in" not in {r.outcome for r in db.lidarr.recent_requests(50)}

    # The first song measured does not lose the request for the others; the last one's measurement ends it.
    for rel in ARRIVAL[:2]:
        assert record_first_assessment(db, albums[rel], source=SHORT_LOSSLESS)
        db.lidarr.prune_requests()
        assert set(_all_outcomes(db)) == {*ARRIVAL, GOLD}
    assert record_first_assessment(db, albums[ARRIVAL[2]], source=SHORT_LOSSLESS)
    db.lidarr.prune_requests()
    assert set(_all_outcomes(db)) == {GOLD}


@pytest.mark.spec("20261226-060352-a-finished-request-is-kept-until-the-new-files-of-its-folder-are-measure")
@pytest.mark.proves("The request is the only sign that the file came from Lidarr.")
def test_a_taken_in_request_of_a_folder_with_no_songs_is_dropped_and_one_flagged_again_can_be_sent(db, albums) -> None:
    _requests(db, "arrived", ["Gone/Folder/01.opus"])  # a song that is no longer in the library
    _requests(db, "taken_in", [ZED[0]])  # flagged again since

    db.lidarr.prune_requests()
    assert "Gone/Folder/01.opus" not in _all_outcomes(db)

    sent = db.lidarr.line_up_albums([(albums[ZED[0]].library.library_uuid, ZED[0])])

    assert sent == LidarrAccepted(albums=1, songs=1)
    assert _all_outcomes(db)[ZED[0]] == "next"
    _requests(db, "taken_in", [ZED[1]])
    song = next(a for g in _facade(db).reacquire(9) for a in g.albums if a.name == "One").songs[0]
    assert song.outcome in (None, "next")  # never the evidence's own outcome


@pytest.mark.spec("20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida")
@pytest.mark.proves(
    "Lidarr may give the new file another name, or convert it before Nomarr sees it, so neither the song's old path nor the file's format tells which copy it is."
)
def test_a_first_measurement_is_marked_only_after_a_download_reached_its_folder(db, albums) -> None:
    short = "opus 63k 48kHz"  # as Lidarr's own converter leaves a lossless download
    _replaced(db, albums, [ARRIVAL[1], GOLD])
    _requests(db, "arrived", [ARRIVAL[0]])

    # Another song of the folder is measured first: it still sees the request. A song of another folder does not.
    assert record_first_assessment(db, albums[ARRIVAL[1]], source=short)
    assert record_first_assessment(db, albums[GOLD], source=short)

    assert db.library.get_conversion(albums[ARRIVAL[1]]) == (short + "; no better copy", None)
    assert db.library.get_conversion(albums[GOLD]) == (short, "opus under 112k")


@pytest.mark.spec("20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida")
@pytest.mark.proves("While the download may still be under way, only a lossless file is.")
def test_a_download_under_way_counts_for_a_lossless_file_or_once_its_song_was_replaced(db, albums) -> None:
    _requests(db, "grabbed", [ARRIVAL[0]])
    uuid = albums[GOLD].library.library_uuid
    folder = ARRIVAL[0].rpartition("/")[0]

    assert not db.lidarr.folder_request_delivered(uuid, f"{folder}/new.opus", or_on_its_way=False)
    assert db.lidarr.folder_request_delivered(uuid, f"{folder}/new.flac", or_on_its_way=True)

    _replaced(db, albums, [ARRIVAL[0]])  # the scan took its new file in before Lidarr's queue was looked at again
    assert db.lidarr.folder_request_delivered(uuid, f"{folder}/new.opus", or_on_its_way=False)
    assert not db.lidarr.folder_request_delivered(uuid, GOLD, or_on_its_way=True)


@pytest.mark.spec("20261226-060350-leaving-out-songs-with-no-better-copy-can-be-switched-off")
@pytest.mark.proves("With the switch off, every song left out this way is on the list again at once.")
def test_switching_the_setting_lists_or_leaves_out_the_marked_songs_at_once(db, albums) -> None:
    db.library.set_conversion(albums[GOLD], source=MARKED, reacquire=None)
    db.library.set_conversion(albums[ZED[0]], source=MARKED + "; dismissed", reacquire=None)

    refresh_reacquire(db, FormatPolicy(leave_out_no_better=False))
    assert db.library.get_conversion(albums[GOLD]) == (MARKED, "sample rate under 38 kHz")
    assert db.library.get_conversion(albums[ZED[0]]) == (MARKED + "; dismissed", None)  # dismissed stays off
    assert count_left_out(db, FormatPolicy(leave_out_no_better=False)) == 0  # listed, so not left out

    refresh_reacquire(db, FormatPolicy())
    assert db.library.get_conversion(albums[GOLD]) == (MARKED, None)
    assert db.library.get_conversion(albums[ZED[0]]) == (MARKED + "; dismissed", None)  # the mark stays stored
    assert db.library.list_left_out_groups() == [(MARKED, 1)]
    assert count_left_out(db, FormatPolicy()) == 1
