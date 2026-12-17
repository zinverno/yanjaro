"""Source-neutral metadata, playback and acquisition policy. No SDK or GUI imports."""
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable


@dataclass(frozen=True)
class Capabilities:
    covers: Literal['remote','embedded','generated','none'] = 'none'
    profiles: Literal['catalog','external','none'] = 'none'
    analysis: Literal['forbidden','consent','licensed-offline'] = 'forbidden'
    search: bool = True
    favorites: bool = True
    stations: bool = False
    recommendation_source: str = ""

    @property
    def can_import(self):
        return self.analysis == 'consent'


class ApiError(Exception):
    """A fixed, safe message, never a server response or a URL."""


class InvalidAccount(ApiError):
    pass


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    artist: str
    duration: float
    available: bool
    album_id: str = ""
    cover: str = ""
    artists: tuple = ()
    album_title: str = ""

    def row(self, detail=""):
        return dict(id=self.id, title=self.title, detail=detail or self.artist,
                    artist=self.artist, cover=self.cover, artists=list(self.artists), albumId=self.album_id, albumTitle=self.album_title,
                    duration=self.duration, available=self.available, kind="track")


@dataclass(frozen=True)
class Page:
    rows: list
    more: bool = False
    note: str = ""
    total: int = -1
    ids: tuple[str, ...] = ()
    meta: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Stream:
    track: Track
    url: str = field(repr=False)


@runtime_checkable
class Provider(Protocol):
    capabilities: Capabilities

    def track_rows(self, ids) -> list[dict]: ...
    def search(self, text, page, kind, /) -> Page: ...
    def entity(self, kind, key, page, /) -> Page: ...
    def stream(self, key, /, cancel=None) -> Stream: ...
    def likes(self, page=0) -> Page: ...
    def set_track_liked(self, key, liked, album, /) -> tuple: ...
    def candidates(self, kind, key, /) -> list[dict]: ...
    def logout(self) -> None: ...
