from penguin.storage import SCHEMA_VERSION, Database


def test_migrations_reach_the_current_version(tmp_path):
    db = Database(tmp_path / "penguin.db")
    assert db.version() == SCHEMA_VERSION
    assert {"meta", "conversation", "message", "audit_log"} <= set(db.table_names())
    db.close()


def test_migrating_twice_is_safe(tmp_path):
    path = tmp_path / "penguin.db"
    Database(path).close()
    again = Database(path)
    assert again.version() == SCHEMA_VERSION
    again.close()


def test_health_reports_a_writable_database(tmp_path):
    db = Database(tmp_path / "penguin.db")
    health = db.health()
    assert health["writable"] is True
    assert health["schema_version"] == SCHEMA_VERSION
    db.close()
