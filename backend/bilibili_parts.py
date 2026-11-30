from dataclasses import dataclass
import re
from urllib.parse import parse_qs, urlsplit

from fastapi import HTTPException


_REFERENCE = re.compile(r'(BV[0-9A-Za-z]+|av[0-9]+)~([1-9][0-9]*)~([1-9][0-9]*)')
MILLISECONDS_PER_SECOND = 1000


@dataclass(frozen=True)
class PartRef:
    video: str
    page: int
    cid: int

    @property
    def key(self) -> str:
        return f'{self.video}~{self.page}~{self.cid}'

    @property
    def url(self) -> str:
        return f'https://www.bilibili.com/video/{self.video}?p={self.page}'


def part_ref(value: str) -> PartRef | None:
    match = _REFERENCE.fullmatch(value)
    if match:
        return PartRef(match[1], int(match[2]), int(match[3]))
    if '~' in value:
        raise HTTPException(400, '无效的 B 站分集标识')
    return None


def requested_page(value: str) -> int | None:
    pages = parse_qs(urlsplit(value).query, keep_blank_values=True).get('p')
    if pages is None:
        return None
    if len(pages) != 1 or not re.fullmatch(r'[1-9][0-9]*', pages[0]):
        raise HTTPException(400, 'B 站分 P 编号必须是正整数')
    return int(pages[0])


@dataclass(frozen=True)
class VideoPart:
    ref: PartRef
    name: str
    duration_ms: int


def read_parts(video: str, rows: object) -> list[VideoPart]:
    if not isinstance(rows, list) or not rows:
        raise HTTPException(502, 'B 站未返回分集列表')
    parts = []
    for row in rows:
        if not isinstance(row, dict):
            raise HTTPException(502, 'B 站返回无效的分集信息')
        page, cid, seconds = (row.get(key) for key in ('page', 'cid', 'duration'))
        if not all(type(value) is int and value > 0 for value in (page, cid, seconds)):
            raise HTTPException(502, 'B 站分集编号、CID 或时长无效')
        parts.append(VideoPart(PartRef(video, page, cid), str(row.get('part') or '').strip(),
                               seconds * MILLISECONDS_PER_SECOND))
    parts.sort(key=lambda part: part.ref.page)
    if [part.ref.page for part in parts] != list(range(1, len(parts) + 1)):
        raise HTTPException(502, 'B 站分集编号重复或缺失')
    if len({part.ref.cid for part in parts}) != len(parts):
        raise HTTPException(502, 'B 站分集 CID 重复')
    return parts


def part_metadata(base: dict, part: VideoPart) -> dict:
    title = f"{base['title']} · P{part.ref.page} {part.name}".rstrip()
    return {**base, 'part_key': part.ref.key, 'track_id': f'bilibili:{part.ref.key}',
            'part_name': part.name, 'title': title, 'duration_ms': part.duration_ms,
            'webpage_url': part.ref.url}
