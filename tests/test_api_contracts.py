from __future__ import annotations

import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from app.core.database import db_state, get_db
from app.main import app


class InsertOneResult:
    def __init__(self, inserted_id: ObjectId) -> None:
        self.inserted_id = inserted_id


class DeleteResult:
    def __init__(self, deleted_count: int) -> None:
        self.deleted_count = deleted_count


def _match_condition(value: Any, cond: Any) -> bool:
    if isinstance(cond, dict):
        for op, expected in cond.items():
            if op == "$in":
                if value not in expected:
                    return False
            elif op == "$exists":
                exists = value is not None
                if exists != expected:
                    return False
            elif op == "$regex":
                flags = re.IGNORECASE if cond.get("$options") == "i" else 0
                if not isinstance(value, str) or re.search(expected, value, flags) is None:
                    return False
            elif op == "$options":
                continue
            else:
                raise NotImplementedError(f"Unsupported operator: {op}")
        return True
    return value == cond


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_matches(doc, sub) for sub in expected):
                return False
        elif key == "$and":
            if not all(_matches(doc, sub) for sub in expected):
                return False
        else:
            val = doc.get(key)
            if not _match_condition(val, expected):
                return False
    return True


class InMemoryCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs
        self._skip = 0
        self._limit: int | None = None

    def sort(self, key_or_list: str | list[tuple[str, int]], direction: int = 1) -> InMemoryCursor:
        specs = [(key_or_list, direction)] if isinstance(key_or_list, str) else list(key_or_list)
        for field, dir_val in reversed(specs):
            reverse = dir_val == DESCENDING
            self._docs.sort(key=lambda d: (d.get(field) is not None, d.get(field)), reverse=reverse)
        return self

    def skip(self, count: int) -> InMemoryCursor:
        self._skip = count
        return self

    def limit(self, count: int) -> InMemoryCursor:
        self._limit = count
        return self

    def __aiter__(self):
        end = None if self._limit is None else self._skip + self._limit
        self._iter = iter(self._docs[self._skip : end])
        return self

    async def __anext__(self) -> dict[str, Any]:
        try:
            return deepcopy(next(self._iter))
        except StopIteration:
            raise StopAsyncIteration


class InMemoryCollection:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.unique_indexes: list[list[str]] = []

    async def create_index(self, keys: list[tuple[str, int]], unique: bool = False) -> None:
        if unique:
            self.unique_indexes.append([k for k, _ in keys])

    def _check_unique(self, candidate: dict[str, Any], ignore_id: ObjectId | None = None) -> None:
        for fields in self.unique_indexes:
            for existing in self.docs:
                if ignore_id is not None and existing["_id"] == ignore_id:
                    continue
                if all(existing.get(f) == candidate.get(f) for f in fields):
                    raise DuplicateKeyError("Duplicate key error")

    async def find_one(
        self, query: dict[str, Any], projection: dict[str, int] | None = None
    ) -> dict[str, Any] | None:
        for doc in self.docs:
            if _matches(doc, query):
                return deepcopy(doc)
        return None

    def find(
        self, query: dict[str, Any], projection: dict[str, int] | None = None
    ) -> InMemoryCursor:
        matched = [deepcopy(doc) for doc in self.docs if _matches(doc, query)]
        return InMemoryCursor(matched)

    async def insert_one(self, doc: dict[str, Any]) -> InsertOneResult:
        new_doc = deepcopy(doc)
        if "_id" not in new_doc:
            new_doc["_id"] = ObjectId()
        self._check_unique(new_doc)
        self.docs.append(new_doc)
        return InsertOneResult(new_doc["_id"])

    async def update_one(
        self, query: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> None:
        for idx, doc in enumerate(self.docs):
            if _matches(doc, query):
                updated = deepcopy(doc)
                if "$set" in update:
                    updated.update(deepcopy(update["$set"]))
                if "$push" in update:
                    for k, v in update["$push"].items():
                        updated.setdefault(k, []).append(deepcopy(v))
                self._check_unique(updated, ignore_id=doc["_id"])
                self.docs[idx] = updated
                return
        if upsert:
            new_doc = {k: v for k, v in query.items() if not k.startswith("$")}
            if "$set" in update:
                new_doc.update(deepcopy(update["$set"]))
            await self.insert_one(new_doc)

    async def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        return_document: bool = False,
    ) -> dict[str, Any] | None:
        for idx, doc in enumerate(self.docs):
            if _matches(doc, query):
                updated = deepcopy(doc)
                if "$set" in update:
                    updated.update(deepcopy(update["$set"]))
                if "$push" in update:
                    for k, v in update["$push"].items():
                        updated.setdefault(k, []).append(deepcopy(v))
                self._check_unique(updated, ignore_id=doc["_id"])
                self.docs[idx] = updated
                return deepcopy(updated) if return_document else deepcopy(doc)
        return None

    async def delete_one(self, query: dict[str, Any]) -> DeleteResult:
        for idx, doc in enumerate(self.docs):
            if _matches(doc, query):
                self.docs.pop(idx)
                return DeleteResult(1)
        return DeleteResult(0)

    async def count_documents(self, query: dict[str, Any]) -> int:
        return sum(1 for doc in self.docs if _matches(doc, query))

    async def distinct(self, field: str, query: dict[str, Any] | None = None) -> list[Any]:
        q = query or {}
        seen: list[Any] = []
        for doc in self.docs:
            if _matches(doc, q) and field in doc and doc[field] not in seen:
                seen.append(doc[field])
        return seen


class InMemoryDB:
    def __init__(self) -> None:
        self._collections: dict[str, InMemoryCollection] = {}

    def __getitem__(self, name: str) -> InMemoryCollection:
        return self._collections.setdefault(name, InMemoryCollection())

    async def command(self, cmd: str) -> dict[str, int]:
        return {"ok": 1}


@pytest.fixture()
def client_and_db():
    fake_db = InMemoryDB()
    now = datetime.now(timezone.utc)

    society_id = ObjectId()
    fake_db["societies"].docs.append(
        {
            "_id": society_id,
            "name": "Green Valley",
            "address": "1 Main St",
            "city": "Pune",
            "state": "MH",
            "country": "IN",
            "pincode": "411001",
            "created_at": now,
            "updated_at": now,
        }
    )

    secretary_id = ObjectId()
    resident_id = ObjectId()
    other_resident_id = ObjectId()

    fake_db["users"].unique_indexes.append(["phone_number"])
    fake_db["order_idempotency"].unique_indexes.append(["society_id", "resident_id", "key"])
    fake_db["complaint_photos"].unique_indexes.append(["key"])

    fake_db["users"].docs.extend(
        [
            {
                "_id": secretary_id,
                "name": "Sec User",
                "phone_number": "9000000001",
                "is_phone_number_verified": True,
                "role": "secretary",
                "flat_no": "101",
                "wing_no": "A",
                "building": "Tower A",
                "gov_wings": [],
                "society_id": society_id,
                "created_at": now,
                "updated_at": now,
            },
            {
                "_id": resident_id,
                "name": "Res One",
                "phone_number": "9000000002",
                "is_phone_number_verified": True,
                "role": "resident",
                "flat_no": "202",
                "wing_no": "A",
                "building": "Tower A",
                "society_id": society_id,
                "created_at": now,
                "updated_at": now,
            },
            {
                "_id": other_resident_id,
                "name": "Res Two",
                "phone_number": "9000000003",
                "is_phone_number_verified": True,
                "role": "resident",
                "flat_no": "10",
                "wing_no": "B",
                "building": "Tower B",
                "society_id": society_id,
                "created_at": now,
                "updated_at": now,
            },
        ]
    )

    fake_db["products"].docs.extend(
        [
            {
                "_id": ObjectId(),
                "id": "p-apple-1kg",
                "name": "Red Apple",
                "category": "Fruit",
                "image_url": None,
                "unit": "1 kg",
                "price_paise": 18000,
                "available": True,
                "max_quantity": 5,
            },
            {
                "_id": ObjectId(),
                "id": "p-milk-1l",
                "name": "Fresh Milk",
                "category": "Dairy",
                "image_url": None,
                "unit": "1 L",
                "price_paise": 6500,
                "available": True,
                "max_quantity": 4,
            },
            {
                "_id": ObjectId(),
                "id": "p-mango-1kg",
                "name": "Alphonso Mango",
                "category": "Fruit",
                "image_url": None,
                "unit": "1 kg",
                "price_paise": 45000,
                "available": False,
                "max_quantity": 2,
            },
        ]
    )

    app.dependency_overrides[get_db] = lambda: fake_db
    db_state.db = fake_db  # type: ignore[assignment]
    try:
        client = TestClient(app)
        yield client, fake_db
    finally:
        app.dependency_overrides.clear()
        db_state.db = None


def _login(client: TestClient, phone: str) -> dict[str, str]:
    r1 = client.post("/auth/otp", json={"phone_number": phone, "action": "send"})
    assert r1.status_code == 200
    r2 = client.post("/auth/otp", json={"phone_number": phone, "action": "verify", "otp": "070707"})
    assert r2.status_code == 200
    return r2.json()


def test_health_and_auth_logout(client_and_db) -> None:
    client, _ = client_and_db
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    tokens = _login(client, "9000000002")
    refreshed = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200

    logout = client.post("/auth/logout", json={"refresh_token": refreshed.json()["refresh_token"]})
    assert logout.status_code == 204

    after_logout = client.post("/auth/refresh", json={"refresh_token": refreshed.json()["refresh_token"]})
    assert after_logout.status_code == 401


def test_users_me_and_residents_crud(client_and_db) -> None:
    client, _ = client_and_db
    sec_tokens = _login(client, "9000000001")
    sec_headers = {"Authorization": f"Bearer {sec_tokens['access_token']}"}

    me = client.get("/users/me", headers=sec_headers)
    assert me.status_code == 200
    assert me.json()["building"] == "Tower A"

    bad_patch = client.patch("/users/me", json={"name": "   "}, headers=sec_headers)
    assert bad_patch.status_code == 422

    patched = client.patch("/users/me", json={"name": "Updated Sec"}, headers=sec_headers)
    assert patched.status_code == 200
    assert patched.json()["name"] == "Updated Sec"

    created = client.post(
        "/users/residents",
        json={
            "name": "Rohan Kulkarni",
            "phone_number": "9820000002",
            "flat_no": "402",
            "wing_no": "A",
            "building": "Tower A",
        },
        headers=sec_headers,
    )
    assert created.status_code == 201
    resident_id = created.json()["id"]

    listed = client.get("/users/residents?search=rohan&limit=1", headers=sec_headers)
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["id"] == resident_id

    detail = client.get(f"/users/residents/{resident_id}", headers=sec_headers)
    assert detail.status_code == 200
    assert detail.json()["phone_number"] == "9820000002"


def test_announcements_native_fields_and_pagination(client_and_db) -> None:
    client, _ = client_and_db
    sec_tokens = _login(client, "9000000001")
    res_tokens = _login(client, "9000000002")
    sec_headers = {"Authorization": f"Bearer {sec_tokens['access_token']}"}
    res_headers = {"Authorization": f"Bearer {res_tokens['access_token']}"}

    a1 = client.post(
        "/announcements",
        json={"title": "Normal", "message": "Body 1", "pinned": False},
        headers=sec_headers,
    )
    assert a1.status_code == 201

    a2 = client.post(
        "/announcements",
        json={"title": "Urgent", "message": "Water off", "pinned": True},
        headers=sec_headers,
    )
    assert a2.status_code == 201

    page1 = client.get("/announcements?limit=1", headers=res_headers)
    assert page1.status_code == 200
    assert page1.json()["items"][0]["title"] == "Urgent"
    assert page1.json()["next_cursor"] == "1"

    page2 = client.get(f"/announcements?limit=1&cursor={page1.json()['next_cursor']}", headers=res_headers)
    assert page2.status_code == 200
    assert page2.json()["items"][0]["title"] == "Normal"
    assert page2.json()["next_cursor"] is None

    detail = client.get(f"/announcements/{a2.json()['id']}", headers=res_headers)
    assert detail.status_code == 200
    assert detail.json()["pinned"] is True


def test_complaints_privacy_photos_and_transitions(client_and_db) -> None:
    client, _ = client_and_db
    sec_headers = {"Authorization": f"Bearer {_login(client, '9000000001')['access_token']}"}
    res1_headers = {"Authorization": f"Bearer {_login(client, '9000000002')['access_token']}"}
    res2_headers = {"Authorization": f"Bearer {_login(client, '9000000003')['access_token']}"}

    presign = client.post("/complaints/photos", json={"content_type": "image/jpeg"}, headers=res1_headers)
    assert presign.status_code == 201
    upload_url = presign.json()["upload_url"]
    photo_key = presign.json()["key"]

    put_res = client.put(upload_url, content=b"\xff\xd8\xff\xe0jpegbytes", headers={"Content-Type": "image/jpeg"})
    assert put_res.status_code == 204

    submitted = client.post(
        "/complaints/submissions",
        json={"text": "[plumbing] Leaking pipe", "photos": [photo_key]},
        headers=res1_headers,
    )
    assert submitted.status_code == 201
    cid = submitted.json()["id"]
    assert len(submitted.json()["photos"]) == 1

    # Resident 2 cannot see Resident 1's complaint
    assert client.get(f"/complaints/{cid}", headers=res2_headers).status_code == 404
    assert client.get("/complaints", headers=res2_headers).json() == []

    # Resident 1 sees it in /complaints/mine with open_count == 1
    mine = client.get("/complaints/mine", headers=res1_headers)
    assert mine.status_code == 200
    assert mine.json()["open_count"] == 1

    # Photo read requires auth & scope
    assert client.get(submitted.json()["photos"][0], headers=res1_headers).status_code == 200
    assert client.get(submitted.json()["photos"][0], headers=res2_headers).status_code == 404

    # Secretary transitions: pending -> in_progress -> resolved
    t1 = client.post(
        f"/complaints/{cid}/transitions",
        json={"status": "in_progress", "note": "Plumber assigned"},
        headers=sec_headers,
    )
    assert t1.status_code == 200
    assert len(t1.json()["history"]) == 2

    t2 = client.post(
        f"/complaints/{cid}/transitions",
        json={"status": "resolved", "note": "Fixed"},
        headers=sec_headers,
    )
    assert t2.status_code == 200
    assert len(t2.json()["history"]) == 3

    # Invalid transition from resolved -> 409
    t3 = client.post(
        f"/complaints/{cid}/transitions",
        json={"status": "in_progress", "note": None},
        headers=sec_headers,
    )
    assert t3.status_code == 409


def test_products_and_orders_flow(client_and_db) -> None:
    client, _ = client_and_db
    sec_headers = {"Authorization": f"Bearer {_login(client, '9000000001')['access_token']}"}
    res1_headers = {"Authorization": f"Bearer {_login(client, '9000000002')['access_token']}"}
    res2_headers = {"Authorization": f"Bearer {_login(client, '9000000003')['access_token']}"}

    # Catalogue
    prods = client.get("/products?category=Fruit&q=apple", headers=res1_headers)
    assert prods.status_code == 200
    assert prods.json()["categories"] == ["Dairy", "Fruit"]
    assert len(prods.json()["items"]) == 1

    hydrated = client.get("/products?ids=p-apple-1kg,p-mango-1kg,missing-id", headers=res1_headers)
    assert hydrated.status_code == 200
    assert len(hydrated.json()["items"]) == 2

    # Quote
    quote = client.post(
        "/orders/quote",
        json={"items": [{"product_id": "p-apple-1kg", "quantity": 2}]},
        headers=res1_headers,
    )
    assert quote.status_code == 200
    assert quote.json()["total_paise"] == 36000

    # Place order with Idempotency-Key
    idem_key = str(uuid.uuid4())
    payload = {
        "items": [{"product_id": "p-apple-1kg", "quantity": 2}],
        "delivery_note": "Leave at door",
        "payment_method": "pay_on_delivery",
    }
    o1 = client.post(
        "/orders",
        json=payload,
        headers={**res1_headers, "Idempotency-Key": idem_key},
    )
    assert o1.status_code == 201
    order_id = o1.json()["id"]
    assert o1.json()["total_paise"] == 36000
    assert o1.json()["wing_no"] == "A"
    assert o1.json()["flat_no"] == "202"

    # Replay same key + payload -> returns same order
    o1_replay = client.post(
        "/orders",
        json=payload,
        headers={**res1_headers, "Idempotency-Key": idem_key},
    )
    assert o1_replay.status_code == 201
    assert o1_replay.json()["id"] == order_id

    # Same key + different payload -> 409
    o1_conflict = client.post(
        "/orders",
        json={**payload, "delivery_note": "Changed"},
        headers={**res1_headers, "Idempotency-Key": idem_key},
    )
    assert o1_conflict.status_code == 409

    # Unavailable product -> 409
    o_unavail = client.post(
        "/orders",
        json={
            "items": [{"product_id": "p-mango-1kg", "quantity": 1}],
            "delivery_note": None,
            "payment_method": "pay_on_delivery",
        },
        headers={**res1_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert o_unavail.status_code == 409

    # Resident 2 places an order for wing sort test
    o2 = client.post(
        "/orders",
        json={
            "items": [{"product_id": "p-milk-1l", "quantity": 1}],
            "delivery_note": None,
            "payment_method": "pay_on_delivery",
        },
        headers={**res2_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert o2.status_code == 201

    # History & detail scoping
    mine = client.get("/orders/mine", headers=res1_headers)
    assert mine.status_code == 200
    assert len(mine.json()["items"]) == 1

    assert client.get(f"/orders/{order_id}", headers=res2_headers).status_code == 404
    assert client.get(f"/orders/{order_id}", headers=sec_headers).status_code == 200

    society_orders = client.get("/orders/society?sort=wing", headers=sec_headers)
    assert society_orders.status_code == 200
    wings = [o["wing_no"] for o in society_orders.json()["items"]]
    assert wings == ["A", "B"]


def test_complaint_photos_use_cloudinary_when_configured(client_and_db, monkeypatch) -> None:
    from app.core.config import settings
    from app.services import complaint_service

    client, fake_db = client_and_db
    res1_headers = {"Authorization": f"Bearer {_login(client, '9000000002')['access_token']}"}
    res2_headers = {"Authorization": f"Bearer {_login(client, '9000000003')['access_token']}"}

    monkeypatch.setattr(settings, "CLOUDINARY_URL", "cloudinary://123456:secret@demo")

    captured: dict = {}

    async def fake_upload(payload: bytes, *, folder: str, content_type: str = "image/jpeg", filename: str = "photo.jpg") -> dict[str, str]:
        captured["payload"] = payload
        captured["folder"] = folder
        captured["content_type"] = content_type
        return {
            "secure_url": "https://res.cloudinary.com/demo/image/upload/v1/onebasket/test.jpg",
            "public_id": "onebasket/test",
        }

    async def fake_fetch(url: str) -> bytes:
        captured["fetched_url"] = url
        return b"\xff\xd8\xff\xe0cloudinary-bytes"

    monkeypatch.setattr(complaint_service, "upload_image_bytes", fake_upload)
    monkeypatch.setattr(complaint_service, "fetch_image_bytes", fake_fetch)

    presign = client.post("/complaints/photos", json={"content_type": "image/jpeg"}, headers=res1_headers)
    assert presign.status_code == 201
    upload_url = presign.json()["upload_url"]
    photo_key = presign.json()["key"]

    put_res = client.put(upload_url, content=b"\xff\xd8\xff\xe0raw-jpeg", headers={"Content-Type": "image/jpeg"})
    assert put_res.status_code == 204
    assert captured["payload"] == b"\xff\xd8\xff\xe0raw-jpeg"
    assert captured["folder"].startswith("onebasket/complaints/")

    photo_doc = fake_db["complaint_photos"].docs[-1]
    assert photo_doc["cloudinary_url"] == "https://res.cloudinary.com/demo/image/upload/v1/onebasket/test.jpg"
    assert photo_doc["data"] is None

    submitted = client.post(
        "/complaints/submissions",
        json={"text": "[plumbing] Cloudinary pipe photo", "photos": [photo_key]},
        headers=res1_headers,
    )
    assert submitted.status_code == 201

    get_res = client.get(submitted.json()["photos"][0], headers=res1_headers)
    assert get_res.status_code == 200
    assert get_res.content == b"\xff\xd8\xff\xe0cloudinary-bytes"
    assert captured["fetched_url"] == "https://res.cloudinary.com/demo/image/upload/v1/onebasket/test.jpg"

    assert client.get(submitted.json()["photos"][0], headers=res2_headers).status_code == 404
