"""Configuration tests with mock drivers, not actual storage acceptance."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pydantic import SecretStr

from app.storage_clients import (
    PostgresSettings, RedisSettings, PostgresConnectionFactory,
    StorageUnavailable, build_redis_client,
)


def postgres(**overrides):
    return PostgresSettings(**(dict(host="localhost", address="127.0.0.1", port=5432, database="pilot",
                                   username=SecretStr("test-user"), password=SecretStr("test-password"), tls=False) | overrides))


def redis(**overrides):
    return RedisSettings(**(dict(host="localhost", port=6379, database=0,
                                username=SecretStr("test-user"), password=SecretStr("test-password"), tls=False) | overrides))


class StorageClientTests(unittest.TestCase):
    def test_settings_and_factory_do_not_import_connect_or_expose_secrets(self):
        connect = MagicMock()
        with patch("app.storage_clients.importlib.import_module") as load:
            config = postgres()
            factory = PostgresConnectionFactory(config, connect=connect)
            load.assert_not_called()
        connect.assert_not_called()
        for value in ("test-user", "test-password", "pilot", "localhost"):
            self.assertNotIn(value, repr(config))
        self.assertNotIn("test-password", repr(factory))
        self.assertNotIn("test-password", repr(redis()))

    def test_single_hosts_ports_and_remote_tls_are_enforced(self):
        for host in ("", " localhost", "a,b", "redis://localhost", "foo/path", "a\n", "a?socket_timeout=0"):
            for constructor in (postgres, redis):
                with self.subTest(host=host, constructor=constructor), self.assertRaises(ValueError):
                    constructor(host=host)
        for port in (True, 0, 65536, "5432"):
            with self.subTest(port=port), self.assertRaises(ValueError):
                postgres(port=port)
        for constructor in (postgres, redis):
            with self.assertRaises(ValueError):
                constructor(host="storage.example", tls=False)
            with self.assertRaises(ValueError):
                constructor(host="storage.example", tls=True)
        with self.assertRaises(ValueError):
            postgres(address="192.0.2.1")

    def test_credential_database_and_explicit_address_validation(self):
        for constructor in (postgres, redis):
            for value in (None, "plain", SecretStr("")):
                with self.subTest(value=type(value), constructor=constructor), self.assertRaises(ValueError):
                    constructor(password=value)
        for value in ("", None, True, 1, "multiple,addresses", "hostname"):
            with self.subTest(address=value), self.assertRaises(ValueError):
                postgres(address=value, tls=True, ca_file="approved-ca.pem")
        for value in (None, "", "\n"):
            with self.assertRaises(ValueError):
                postgres(database=value)
        for value in (True, -1, "0"):
            with self.assertRaises(ValueError):
                redis(database=value)

    def test_postgres_passes_fixed_transaction_timeout_and_address_settings(self):
        connection = MagicMock(autocommit=False)
        connect = MagicMock(return_value=connection)
        factory = PostgresConnectionFactory(postgres(), connect=connect)
        with patch.dict(os.environ, {}, clear=True):
            self.assertIs(factory(), connection)
        options = connect.call_args.kwargs
        self.assertEqual(options["hostaddr"], "127.0.0.1")
        self.assertEqual(options["connect_timeout"], 2)
        self.assertIs(options["autocommit"], False)
        self.assertEqual(options["sslmode"], "disable")
        self.assertIn("statement_timeout=1500", options["options"])
        self.assertIn("lock_timeout=500", options["options"])
        connect.assert_called_once()

    def test_remote_postgres_uses_verified_hostname_and_explicit_ca(self):
        connect = MagicMock(return_value=MagicMock(autocommit=False))
        settings = postgres(host="storage.example", address="192.0.2.1", tls=True, ca_file="approved-ca.pem")
        with patch.dict(os.environ, {}, clear=True):
            PostgresConnectionFactory(settings, connect=connect)()
        self.assertEqual(connect.call_args.kwargs["sslmode"], "verify-full")
        self.assertEqual(connect.call_args.kwargs["sslrootcert"], "approved-ca.pem")

    def test_postgres_driver_or_connection_failure_is_sanitized_without_retry(self):
        connect = MagicMock(side_effect=RuntimeError("test-password"))
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(StorageUnavailable) as caught:
            PostgresConnectionFactory(postgres(), connect=connect)()
        self.assertEqual(str(caught.exception), "")
        connect.assert_called_once()
        with patch.dict(os.environ, {}, clear=True), patch("app.storage_clients.importlib.import_module", side_effect=ImportError("private")):
            with self.assertRaises(StorageUnavailable):
                PostgresConnectionFactory(postgres())()

    def test_libpq_environment_override_is_rejected_before_connect(self):
        connect = MagicMock()
        with patch.dict(os.environ, {"PGHOSTADDR": "private-unselected-host"}, clear=True):
            with self.assertRaises(StorageUnavailable):
                PostgresConnectionFactory(postgres(), connect=connect)()
        connect.assert_not_called()

    def test_autocommit_and_cleanup_failure_are_sanitized(self):
        connection = MagicMock(autocommit=True)
        connection.close.side_effect = RuntimeError("test-password")
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(StorageUnavailable):
            PostgresConnectionFactory(postgres(), connect=MagicMock(return_value=connection))()
        connection.close.assert_called_once()

    def test_mutated_config_is_revalidated_before_io(self):
        config = postgres()
        connect = MagicMock()
        factory = PostgresConnectionFactory(config, connect=connect)
        object.__setattr__(config, "host", "remote-unapproved.example")
        with self.assertRaises(ValueError):
            factory()
        connect.assert_not_called()

    def test_redis_configuration_disables_retries_and_background_ping(self):
        client = MagicMock()
        retry = MagicMock()
        backoff = MagicMock()
        modules = {"redis.asyncio": SimpleNamespace(Redis=client),
                   "redis.asyncio.retry": SimpleNamespace(Retry=retry),
                   "redis.backoff": SimpleNamespace(NoBackoff=backoff)}
        with patch("app.storage_clients.importlib.import_module", side_effect=modules.__getitem__):
            self.assertIs(build_redis_client(redis()), client.return_value)
        options = client.call_args.kwargs
        self.assertEqual(options["socket_timeout"], 1.5)
        self.assertEqual(options["socket_connect_timeout"], 1.5)
        self.assertEqual(options["max_connections"], 16)
        self.assertEqual(options["health_check_interval"], 0)
        self.assertEqual(options["retry_on_error"], [])
        retry.assert_called_once_with(backoff.return_value, 0)
        client.return_value.ping.assert_not_called()

    def test_redis_tls_and_import_failure(self):
        client = MagicMock()
        modules = {"redis.asyncio": SimpleNamespace(Redis=client),
                   "redis.asyncio.retry": SimpleNamespace(Retry=MagicMock()),
                   "redis.backoff": SimpleNamespace(NoBackoff=MagicMock())}
        with patch("app.storage_clients.importlib.import_module", side_effect=modules.__getitem__):
            build_redis_client(redis(host="storage.example", tls=True, ca_file="approved-ca.pem"))
        self.assertIs(client.call_args.kwargs["ssl_check_hostname"], True)
        self.assertEqual(client.call_args.kwargs["ssl_cert_reqs"], "required")
        with patch("app.storage_clients.importlib.import_module", side_effect=ImportError("private")):
            with self.assertRaises(StorageUnavailable) as caught:
                build_redis_client(redis())
        self.assertEqual(str(caught.exception), "")

    def test_wrong_settings_types_fail_before_driver_import(self):
        with patch("app.storage_clients.importlib.import_module") as load:
            with self.assertRaises(ValueError):
                build_redis_client({})
            with self.assertRaises(ValueError):
                PostgresConnectionFactory({})
            load.assert_not_called()
