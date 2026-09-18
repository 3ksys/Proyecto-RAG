"""Unit tests for SourceConfig discriminated union (B3.6 / Fase 4.1 RED).

Strict TDD — these tests MUST FAIL (RED) before source_config.py is created.

All tests are pure unit (no HTTP, no DB): instantiate the Pydantic models with
valid/invalid payloads and verify behaviour.

Design §6 is the source of truth — fields are EXACTLY:
  - GoogleDriveConfig:  type=Literal["google_drive"], folder_id: str
  - OpenProjectConfig:  type=Literal["openproject"], project_identifier: str, api_url: str
  - TranscriptConfig:   type=Literal["transcript"], meeting_id: str
  - VideoConfig:        type=Literal["video"], video_url: str
  - ManualConfig:       type=Literal["manual"], filename: str, content_type: str

SourceConfig = Annotated[union, Field(discriminator="type")]

Reconciliation vs spec source-config-schema:
  1. openproject: spec had project_url+api_key → design has project_identifier+api_url. DESIGN wins.
  2. manual: spec had text (string) → design has filename+content_type. DESIGN wins.
  3. Discriminator: config.type is the sole discriminator (no source_type at the payload parent).

Traces to:
  design §6 (AD-003 — config schema by source.type)
  spec source-config-schema (all scenarios, reconciled)
  tasks.md Fase 4 (4.1 RED, 4.2 GREEN)
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

# ---------------------------------------------------------------------------
# GoogleDriveConfig
# ---------------------------------------------------------------------------


def test_google_drive_config_valid() -> None:
    """GoogleDriveConfig with type=google_drive and folder_id passes validation."""
    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig

    cfg = GoogleDriveConfig(type="google_drive", folder_id="1aBcDeFgHiJkL")
    assert cfg.type == "google_drive"
    assert cfg.folder_id == "1aBcDeFgHiJkL"


def test_google_drive_missing_folder_id_raises() -> None:
    """GoogleDriveConfig without folder_id raises ValidationError."""
    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig

    with pytest.raises(ValidationError) as exc_info:
        GoogleDriveConfig(type="google_drive")  # folder_id missing
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "folder_id" in field_names, (
        f"Expected 'folder_id' in ValidationError locations, got: {field_names}"
    )


def test_google_drive_config_valid_via_source_config_union() -> None:
    """SourceConfig union resolves google_drive type to GoogleDriveConfig."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig, SourceConfig

    ta = TypeAdapter(SourceConfig)
    cfg = ta.validate_python({"type": "google_drive", "folder_id": "folder-abc"})
    assert isinstance(cfg, GoogleDriveConfig)
    assert cfg.folder_id == "folder-abc"


# ---------------------------------------------------------------------------
# GoogleDriveConfig — file identity (drive-shared-drive-sync, task 3.1/3.2)
#
# `folder_id` alone identifies the FOLDER, never the concrete file a source was
# built from. The sync engine needs the file identity to survive a rename, a
# move and a re-ingestion, so the three fields below are what it writes into
# `config` for every source it creates (`sync_drive_corpus.py::_build_config`).
#
# They are OPTIONAL on purpose: a manually created `google_drive` source has no
# file identity at all, and making them required would break the manual create
# path that ships today. `folder_id` stays REQUIRED for the same reason.
# ---------------------------------------------------------------------------


def test_google_drive_config_accepts_file_identity() -> None:
    """The four fields survive validation, and the three new ones are readable."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig, SourceConfig

    ta = TypeAdapter(SourceConfig)
    cfg = ta.validate_python(
        {
            "type": "google_drive",
            "folder_id": "1aB",
            "file_id": "9zY",
            "drive_id": "0AF",
            "relative_path": "Confidencial/x.docx",
        }
    )
    assert isinstance(cfg, GoogleDriveConfig)
    assert (cfg.folder_id, cfg.file_id, cfg.drive_id, cfg.relative_path) == (
        "1aB",
        "9zY",
        "0AF",
        "Confidencial/x.docx",
    )


def test_google_drive_config_file_identity_is_optional_for_a_manual_source() -> None:
    """Triangulation: the SAME model accepts a config with no file identity.

    Without this case the test above would also pass with the three fields
    declared REQUIRED, which would 422 every manual `google_drive` create that
    the product already ships.
    """
    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig

    cfg = GoogleDriveConfig(type="google_drive", folder_id="1aB")
    assert (cfg.file_id, cfg.drive_id, cfg.relative_path) == (None, None, None)


# ---------------------------------------------------------------------------
# OpenProjectConfig — reconciliation: project_identifier + api_url (DESIGN §6)
# ---------------------------------------------------------------------------


def test_openproject_config_valid() -> None:
    """OpenProjectConfig with project_identifier and api_url passes validation.

    RECONCILIATION: spec had project_url + api_key. Design §6 uses
    project_identifier + api_url. The DESIGN is the source of truth.
    """
    from mobeats_kb.api.schemas.source_config import OpenProjectConfig

    cfg = OpenProjectConfig(
        type="openproject",
        project_identifier="my-project",
        api_url="https://op.example.com",
    )
    assert cfg.type == "openproject"
    assert cfg.project_identifier == "my-project"
    assert cfg.api_url == "https://op.example.com"


def test_openproject_missing_project_identifier_raises() -> None:
    """OpenProjectConfig missing project_identifier → ValidationError.

    RECONCILIATION: spec named this 'project_url' — design §6 uses
    'project_identifier'. Test uses design field name.
    """
    from mobeats_kb.api.schemas.source_config import OpenProjectConfig

    with pytest.raises(ValidationError) as exc_info:
        OpenProjectConfig(type="openproject", api_url="https://op.example.com")
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "project_identifier" in field_names, (
        f"Expected 'project_identifier' in error locations, got: {field_names}"
    )


def test_openproject_missing_api_url_raises() -> None:
    """OpenProjectConfig missing api_url → ValidationError."""
    from mobeats_kb.api.schemas.source_config import OpenProjectConfig

    with pytest.raises(ValidationError) as exc_info:
        OpenProjectConfig(type="openproject", project_identifier="proj")
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "api_url" in field_names, f"Expected 'api_url' in error locations, got: {field_names}"


def test_openproject_config_valid_via_source_config_union() -> None:
    """SourceConfig union resolves openproject type to OpenProjectConfig."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import OpenProjectConfig, SourceConfig

    ta = TypeAdapter(SourceConfig)
    cfg = ta.validate_python(
        {
            "type": "openproject",
            "project_identifier": "kb-project",
            "api_url": "https://openproject.example.com",
        }
    )
    assert isinstance(cfg, OpenProjectConfig)
    assert cfg.project_identifier == "kb-project"


# ---------------------------------------------------------------------------
# TranscriptConfig — G7: validated and enqueued in B3; Whisper is B4+
# ---------------------------------------------------------------------------


def test_transcript_config_valid() -> None:
    """TranscriptConfig with meeting_id passes (transcript accepted in B3, parsed in B4)."""
    from mobeats_kb.api.schemas.source_config import TranscriptConfig

    cfg = TranscriptConfig(type="transcript", meeting_id="meet-xyz-123")
    assert cfg.type == "transcript"
    assert cfg.meeting_id == "meet-xyz-123"


def test_transcript_missing_meeting_id_raises() -> None:
    """TranscriptConfig without meeting_id → ValidationError."""
    from mobeats_kb.api.schemas.source_config import TranscriptConfig

    with pytest.raises(ValidationError) as exc_info:
        TranscriptConfig(type="transcript")
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "meeting_id" in field_names, (
        f"Expected 'meeting_id' in error locations, got: {field_names}"
    )


def test_transcript_config_valid_via_source_config_union() -> None:
    """SourceConfig union resolves transcript type to TranscriptConfig."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import SourceConfig, TranscriptConfig

    ta = TypeAdapter(SourceConfig)
    cfg = ta.validate_python({"type": "transcript", "meeting_id": "meet-123"})
    assert isinstance(cfg, TranscriptConfig)


# ---------------------------------------------------------------------------
# VideoConfig — G7: validated and enqueued in B3; parsing is B4+
# ---------------------------------------------------------------------------


def test_video_config_valid() -> None:
    """VideoConfig with video_url passes (video accepted in B3, parsed in B4)."""
    from mobeats_kb.api.schemas.source_config import VideoConfig

    cfg = VideoConfig(type="video", video_url="https://example.com/video.mp4")
    assert cfg.type == "video"
    assert cfg.video_url == "https://example.com/video.mp4"


def test_video_missing_video_url_raises() -> None:
    """VideoConfig without video_url → ValidationError."""
    from mobeats_kb.api.schemas.source_config import VideoConfig

    with pytest.raises(ValidationError) as exc_info:
        VideoConfig(type="video")
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "video_url" in field_names, (
        f"Expected 'video_url' in error locations, got: {field_names}"
    )


def test_video_config_valid_via_source_config_union() -> None:
    """SourceConfig union resolves video type to VideoConfig."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import SourceConfig, VideoConfig

    ta = TypeAdapter(SourceConfig)
    cfg = ta.validate_python({"type": "video", "video_url": "https://example.com/v.mp4"})
    assert isinstance(cfg, VideoConfig)


# ---------------------------------------------------------------------------
# ManualConfig — reconciliation: filename + content_type (DESIGN §6)
# ---------------------------------------------------------------------------


def test_manual_config_valid() -> None:
    """ManualConfig with filename and content_type passes.

    RECONCILIATION: spec had 'text' (string). Design §6 uses
    filename + content_type. The DESIGN is the source of truth.
    """
    from mobeats_kb.api.schemas.source_config import ManualConfig

    cfg = ManualConfig(
        type="manual",
        filename="report.pdf",
        content_type="application/pdf",
    )
    assert cfg.type == "manual"
    assert cfg.filename == "report.pdf"
    assert cfg.content_type == "application/pdf"


def test_manual_config_valid_docx() -> None:
    """ManualConfig accepts docx content_type."""
    from mobeats_kb.api.schemas.source_config import ManualConfig

    cfg = ManualConfig(
        type="manual",
        filename="notes.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert cfg.filename == "notes.docx"


def test_manual_config_valid_text() -> None:
    """ManualConfig accepts text/plain content_type."""
    from mobeats_kb.api.schemas.source_config import ManualConfig

    cfg = ManualConfig(
        type="manual",
        filename="readme.txt",
        content_type="text/plain",
    )
    assert cfg.filename == "readme.txt"


def test_manual_missing_filename_raises() -> None:
    """ManualConfig without filename → ValidationError.

    RECONCILIATION: spec had 'text'-based validation. Design §6 requires
    'filename' and 'content_type'. This test validates the design fields.
    """
    from mobeats_kb.api.schemas.source_config import ManualConfig

    with pytest.raises(ValidationError) as exc_info:
        ManualConfig(type="manual", content_type="application/pdf")
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "filename" in field_names, f"Expected 'filename' in error locations, got: {field_names}"


def test_manual_missing_content_type_raises() -> None:
    """ManualConfig without content_type → ValidationError."""
    from mobeats_kb.api.schemas.source_config import ManualConfig

    with pytest.raises(ValidationError) as exc_info:
        ManualConfig(type="manual", filename="report.pdf")
    errors = exc_info.value.errors()
    field_names = [e["loc"][-1] for e in errors]
    assert "content_type" in field_names, (
        f"Expected 'content_type' in error locations, got: {field_names}"
    )


def test_manual_config_valid_via_source_config_union() -> None:
    """SourceConfig union resolves manual type to ManualConfig."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import ManualConfig, SourceConfig

    ta = TypeAdapter(SourceConfig)
    cfg = ta.validate_python(
        {
            "type": "manual",
            "filename": "doc.pdf",
            "content_type": "application/pdf",
        }
    )
    assert isinstance(cfg, ManualConfig)
    assert cfg.filename == "doc.pdf"


# ---------------------------------------------------------------------------
# Discriminated union — unknown type and routing
# ---------------------------------------------------------------------------


def test_unknown_type_raises_validation_error() -> None:
    """SourceConfig with an unknown type raises ValidationError.

    The discriminator 'type' must match one of the 5 known values.
    """
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import SourceConfig

    ta = TypeAdapter(SourceConfig)
    with pytest.raises(ValidationError):
        ta.validate_python({"type": "unknown_type", "folder_id": "abc"})


def test_unknown_type_as_string_raises_validation_error() -> None:
    """SourceConfig with completely alien type string → ValidationError."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import SourceConfig

    ta = TypeAdapter(SourceConfig)
    with pytest.raises(ValidationError):
        ta.validate_python({"type": "rss_feed", "url": "https://example.com/feed.xml"})


def test_discriminator_routes_to_correct_model() -> None:
    """SourceConfig discriminator routes each type to its specific Pydantic model."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import (
        GoogleDriveConfig,
        ManualConfig,
        OpenProjectConfig,
        SourceConfig,
        TranscriptConfig,
        VideoConfig,
    )

    ta = TypeAdapter(SourceConfig)

    cases = [
        ({"type": "google_drive", "folder_id": "f1"}, GoogleDriveConfig),
        (
            {
                "type": "openproject",
                "project_identifier": "p1",
                "api_url": "https://op.example.com",
            },
            OpenProjectConfig,
        ),
        ({"type": "transcript", "meeting_id": "m1"}, TranscriptConfig),
        ({"type": "video", "video_url": "https://example.com/v.mp4"}, VideoConfig),
        ({"type": "manual", "filename": "f.pdf", "content_type": "application/pdf"}, ManualConfig),
    ]
    for payload, expected_cls in cases:
        result = ta.validate_python(payload)
        assert isinstance(result, expected_cls), (
            f"Expected {expected_cls.__name__} for type={payload['type']!r}, "
            f"got {type(result).__name__}"
        )


def test_missing_type_field_raises_validation_error() -> None:
    """SourceConfig with missing 'type' discriminator field raises ValidationError."""
    from pydantic import TypeAdapter

    from mobeats_kb.api.schemas.source_config import SourceConfig

    ta = TypeAdapter(SourceConfig)
    with pytest.raises(ValidationError):
        ta.validate_python({"folder_id": "abc"})  # no 'type' at all


# ---------------------------------------------------------------------------
# Integration with CreateSourceRequest (config: SourceConfig)
# ---------------------------------------------------------------------------


def test_create_source_request_accepts_google_drive_config() -> None:
    """CreateSourceRequest with a valid GoogleDriveConfig config passes validation."""
    from mobeats_kb.api.schemas.sources import CreateSourceRequest

    req = CreateSourceRequest(
        name="Drive Source",
        config={"type": "google_drive", "folder_id": "1aBcDeFgHiJkL"},
    )
    assert req.name == "Drive Source"
    # After Fase 4, config is typed; it should be a GoogleDriveConfig instance
    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig

    assert isinstance(req.config, GoogleDriveConfig)


def test_create_source_request_accepts_manual_config() -> None:
    """CreateSourceRequest with a valid ManualConfig config passes validation."""
    from mobeats_kb.api.schemas.source_config import ManualConfig
    from mobeats_kb.api.schemas.sources import CreateSourceRequest

    req = CreateSourceRequest(
        name="PDF Upload",
        config={"type": "manual", "filename": "doc.pdf", "content_type": "application/pdf"},
    )
    assert isinstance(req.config, ManualConfig)
    assert req.config.filename == "doc.pdf"


def test_create_source_request_invalid_config_type_raises() -> None:
    """CreateSourceRequest with unknown config type raises ValidationError."""
    from mobeats_kb.api.schemas.sources import CreateSourceRequest

    with pytest.raises(ValidationError):
        CreateSourceRequest(
            name="Bad Source",
            config={"type": "unknown_type", "data": "garbage"},
        )


def test_create_source_request_google_drive_missing_folder_id_raises() -> None:
    """CreateSourceRequest with google_drive config missing folder_id → ValidationError."""
    from mobeats_kb.api.schemas.sources import CreateSourceRequest

    with pytest.raises(ValidationError):
        CreateSourceRequest(
            name="Drive Source",
            config={"type": "google_drive"},  # folder_id missing
        )


# ---------------------------------------------------------------------------
# Config is serialized to dict (opaque) for domain entity — Source.config
# ---------------------------------------------------------------------------


def test_source_config_model_dump_produces_dict() -> None:
    """SourceConfig models can be serialized to dict for the opaque Source.config.

    The domain entity Source.config is dict[str, object] — it must NOT receive
    a Pydantic model. The handler calls config.model_dump() before persisting/enqueueing.
    """
    from mobeats_kb.api.schemas.source_config import ManualConfig

    cfg = ManualConfig(type="manual", filename="doc.pdf", content_type="application/pdf")
    dumped = cfg.model_dump()
    assert isinstance(dumped, dict)
    assert dumped["type"] == "manual"
    assert dumped["filename"] == "doc.pdf"
    assert dumped["content_type"] == "application/pdf"
