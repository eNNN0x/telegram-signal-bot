import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from pathlib import Path


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    import database.db as db_module
    db_module.DB_PATH = tmp_path / "test.db"
    import database.signals_repo as sr
    import database.subscribers_repo as subr
    db_module.init_db()
    yield
    if db_module.DB_PATH.exists():
        db_module.DB_PATH.unlink()


class TestSignalsRepo:
    def _make_signal(self, **kwargs):
        from database.signals_repo import Signal
        defaults = dict(
            pair="BTCUSDT", direction="LONG", entry=42000,
            stop_loss=41000, take_profit_1=43500
        )
        defaults.update(kwargs)
        return Signal(**defaults)

    def test_create_and_get_signal(self):
        from database.signals_repo import create_signal, get_signal
        s = self._make_signal()
        sid = create_signal(s)
        assert sid > 0
        result = get_signal(sid)
        assert result is not None
        assert result["pair"] == "BTCUSDT"
        assert result["entry"] == 42000.0

    def test_get_active_signals(self):
        from database.signals_repo import create_signal, get_active_signals
        create_signal(self._make_signal(pair="BTCUSDT"))
        create_signal(self._make_signal(pair="ETHUSDT"))
        actives = get_active_signals()
        assert len(actives) == 2

    def test_close_signal_with_pnl_long(self):
        from database.signals_repo import create_signal, close_signal_with_pnl, get_signal
        sid = create_signal(self._make_signal(entry=40000))
        pnl = close_signal_with_pnl(sid, 42000)
        assert pnl == pytest.approx(5.0, rel=1e-2)
        result = get_signal(sid)
        assert result["pnl_percent"] == pytest.approx(5.0, rel=1e-2)
        assert result["status"] == "CLOSED"

    def test_close_signal_with_pnl_short(self):
        from database.signals_repo import create_signal, close_signal_with_pnl
        sid = create_signal(self._make_signal(direction="SHORT", entry=40000, stop_loss=42000, take_profit_1=36000))
        pnl = close_signal_with_pnl(sid, 38000)
        assert pnl == pytest.approx(5.0, rel=1e-2)

    def test_leveraged_close(self):
        from database.signals_repo import create_signal, close_signal_with_pnl
        sid = create_signal(self._make_signal(entry=40000, leverage=10))
        pnl = close_signal_with_pnl(sid, 42000)
        assert pnl == pytest.approx(50.0, rel=1e-2)

    def test_performance_stats(self):
        from database.signals_repo import create_signal, close_signal_with_pnl, get_performance_stats
        s1 = create_signal(self._make_signal(entry=40000))
        s2 = create_signal(self._make_signal(entry=40000))
        close_signal_with_pnl(s1, 42000)
        close_signal_with_pnl(s2, 38000)
        stats = get_performance_stats()
        assert stats["overall"]["total"] == 2
        assert stats["overall"]["wins"] == 1
        assert stats["overall"]["losses"] == 1

    def test_signal_history(self):
        from database.signals_repo import create_signal, update_signal_status, get_signal_history
        sid = create_signal(self._make_signal())
        update_signal_status(sid, "TP1_HIT", 43500.0)
        history = get_signal_history(sid)
        assert len(history) >= 2
        types = [h["update_type"] for h in history]
        assert "CREATED" in types
        assert "TP1_HIT" in types


class TestSubscribersRepo:
    def test_add_subscriber(self):
        from database.subscribers_repo import add_subscriber, get_subscriber
        result = add_subscriber(12345, "testuser", "Test")
        assert result is True
        sub = get_subscriber(12345)
        assert sub is not None
        assert sub["username"] == "testuser"

    def test_add_duplicate_subscriber(self):
        from database.subscribers_repo import add_subscriber
        add_subscriber(12345, "testuser", "Test")
        result = add_subscriber(12345, "testuser", "Test")
        assert result is False

    def test_remove_subscriber(self):
        from database.subscribers_repo import add_subscriber, remove_subscriber, get_subscriber
        add_subscriber(12345, "testuser", "Test")
        remove_subscriber(12345)
        sub = get_subscriber(12345)
        assert sub["is_active"] == 0

    def test_resubscribe(self):
        from database.subscribers_repo import add_subscriber, remove_subscriber
        add_subscriber(12345, "testuser", "Test")
        remove_subscriber(12345)
        result = add_subscriber(12345, "testuser", "Test")
        assert result is True

    def test_get_active_subscribers(self):
        from database.subscribers_repo import add_subscriber, remove_subscriber, get_active_subscribers
        add_subscriber(1, "a", "A")
        add_subscriber(2, "b", "B")
        add_subscriber(3, "c", "C")
        remove_subscriber(2)
        subs = get_active_subscribers()
        ids = [s["user_id"] for s in subs]
        assert 1 in ids
        assert 3 in ids
        assert 2 not in ids
