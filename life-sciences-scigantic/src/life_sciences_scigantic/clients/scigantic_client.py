"""Scigantic catalog API client.

Base URL: https://api.scigantic.com (override with the ``SCIGANTIC_API_URL``
environment variable). All endpoints used here are public and read-only, so no
credentials are required. The same catalog is also served as a hosted MCP
server at https://api.scigantic.com/mcp; this package wraps the REST API so it
runs over stdio like the other servers in this repository.
"""

from __future__ import annotations

import os
from typing import Any

from life_sciences_common import BaseLifeSciencesServer

SERVICE_NAME = "Scigantic"
BASE_URL = os.environ.get("SCIGANTIC_API_URL", "https://api.scigantic.com").rstrip("/")


def _archive_summary(archive: dict[str, Any]) -> dict[str, Any]:
    """Reduce a catalog record to the fields useful for ranking and follow-up."""
    return {
        "id": archive.get("id"),
        "title": archive.get("displayTitle") or archive.get("title"),
        "category": archive.get("category"),
        "cloudProvider": archive.get("cloudProvider"),
        "license": archive.get("license"),
        "summary": archive.get("summary") or archive.get("description"),
        "source": archive.get("referenceUrl")
        or archive.get("websiteUrl")
        or archive.get("huggingFaceUrl"),
        # "empty" means the storage was probed and had no readable objects,
        # so the dataset is probably credentialed.
        "probeStatus": archive.get("probeStatus"),
        "objectCountEstimate": archive.get("objectCountEstimate"),
        "url": f"https://scigantic.com/archive/{archive.get('id')}" if archive.get("id") else None,
    }


async def search(
    server: BaseLifeSciencesServer,
    query: str,
    category: str | None = None,
    max_results: int = 10,
) -> dict[str, Any]:
    """Search the Scigantic catalog of public scientific datasets by query."""
    url = f"{BASE_URL}/api/archives"
    params: dict[str, Any] = {"search": query, "limit": max_results}
    if category:
        params["category"] = category
    response = await server._request_with_retry("GET", url, params=params)
    await server._handle_api_error(response, SERVICE_NAME, query=query)
    data = response.json()
    archives = [_archive_summary(a) for a in (data.get("data") or [])[:max_results]]
    return {"query": query, "count": len(archives), "archives": archives}


async def get_archive(
    server: BaseLifeSciencesServer,
    archive_id: str,
) -> dict[str, Any]:
    """Fetch full metadata for one dataset by its Scigantic archive id."""
    url = f"{BASE_URL}/api/archives/{archive_id}"
    response = await server._request_with_retry("GET", url)
    await server._handle_api_error(response, SERVICE_NAME, query=archive_id)
    return response.json().get("data", {})


async def get_schema_card(
    server: BaseLifeSciencesServer,
    archive_id: str,
) -> dict[str, Any]:
    """Get the schema card for a dataset: format, layout, sample objects, sample
    file headers, sidecar docs, access snippets, and a starter cell.
    """
    url = f"{BASE_URL}/api/archives/{archive_id}"
    response = await server._request_with_retry("GET", url)
    await server._handle_api_error(response, SERVICE_NAME, query=archive_id)
    archive = response.json().get("data", {})
    return {
        "id": archive.get("id"),
        "title": archive.get("title"),
        "schemaCard": archive.get("schemaCard"),
    }


async def get_data_access(
    server: BaseLifeSciencesServer,
    archive_id: str,
    language: str | None = None,
) -> dict[str, Any]:
    """Return how to load a dataset in your own environment: its storage
    location plus copy-paste code snippets from the schema card.
    """
    url = f"{BASE_URL}/api/archives/{archive_id}"
    response = await server._request_with_retry("GET", url)
    await server._handle_api_error(response, SERVICE_NAME, query=archive_id)
    archive = response.json().get("data", {})
    card = archive.get("schemaCard") or {}
    hints = card.get("accessHints") or []
    if language:
        matched = [h for h in hints if language.lower() in (h.get("language") or "").lower()]
        hints = matched or hints
    return {
        "id": archive.get("id"),
        "title": archive.get("title"),
        "storage": {
            "cloudProvider": archive.get("cloudProvider"),
            "bucket": archive.get("bucketName"),
            "prefix": archive.get("bucketPrefix"),
            "region": archive.get("region"),
            "access": archive.get("bucketAccessType"),
        },
        "accessHints": hints,
        "starterCell": card.get("starterCell"),
        "mountPath": card.get("mountPath"),
    }


async def list_files(
    server: BaseLifeSciencesServer,
    archive_id: str,
    max_results: int = 50,
) -> dict[str, Any]:
    """List a sample of the files/objects in a dataset's storage."""
    url = f"{BASE_URL}/api/archives/{archive_id}/files"
    response = await server._request_with_retry("GET", url)
    await server._handle_api_error(response, SERVICE_NAME, query=archive_id)
    data = response.json().get("data") or {}
    files = data.get("files") if isinstance(data, dict) else data
    files = files or []
    return {
        "id": archive_id,
        "count": min(len(files), max_results),
        "files": files[:max_results],
        "truncated": bool(isinstance(data, dict) and data.get("truncated")) or len(files) > max_results,
    }


async def lookup_paper(
    server: BaseLifeSciencesServer,
    query: str,
) -> dict[str, Any]:
    """Look up a paper on arXiv (bare arXiv id, or keywords from its title) and
    return its metadata with two separate lists: ``paperLinks``, the datasets
    named in the paper's own text, and ``suggestedArchives``, catalog datasets
    found by a keyword search that the paper does not itself mention. DOIs and
    papers that are not on arXiv do not resolve.
    """
    url = f"{BASE_URL}/api/papers/lookup"
    response = await server._request_with_retry("POST", url, json={"query": query})
    await server._handle_api_error(response, SERVICE_NAME, query=query)
    body = response.json()
    paper = body.get("data") or {}
    links = paper.pop("archiveLinks", None) or []
    return {
        "paper": paper,
        "paperLinks": links,
        "suggestedArchives": [_archive_summary(a) for a in (body.get("suggestedArchives") or [])],
    }
