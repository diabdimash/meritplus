"""Sizes as they cross from the browser, and as they are shown."""

from features.ndt import dropzone, report

def test_sizes_arrive_beside_the_paths():
    got = dropzone._pairs([{'p': 'a/b.scn', 's': 1234}])
    assert got == [('a/b.scn', 1234)]


def test_a_bare_string_is_still_accepted():
    """It is what the walker sent before sizes, and a saved session has some."""
    assert dropzone._pairs(['plain.csv']) == [('plain.csv', None)]


def test_a_missing_or_broken_size_is_not_a_missing_file():
    assert dropzone._pairs([{'p': 'x.scn', 's': None}]) == [('x.scn', None)]
    assert dropzone._pairs([{'p': 'y.scn', 's': 'nonsense'}]) == [('y.scn', None)]


def test_an_item_with_no_path_is_dropped():
    assert dropzone._pairs([{'p': '', 's': 9}, {'s': 9}]) == []


def test_sizes_are_written_the_way_a_person_reads_them():
    assert report.file_size({'x': 512}, 'x') == '512 B'
    assert report.file_size({'x': 2048}, 'x') == '2.0 KB'
    assert report.file_size({'x': 5 * 1024 * 1024}, 'x') == '5.0 MB'


def test_no_size_and_no_bytes_are_different_answers():
    """
    A file whose size never arrived and a file of no bytes are different, and
    the second is the one worth chasing: an empty scan is a scanner that was
    not recording.
    """
    assert report.file_size({'x': 0}, 'x') == 'empty'
    assert report.file_size({}, 'x') == ''
    assert report.file_size(None, 'x') == ''
