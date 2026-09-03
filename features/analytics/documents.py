"""
The paperwork: dispositions, data books and certificates.

All three are library documents in Merit, told apart by a numeric type, and one
endpoint answers for all of them. Merit's own dashboard shows them as three
separate counts with no way through to what they are; here they are grouped the
way the catalogue groups them and every group opens into the documents behind
it.

The grouping is read from domain/catalog.py rather than written out, so a type
Merit adds later lands in the right place without anybody editing a list here.
That also caught something: this app filed every data book as type 4,
Re-Manufacture, which is a particular kind rather than the ordinary one.

Nothing here draws anything.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence

from core.api_client import MeritAPIClient, all_at_once
from core.logger import logger
from domain import catalog
from features.analytics import palette

CERTIFICATES, DATA_BOOKS, DISPOSITIONS, OTHER = (
    'certificates', 'data books', 'dispositions', 'other')

GROUP_WORDS = {
    CERTIFICATES: 'Certificates',
    DATA_BOOKS: 'Data books',
    DISPOSITIONS: 'Disposition reports',
    OTHER: 'Everything else',
}

#: From palette.py: a kind of paperwork borrows the stage it belongs to, so a
#: certificate is the same colour wherever it appears.
GROUP_COLOURS = {
    CERTIFICATES: palette.stage('certificate_due'),
    DATA_BOOKS: palette.stage('assessment_due'),
    DISPOSITIONS: palette.stage('inspecting'),
    OTHER: palette.stage('out'),
}


def _group_of(name: str) -> str:
    low = (name or '').lower()
    if 'certificate' in low:
        return CERTIFICATES
    if 'data book' in low or 'databook' in low:
        return DATA_BOOKS
    if 'disposition' in low:
        return DISPOSITIONS
    return OTHER


def type_groups() -> Dict[str, List[int]]:
    """
    Merit's document types, sorted into the four kinds that matter.

    Read from the catalogue rather than listed here, so a type added to Merit
    lands somewhere sensible without this module being edited.
    """
    found: Dict[str, List[int]] = {group: [] for group in GROUP_WORDS}
    for name in catalog.catalogs():
        if 'document' not in name.lower():
            continue
        for code, label in catalog.catalogs()[name].items():
            found[_group_of(label)].append(int(code))
        break
    return {group: sorted(codes) for group, codes in found.items()}


def _moment(value) -> Optional[datetime]:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e10 else value)
    except (ValueError, OSError, OverflowError):
        return None


@dataclass(frozen=True)
class Document:
    """One thing in the library."""
    document_id: str
    title: str
    filename: str
    type_code: int
    rig: str = ''
    number: str = ''
    issued_by: str = ''
    created: Optional[datetime] = None
    issued: Optional[datetime] = None
    expires: Optional[datetime] = None
    revision: str = ''
    size: int = 0

    @property
    def type_name(self) -> str:
        return catalog.document_type_name(self.type_code)

    @property
    def group(self) -> str:
        return _group_of(self.type_name)

    @property
    def label(self) -> str:
        return self.title or self.filename or self.document_id

    def current(self, now: datetime) -> bool:
        """A certificate still in date. Only certificates expire."""
        return self.expires is not None and self.expires >= now


def document_from(row: Dict, rig: str = '') -> Optional[Document]:
    if not row.get('id'):
        return None
    return Document(
        document_id=str(row['id']),
        title=str(row.get('certificateTitle') or '').strip(),
        filename=str(row.get('originalFilename') or '').strip(),
        type_code=int(row.get('documentType') or 0),
        rig=rig,
        number=str(row.get('certificateNumber') or '').strip(),
        issued_by=str(row.get('certificateIssuedBy') or '').strip(),
        created=_moment(row.get('createdDate')),
        issued=_moment(row.get('certificateIssueDate')),
        expires=_moment(row.get('certificateExpirationDate')),
        revision=str(row.get('revision') or '').strip(),
        size=int(row.get('sizeInBytes') or 0),
    )


def read(auth, sites: Sequence[Dict],
         progress: Optional[Callable[[int, int, str], None]] = None,
         api=None) -> List[Document]:
    """
    Every library document on the given rigs. One request each.

    The one read that stays per rig. searchLibrary takes a list of site ids
    like the others, but its rows carry no riser, no site and no account --
    checked against every row of the captured fixture -- so the request is
    the only thing that says which rig a document belongs to, and
    `document.rig` is used by the rig breakdown, the export and the gaps
    report. Asked for ten rigs at once, every document would come back
    unattributed.
    """
    api = api or MeritAPIClient(auth)
    wanted = [site for site in sites if str(site.get('id') or '')]
    if not wanted:
        return []

    if progress:
        progress(1, 1, f'{len(wanted)} rig{"" if len(wanted) == 1 else "s"}')

    def one(site):
        name = str(site.get('name') or site['id'])
        try:
            return [document_from(row, name)
                    for row in api.search_library([str(site['id'])])]
        except Exception as exc:
            logger.error(f"Could not read the library for {name}: {exc}")
            return []

    # Asked at once rather than one after another. Fifty-two rigs were
    # fifty-two waits of about a hundred milliseconds each -- 5.15 seconds of
    # a twenty second read, and none of it work this process was doing. They
    # have to stay one request per rig, because the rows carry no rig; they
    # do not have to be one at a time.
    found: List[Document] = []
    for lot in all_at_once([lambda site=site: one(site)
                            for site in wanted]):
        found.extend(paper for paper in lot if paper)
    return found


def requests_for(sites: Sequence[Dict]) -> int:
    return len(sites)


# -- what it adds up to ----------------------------------------------------

def by_group(documents: Sequence[Document]) -> Dict[str, int]:
    counts = {group: 0 for group in GROUP_WORDS}
    for document in documents:
        counts[document.group] += 1
    return counts


def by_type(documents: Sequence[Document],
            group: Optional[str] = None) -> Dict[str, int]:
    """
    Each kind counted by its own name.

    This is where a data book filed as Re-Manufacture shows up as one, which is
    the whole reason the type became a choice on the upload page.
    """
    counts: Counter = Counter()
    for document in documents:
        if group and document.group != group:
            continue
        counts[document.type_name] += 1
    return dict(counts.most_common())


def by_rig(documents: Sequence[Document],
           group: Optional[str] = None) -> Dict[str, int]:
    counts: Counter = Counter()
    for document in documents:
        if group and document.group != group:
            continue
        counts[document.rig or 'Unattributed'] += 1
    return dict(counts.most_common())


def current_certificates(documents: Sequence[Document],
                         now: Optional[datetime] = None) -> int:
    """
    Certificates with an expiry still in the future.

    Documents, not risers. Merit's dashboard counts both in different places
    and explains the difference in a footnote; saying which is which on the
    tile is cheaper than a paragraph.
    """
    now = now or datetime.now()
    return sum(1 for document in documents
               if document.group == CERTIFICATES and document.current(now))


def recent(documents: Sequence[Document],
           limit: Optional[int] = None,
           group: Optional[str] = None) -> List[Document]:
    """Newest first, which is the order somebody looks for one in."""
    wanted = [d for d in documents if not group or d.group == group]
    wanted.sort(key=lambda d: d.created or datetime.min, reverse=True)
    return wanted[:limit] if limit else wanted


def total_size(documents: Sequence[Document],
               group: Optional[str] = None) -> int:
    return sum(d.size for d in documents if not group or d.group == group)
