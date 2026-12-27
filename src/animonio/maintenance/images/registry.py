from __future__ import annotations

import contextlib
import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Mapping

TIMEOUT = 15
RETRIES = 2
GHCR = "ghcr.io/"
HUB = "https://hub.docker.com/v2/repositories"
MANIFESTS = ", ".join(
    f"application/vnd.{kind}+json"
    for kind in (
        "oci.image.index.v1",
        "docker.distribution.manifest.list.v2",
        "oci.image.manifest.v1",
        "docker.distribution.manifest.v2",
    )
)
ACCEPT = {"Accept": f"{MANIFESTS}, */*"}
AUTHORIZATION = "Authorization"
NEXT = re.compile(r"<([^>]+)>; rel=\"next\"")


class RegistryError(Exception):
    pass


class UnreachableError(RegistryError):
    pass


@dataclass(frozen=True)
class Build:
    """Args:
    digest: what a tag holds now.
    published: since when.
    """

    digest: str
    published: datetime


def ask(url: str, token: str | None) -> tuple[Any, Mapping[str, str]]:
    """Returns the JSON document at an address and the headers of the answer."""
    host = urlsplit(url).netloc
    request = urllib.request.Request(url, headers=ACCEPT)  # noqa: S310
    if token is not None:
        # Exception: a registry redirects to signed storage that refuses the registry's token.
        request.add_unredirected_header(AUTHORIZATION, f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:  # noqa: S310
            return json.load(answer), answer.headers
    except urllib.error.HTTPError as error:
        error.close()
        message = f"{host} answered HTTP {error.code}"
        raise RegistryError(message) from None
    except (OSError, http.client.HTTPException) as error:
        message = f"cannot reach {host}: {error}"
        raise UnreachableError(message) from None
    except ValueError:
        message = f"{host} answered with something other than JSON"
        raise RegistryError(message) from None


def fetch(url: str, token: str | None = None) -> tuple[Any, Mapping[str, str]]:
    """Asks an address, and asks again when the connection fails."""
    for _ in range(RETRIES):
        with contextlib.suppress(UnreachableError):
            return ask(url, token)
    return ask(url, token)


def hub_repository(name: str) -> str:
    return name if "/" in name else f"library/{name}"


@dataclass(frozen=True)
class Repository:
    """Args:
    url: where its registry serves it.
    token: what the registry wants to see with every request.
    """

    url: str
    token: str


def connect(name: str) -> Repository:
    """Args:
    name: the name of an image on GitHub's registry or on Docker Hub.
    """
    if name.startswith(GHCR):
        host, path = "ghcr.io", name.removeprefix(GHCR)
        login = f"https://ghcr.io/token?scope=repository:{path}:pull"
    else:
        host, path = "registry-1.docker.io", hub_repository(name)
        service = "service=registry.docker.io"
        login = f"https://auth.docker.io/token?{service}&scope=repository:{path}:pull"
    return Repository(f"https://{host}/v2/{path}", fetch(login)[0]["token"])


def tags(name: str) -> list[str]:
    """Returns every tag of an image."""
    repository = connect(name)
    host = f"https://{urlsplit(repository.url).netloc}"
    found: list[str] = []
    page: str | None = f"{repository.url}/tags/list?n=1000"
    while page is not None:
        document, headers = fetch(page, repository.token)
        found += document["tags"]
        following = NEXT.search(str(headers.get("Link")))
        page = f"{host}{following[1]}" if following else None
    return found


def build(name: str, tag: str) -> Build:
    """Returns what a tag holds and since when. GitHub's registry does not tell when a tag was
    pushed, so the time of the build stands in for it there."""
    if not name.startswith(GHCR):
        document, _ = fetch(f"{HUB}/{hub_repository(name)}/tags/{tag}")
        return Build(document["digest"], datetime.fromisoformat(document["tag_last_pushed"]))
    repository = connect(name)
    manifest, headers = fetch(f"{repository.url}/manifests/{tag}", repository.token)
    digest = headers["Docker-Content-Digest"]
    if "manifests" in manifest:
        first = manifest["manifests"][0]["digest"]
        manifest, _ = fetch(f"{repository.url}/manifests/{first}", repository.token)
    config = manifest["config"]["digest"]
    document, _ = fetch(f"{repository.url}/blobs/{config}", repository.token)
    return Build(digest, datetime.fromisoformat(document["created"]))
