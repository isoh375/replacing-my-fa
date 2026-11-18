import json
from datetime import date

import pytest
from cryptography.fernet import Fernet

from fa import store


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "LEGACY_PATH", tmp_path / "my_plan.json")
    return lambda key=None: store.SqlStore(f"sqlite:///{(tmp_path / 'app.db').as_posix()}", key)


def test_new_user_gets_an_empty_plan(db):
    assert db().load("google:1") == store.empty()


def test_plans_are_kept_apart_per_user(db):
    s = db()
    alice, bob = store.sample(date(2026, 11, 1)), store.empty()
    bob["profile"]["age"] = 50
    s.save("google:alice", alice)
    s.save("google:bob", bob)
    assert s.load("google:alice")["goals"] == alice["goals"]
    assert s.load("google:bob")["profile"]["age"] == 50


def test_saving_again_replaces_the_plan(db):
    s = db()
    plan = store.empty()
    s.save("u", plan)
    plan["profile"]["age"] = 41
    s.save("u", plan)
    assert s.load("u")["profile"]["age"] == 41


def test_delete_removes_a_signed_in_users_plan(db):
    s = db()
    s.save("google:1", store.sample(date(2026, 11, 1)))
    s.delete("google:1")
    assert s.load("google:1") == store.empty()


def test_old_single_user_file_is_imported_once(db):
    legacy = store.sample(date(2026, 11, 1))
    store.LEGACY_PATH.write_text(json.dumps(legacy))
    s = db()
    assert s.load(store.LOCAL_USER)["goals"] == legacy["goals"]
    assert store.LEGACY_PATH.exists()                      # the file is left alone
    s.delete(store.LOCAL_USER)                             # "Start again"
    assert s.load(store.LOCAL_USER)["goals"] == []         # not imported a second time


def test_encrypted_plans_are_unreadable_without_the_key(db, tmp_path):
    key = Fernet.generate_key().decode()
    s = db(key)
    s.save("u", store.sample(date(2026, 11, 1)))
    raw = (tmp_path / "app.db").read_bytes()
    assert b"cash_savings" not in raw
    assert s.load("u")["profile"]["cash_savings"] == 24_000
    with pytest.raises(RuntimeError):
        db().load("u")


def test_postgres_connections_are_encrypted_unless_local():
    import ssl
    assert store.ssl_context("postgresql://u:p@localhost/db") is None
    remote = store.ssl_context("postgresql://u:p@db.example.com:6543/postgres")
    assert remote is not None and remote.verify_mode == ssl.CERT_NONE
    strict = store.ssl_context("postgresql://u:p@db.example.com/postgres?sslmode=verify-full")
    assert strict.verify_mode == ssl.CERT_REQUIRED and strict.check_hostname
    assert store.ssl_context("postgresql://u:p@db.example.com/x?sslmode=disable") is None


def test_memory_store_when_disk_is_off(monkeypatch):
    monkeypatch.setenv("FA_NO_DISK", "1")
    s = store.open_store()
    assert s.where is None
    s.save("u", store.empty())
    assert s.load("u") == store.empty()
