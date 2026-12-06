from concurrent.futures import ThreadPoolExecutor
import io
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.digit_sample import DigitSample
from app.models.verification_decision import VerificationDecision
from app.services.verification_service import SampleAlreadyReviewedError, VerificationService
from app.storage.local import LocalImageStorage


def make_png_bytes(width: int = 128, height: int = 128) -> bytes:
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(16, 16), (112, 112)], fill="black", width=8)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def create_collected_sample(
    client: TestClient,
    label: int = 7,
    png_bytes: bytes | None = None,
) -> tuple[UUID, bytes]:
    raw_bytes = png_bytes or make_png_bytes()
    resp = client.post(
        "/api/samples",
        data={"label": str(label)},
        files={"image": ("digit.png", raw_bytes, "image/png")},
    )
    assert resp.status_code == 201
    return UUID(resp.json()["id"]), raw_bytes


def test_verification_queue_empty_returns_204(client: TestClient) -> None:
    resp = client.get("/api/verification/next")
    assert resp.status_code == 204
    assert resp.content == b""


def test_verification_returns_pending_sample_and_unmodified_original_image(
    client: TestClient,
    storage: LocalImageStorage,
) -> None:
    sample_id, raw_bytes = create_collected_sample(client, label=7)

    next_resp = client.get("/api/verification/next")
    assert next_resp.status_code == 200
    payload = next_resp.json()
    assert payload == {
        "id": str(sample_id),
        "label": 7,
        "image_url": f"/api/samples/{sample_id}/image",
    }

    img_resp = client.get(payload["image_url"])
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/png"
    assert img_resp.content == raw_bytes
    assert storage.read_bytes(f"samples/{sample_id}.png") == raw_bytes


def test_approve_sample_updates_verification_fields_preserves_label_and_removes_from_pending(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    storage: LocalImageStorage,
) -> None:
    sample_id, raw_bytes = create_collected_sample(client, label=5)

    decision_resp = client.post(
        f"/api/verification/{sample_id}/decision",
        json={"decision": "approved", "reviewer_id": "reviewer-abc"},
    )
    assert decision_resp.status_code == 200
    data = decision_resp.json()
    assert data["id"] == str(sample_id)
    assert data["label"] == 5
    assert data["verification_status"] == "approved"
    assert data["verified_by"] == "reviewer-abc"
    assert data["verified_at"] is not None

    # Sample must no longer appear in pending queue.
    assert client.get("/api/verification/next").status_code == 204

    # Original label, status, and PNG file remain untouched.
    assert storage.read_bytes(f"samples/{sample_id}.png") == raw_bytes
    with db_session_factory() as session:
        sample = session.scalar(select(DigitSample).where(DigitSample.id == sample_id))
        assert sample is not None
        assert sample.label == 5
        assert sample.status == "collected"
        assert sample.verification_status == "approved"
        assert sample.verified_at is not None
        assert sample.verified_by == "reviewer-abc"

        history = session.scalars(
            select(VerificationDecision).where(VerificationDecision.sample_id == sample_id)
        ).all()
        assert len(history) == 1
        assert history[0].decision == "approved"
        assert history[0].reviewer_id == "reviewer-abc"


def test_reject_sample_preserves_original_image_and_label_and_removes_from_pending(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    storage: LocalImageStorage,
) -> None:
    sample_id, raw_bytes = create_collected_sample(client, label=2)

    decision_resp = client.post(
        f"/api/verification/{sample_id}/decision",
        json={"decision": "rejected"},
        headers={"X-Reviewer-ID": "anon-header-1"},
    )
    assert decision_resp.status_code == 200
    data = decision_resp.json()
    assert data["verification_status"] == "rejected"
    assert data["verified_by"] == "anon-header-1"
    assert data["label"] == 2

    assert client.get("/api/verification/next").status_code == 204

    # Rejected PNG must NOT be deleted and remains readable for inspection.
    assert storage.exists(f"samples/{sample_id}.png")
    assert storage.read_bytes(f"samples/{sample_id}.png") == raw_bytes
    assert client.get(f"/api/samples/{sample_id}/image").content == raw_bytes

    with db_session_factory() as session:
        sample = session.scalar(select(DigitSample).where(DigitSample.id == sample_id))
        assert sample is not None
        assert sample.label == 2
        assert sample.status == "collected"
        assert sample.verification_status == "rejected"


def test_prevents_duplicate_and_concurrent_decisions(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    sample_id, _ = create_collected_sample(client, label=9)

    def submit_in_separate_session(decision: str, reviewer: str) -> str:
        with db_session_factory() as session:
            service = VerificationService(db=session)
            try:
                service.submit_decision(sample_id=sample_id, decision=decision, reviewer_id=reviewer)  # type: ignore[arg-type]
                return "ok"
            except SampleAlreadyReviewedError:
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(submit_in_separate_session, "approved", "rev-1")
        f2 = pool.submit(submit_in_separate_session, "rejected", "rev-2")
        outcomes = sorted([f1.result(), f2.result()])

    assert outcomes == ["conflict", "ok"]

    # Subsequent API attempt must also return 409 Conflict.
    dup_resp = client.post(
        f"/api/verification/{sample_id}/decision",
        json={"decision": "approved"},
    )
    assert dup_resp.status_code == 409

    with db_session_factory() as session:
        history = session.scalars(
            select(VerificationDecision).where(VerificationDecision.sample_id == sample_id)
        ).all()
        assert len(history) == 1


def test_validates_sample_id_and_decision_payload(client: TestClient) -> None:
    assert client.get("/api/samples/not-a-uuid/image").status_code == 422
    assert client.get(f"/api/samples/{uuid4()}/image").status_code == 404

    assert (
        client.post(
            "/api/verification/not-a-uuid/decision",
            json={"decision": "approved"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/verification/{uuid4()}/decision",
            json={"decision": "approved"},
        ).status_code
        == 404
    )

    sample_id, _ = create_collected_sample(client, label=1)
    assert (
        client.post(
            f"/api/verification/{sample_id}/decision",
            json={"decision": "maybe"},
        ).status_code
        == 422
    )


def test_existing_collection_and_stats_still_count_verified_samples(client: TestClient) -> None:
    s1, _ = create_collected_sample(client, label=4)
    s2, _ = create_collected_sample(client, label=8)

    assert client.post(f"/api/verification/{s1}/decision", json={"decision": "approved"}).status_code == 200
    assert client.post(f"/api/verification/{s2}/decision", json={"decision": "rejected"}).status_code == 200

    stats_resp = client.get("/api/stats")
    assert stats_resp.status_code == 200
    assert stats_resp.json() == {"total_samples": 2, "today_samples": 2}


def test_verification_stats_tracks_pending_count_toward_zero(client: TestClient) -> None:
    empty_stats = client.get("/api/verification/stats")
    assert empty_stats.status_code == 200
    assert empty_stats.json() == {
        "total_samples": 0,
        "pending_samples": 0,
        "approved_samples": 0,
        "rejected_samples": 0,
    }

    s1, _ = create_collected_sample(client, label=1)
    s2, _ = create_collected_sample(client, label=2)
    after_collect = client.get("/api/verification/stats")
    assert after_collect.status_code == 200
    assert after_collect.json() == {
        "total_samples": 2,
        "pending_samples": 2,
        "approved_samples": 0,
        "rejected_samples": 0,
    }

    assert client.post(f"/api/verification/{s1}/decision", json={"decision": "approved"}).status_code == 200
    after_one = client.get("/api/verification/stats")
    assert after_one.json() == {
        "total_samples": 2,
        "pending_samples": 1,
        "approved_samples": 1,
        "rejected_samples": 0,
    }

    # Submitting a new digit increases both total and pending counters.
    s3, _ = create_collected_sample(client, label=3)
    after_new_digit = client.get("/api/verification/stats")
    assert after_new_digit.json() == {
        "total_samples": 3,
        "pending_samples": 2,
        "approved_samples": 1,
        "rejected_samples": 0,
    }

    assert client.post(f"/api/verification/{s2}/decision", json={"decision": "rejected"}).status_code == 200
    assert client.post(f"/api/verification/{s3}/decision", json={"decision": "approved"}).status_code == 200
    after_all = client.get("/api/verification/stats")
    assert after_all.json() == {
        "total_samples": 3,
        "pending_samples": 0,
        "approved_samples": 2,
        "rejected_samples": 1,
    }
