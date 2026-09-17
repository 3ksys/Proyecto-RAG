"""Pydantic discriminated union for source config (B3.6 / AD-003).

Design §6 is the source of truth. Each source type has its own model
with EXACTLY the fields defined in §6:

  - GoogleDriveConfig:  type=Literal["google_drive"], folder_id: str,
                        file_id/drive_id/relative_path: str | None
                        (drive-shared-drive-sync task 3.2 — the file identity
                        the sync engine populates; optional so the manual
                        create path keeps working)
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
    """Config for a Google Drive source — folder identity plus file identity.

    Args:
        type: Discriminator literal — must be "google_drive".
        folder_id: The ID of the Google Drive folder to ingest. STAYS REQUIRED:
            it is what the manual create path already asks for, and making it
            optional would loosen a contract that ships today.
        file_id: The Drive ID of the concrete file this source was built from —
            the ID, never the link and never the name. Both of those change
            without the file changing, which is precisely why the engine keys
            on this one.
        drive_id: The shared drive the file lives in. Needed alongside
            ``file_id`` because ``drive_file_state`` is unique per
            ``(org, drive, file)``: a file id alone does not locate the row.
        relative_path: The path stored COMPLETE, first segment included
            (drive-shared-drive-sync D19). The first segment IS the sensitivity
            folder, and it is trimmed by the RESPONSE serializer
            (``api/schemas/sources.py::strip_sensitivity_segment``), never here
            and never in the client — trimming downstream of the wire does not
            trim anything where it matters.

    THE THREE NEW FIELDS ARE OPTIONAL, AND THAT IS NOT LAXITY. A `google_drive`
    source created by hand has no file identity at all; requiring them would
    422 a create path the product already ships. Every source the SYNC ENGINE
    creates carries all three populated — see
    ``application/use_cases/sync_drive_corpus.py::_build_config``, pinned by
    ``test_sync_created_source_config_carries_file_identity``.
    """

    type: Literal["google_drive"]
    folder_id: str
    file_id: str | None = None
    drive_id: str | None = None
    relative_path: str | None = None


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
