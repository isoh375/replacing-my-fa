from datetime import date, datetime, timedelta, timezone

import pytest

from fa import accounts, store


@pytest.fixture(params=["memory", "sqlite"])
def db(request, tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "_throttle", accounts._Throttle())
    if request.param == "memory":
        return store.MemoryStore()
    monkeypatch.setattr(store, "LEGACY_PATH", tmp_path / "my_plan.json")
    return store.SqlStore(f"sqlite:///{(tmp_path / 'app.db').as_posix()}")


def test_passwords_are_hashed_with_a_salt():
    one, two = accounts.hash_password("correct horse"), accounts.hash_password("correct horse")
    assert one != two and "correct horse" not in one and one.startswith("scrypt$")
    assert accounts.check_password("correct horse", one)
    assert not accounts.check_password("correct horsf", one)
    assert not accounts.check_password("anything", "not a hash")


def test_sign_up_checks_the_details(db):
    for email, password in [("not-an-email", "longenough"), ("a@b.sg", "short"),
                            ("me@example.com", "me@example.com"), ("a@b.sg", "x" * 300)]:
        with pytest.raises(accounts.AccountError):
            accounts.sign_up(db, email, password)
    user = accounts.sign_up(db, " Me@Example.com", "longenough")
    assert user.startswith("user:")
    with pytest.raises(accounts.AccountError, match="already"):
        accounts.sign_up(db, "me@example.com", "different one")


def test_sign_in_and_sessions(db):
    user = accounts.sign_up(db, "me@example.com", "longenough")
    assert accounts.sign_in(db, "ME@example.com", "longenough") == user
    with pytest.raises(accounts.AccountError):
        accounts.sign_in(db, "me@example.com", "wrong password")
    with pytest.raises(accounts.AccountError):
        accounts.sign_in(db, "nobody@example.com", "longenough")

    token = accounts.new_session(db, user)
    assert accounts.user_for(db, token) == user
    assert accounts.user_for(db, token + "x") is None and accounts.user_for(db, None) is None
    accounts.sign_out(db, token)
    assert accounts.user_for(db, token) is None


def test_expired_sessions_are_refused(db):
    user = accounts.sign_up(db, "me@example.com", "longenough")
    old = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    db.add_session(accounts._token_hash("old-token"), user, old)
    assert accounts.user_for(db, "old-token") is None
    assert db.session(accounts._token_hash("old-token")) is None   # and cleared away


def test_repeated_wrong_passwords_lock_the_email(db):
    accounts.sign_up(db, "me@example.com", "longenough")
    for _ in range(accounts.MAX_TRIES):
        with pytest.raises(accounts.AccountError, match="don't match"):
            accounts.sign_in(db, "me@example.com", "guess guess")
    with pytest.raises(accounts.AccountError, match="Too many"):
        accounts.sign_in(db, "me@example.com", "longenough")    # even the right one, for now


def test_deleting_an_account(db):
    user = accounts.sign_up(db, "me@example.com", "longenough")
    token = accounts.new_session(db, user)
    db.save(user, store.sample(date(2026, 11, 1)))
    db.delete_account(user)
    assert db.load(user) == store.empty()
    assert accounts.user_for(db, token) is None
    assert db.user_by_email("me@example.com") is None
    accounts.sign_up(db, "me@example.com", "longenough")        # the email is free again


def test_only_the_token_hash_is_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "LEGACY_PATH", tmp_path / "my_plan.json")
    path = tmp_path / "app.db"
    db = store.SqlStore(f"sqlite:///{path.as_posix()}")
    user = accounts.sign_up(db, "me@example.com", "longenough")
    token = accounts.new_session(db, user)
    raw = path.read_bytes()
    assert token.encode() not in raw and b"longenough" not in raw


def test_switch(monkeypatch):
    monkeypatch.delenv("FA_ACCOUNTS", raising=False)
    assert not accounts.enabled()
    monkeypatch.setenv("FA_ACCOUNTS", "1")
    assert accounts.enabled()
