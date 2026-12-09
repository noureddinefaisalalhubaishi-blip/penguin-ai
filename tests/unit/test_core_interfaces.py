"""A component satisfies a protocol by its shape, not by inheritance."""

from core import Clock, ClockLike, Engine, Event, EventBus, EventKind, EventSink, ModelProvider, Store


class MemoryStore:
    def __init__(self):
        self._values: dict[str, object] = {}

    def get(self, key):
        return self._values.get(key)

    def put(self, key, value):
        self._values[key] = value

    def delete(self, key):
        return self._values.pop(key, None) is not None


class EchoEngine:
    def run(self, name, arguments):
        return {"name": name, "arguments": dict(arguments)}


class StubProvider:
    @property
    def name(self):
        return "stub"

    def complete(self, prompt):
        return f"echo: {prompt}"


class Sink:
    def __init__(self):
        self.seen = []

    def publish(self, event):
        self.seen.append(event)


def test_a_store_shape_is_a_store():
    store = MemoryStore()
    assert isinstance(store, Store)
    store.put("k", 1)
    assert store.get("k") == 1
    assert store.delete("k") is True
    assert store.get("k") is None


def test_an_engine_shape_is_an_engine():
    engine = EchoEngine()
    assert isinstance(engine, Engine)
    assert engine.run("read", {"path": "a"})["name"] == "read"


def test_a_provider_shape_is_a_model_provider():
    provider = StubProvider()
    assert isinstance(provider, ModelProvider)
    assert provider.name == "stub"
    assert provider.complete("hi") == "echo: hi"


def test_an_event_sink_shape_is_an_event_sink():
    sink = Sink()
    assert isinstance(sink, EventSink)
    sink.publish(Event(kind=EventKind.PLAN, name="plan.ready"))
    assert len(sink.seen) == 1


def test_the_real_bus_is_an_event_sink():
    assert isinstance(EventBus(), EventSink)


def test_the_real_clock_is_clock_like():
    assert isinstance(Clock(), ClockLike)


def test_an_object_without_the_methods_is_not_a_store():
    assert not isinstance(object(), Store)


def test_an_object_without_run_is_not_an_engine():
    assert not isinstance(MemoryStore(), Engine)


def test_an_object_without_complete_is_not_a_provider():
    assert not isinstance(MemoryStore(), ModelProvider)


def test_an_object_without_publish_is_not_a_sink():
    assert not isinstance(MemoryStore(), EventSink)
