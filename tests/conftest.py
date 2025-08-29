import pytest
import os
from django.conf import settings
from django.test import override_settings
from unittest.mock import Mock


@pytest.fixture(scope="session", autouse=True)
def django_db_setup():
    """Set up test database configuration."""
    settings.DATABASES["default"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }


@pytest.fixture(autouse=True)
def enable_db_access_for_all_tests(db):
    """Enable database access for all tests by default."""
    pass


@pytest.fixture
def mock_settings():
    """Override settings for mock mode testing."""
    with override_settings(
        CONTROLLER_MODE="MOCK",
        CONTROLLER_POLL_RATE_S=0.1,
        TEMP_POLL_RATE_S=0.05,
        HEARTBEAT_TIMEOUT_S=2.0,
        HEARTBEAT_WARN_S=1.0,
    ):
        yield


@pytest.fixture
def fake_can_bus():
    """Provide a mock CAN bus instance."""
    return Mock()


@pytest.fixture
def fake_uart_chain():
    """Provide a mock UART chain instance."""  
    return Mock()


@pytest.fixture
def fake_clock():
    """Provide a mock clock instance."""
    return Mock()


@pytest.fixture
def fake_drivers(fake_can_bus, fake_uart_chain, fake_clock):
    """Provide all fake drivers together."""
    return {
        'can_bus': fake_can_bus,
        'uart_chain': fake_uart_chain, 
        'clock': fake_clock
    }


def pytest_configure(config):
    """Configure pytest markers."""
    config.addinivalue_line("markers", "mock: tests using fake drivers (default)")
    config.addinivalue_line("markers", "rpi: hardware tests for Raspberry Pi")
    config.addinivalue_line("markers", "service: service layer tests")
    config.addinivalue_line("markers", "view: view/endpoint tests")
