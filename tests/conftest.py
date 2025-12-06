
import pytest


@pytest.fixture(scope="session")
def event_loop():
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
def vcr_config():
    return {
        "filter_headers": ["authorization", "x-goog-api-key"],
        "ignore_localhost": True,
    }



