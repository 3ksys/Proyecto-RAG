"""Pydantic discriminated union for source config (B3.6 / AD-003).

Design §6 is the source of truth. Each source type has its own model
with EXACTLY the fields defined in §6:

  - GoogleDriveConfig:  type=Literal["google_drive"], folder_id: str
  - OpenProjectConfig:  type=Literal["openproject"], project_identifier: str, api_url: str
  - TranscriptConfig:   type=Literal["transcript"], meeting_id: str
  - VideoConfig:        type=Literal["video"], video_url: str
  - ManualConfig:       type=Literal["manual"], filename: str, content_type: str

SourceConfig = Annotated[union, Field(discriminator="type")]

An unknown 'type' value or missing required fields → Pydantic ValidationError →
FastAPI raises RequestValidationError → RFC 7807 handler (B3.1) returns
422 application/problem+json.

Reconciliation notes:
  1. openproject: spec had project_url + api_key; design §6 uses
     project_identifier + api_url. Design wins.
  2. manual: spec had 'text' (string); design §6 uses filename + content_type.
     Design wins.
  3. Discriminator lives in config.type (no redundant source_type at the
     payload parent level). Design wins.

G7 note: transcript and video are VALIDATED and ENQUEUED in B3. Whisper/
video parsing is B4+ — the worker marks them 'pending_transcription' in B3.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class GoogleDriveConfig(BaseModel):
    """Config for a Google Drive folder source.

    Args:
        type: Discriminator literal — must be "google_drive".
        folder_id: The ID of the Google Drive folder to ingest.
    """

    type: Literal["google_drive"]
    folder_id: str


class OpenProjectConfig(BaseModel):
    """Config for an OpenProject source.

    Args:
        type: Discriminator literal — must be "openproject".
        project_identifier: The OpenProject project identifier (slug or ID).
        api_url: Base URL of the OpenProject API instance.

    Reconciliation: spec had project_url + api_key; design §6 uses
    project_identifier + api_url. This module follows the design.
    """

    type: Literal["openproject"]
    project_identifier: str
    api_url: str


class TranscriptConfig(BaseModel):
    """Config for a meeting transcript source (G7 — Whisper parsing is B4+).

    In B3 this source type is validated and enqueued. The worker marks it
    'pending_transcription' — actual transcription is deferred to B4.

    Args:
        type: Discriminator literal — must be "transcript".
        meeting_id: Identifier of the meeting to transcribe.
    """

    type: Literal["transcript"]
    meeting_id: str


class VideoConfig(BaseModel):
    """Config for a video source (G7 — video parsing is B4+).

    In B3 this source type is validated and enqueued. The worker marks it
    'pending_transcription' — actual video parsing is deferred to B4.

    Args:
        type: Discriminator literal — must be "video".
        video_url: URL of the video to ingest.
    """

    type: Literal["video"]
    video_url: str


class ManualConfig(BaseModel):
    """Config for a manually uploaded document source.

    Args:
        type: Discriminator literal — must be "manual".
        filename: Original filename of the uploaded document.
        content_type: MIME type of the document
            (e.g. "application/pdf", "text/plain", or the DOCX MIME type).

    Reconciliation: spec had 'text' (string); design §6 uses filename +
    content_type. This module follows the design.
    """

    type: Literal["manual"]
    filename: str
    content_type: str


# Discriminated union — FastAPI/Pydantic resolves the concrete model by
# inspecting the 'type' field before any other validation.
# Unknown 'type' values raise ValidationError → RequestValidationError → 422.
SourceConfig = Annotated[
    GoogleDriveConfig | OpenProjectConfig | TranscriptConfig | VideoConfig | ManualConfig,
    Field(discriminator="type"),
]
