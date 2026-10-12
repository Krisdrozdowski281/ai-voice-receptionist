"""Explicit storage configuration; no credential reads or startup connections.

Driver imports are lazy. Installation, server choice and production setup remain
owner-approved steps. PostgreSQL takes an explicit address to avoid DNS lookup;
these settings do not promise a hard end-to-end deadline for blocking threads.
"""
from __future__ import annotations

import importlib
import ipaddress
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import SecretStr


class StorageUnavailable(Exception):
    """Sanitized driver/connect failure, without connection strings or secrets."""


def _endpoint(host: str, port: int, tls: bool, ca_file: str | None) -> None:
    if not isinstance(host, str) or not host or host != host.strip() or len(host) > 253:
        raise ValueError("an explicit single host is required")
    try:
        address = ipaddress.ip_address(host)
        local = address.is_loopback
    except ValueError:
        if not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part) for part in host.split(".")):
            raise ValueError("a single hostname or IP address is required") from None
        local = host.lower() == "localhost"
    if type(port) is not int or not 1 <= port <= 65535 or type(tls) is not bool:
        raise ValueError("valid explicit port and TLS mode required")
    if not tls and not local:
        raise ValueError("TLS may be disabled only for an explicitly selected loopback host")
    if tls:
        if not isinstance(ca_file, str) or not ca_file.strip() or any(ord(c) < 32 for c in ca_file):
            raise ValueError("an explicit CA file is required for TLS")
    elif ca_file is not None:
        raise ValueError("CA file requires TLS")


def _secret(value: SecretStr) -> None:
    if not isinstance(value, SecretStr) or not value.get_secret_value():
        raise ValueError("explicit nonempty protected storage credentials required")


@dataclass(frozen=True)
class PostgresSettings:
    host: str = field(repr=False)
    address: str = field(repr=False)
    port: int
    database: str = field(repr=False)
    username: SecretStr = field(repr=False)
    password: SecretStr = field(repr=False)
    tls: bool
    ca_file: str | None = field(default=None, repr=False)

    def __post_init__(self):
        _endpoint(self.host, self.port, self.tls, self.ca_file)
        try:
            if not isinstance(self.address, str):
                raise ValueError()
            address = ipaddress.ip_address(self.address)
        except (ValueError, TypeError):
            raise ValueError("an explicit PostgreSQL IP address is required") from None
        if not self.tls and not address.is_loopback:
            raise ValueError("non-TLS PostgreSQL address must be loopback")
        if not isinstance(self.database, str) or not self.database.strip() or any(ord(c) < 32 for c in self.database):
            raise ValueError("an explicit database name is required")
        _secret(self.username)
        _secret(self.password)


@dataclass(frozen=True)
class RedisSettings:
    host: str = field(repr=False)
    port: int
    database: int
    username: SecretStr = field(repr=False)
    password: SecretStr = field(repr=False)
    tls: bool
    ca_file: str | None = field(default=None, repr=False)

    def __post_init__(self):
        _endpoint(self.host, self.port, self.tls, self.ca_file)
        if type(self.database) is not int or self.database < 0:
            raise ValueError("an explicit nonnegative Redis database index is required")
        _secret(self.username)
        _secret(self.password)


class PostgresConnectionFactory:
    """Fresh DB-API transactions, finite server waits and no automatic retries."""
    def __init__(self, settings: PostgresSettings, *, connect: Callable[..., Any] | None = None):
        if not isinstance(settings, PostgresSettings):
            raise ValueError("explicit PostgreSQL settings required")
        settings.__post_init__()
        if connect is not None and not callable(connect):
            raise ValueError("connect must be callable")
        self._settings, self._connect = settings, connect

    def __call__(self):
        settings = self._settings
        settings.__post_init__()
        connection = None
        try:
            # Inspect names only, never values. Reject libpq environment
            # overrides rather than reading credentials or mutating host state.
            if any(name.upper().startswith("PG") for name in os.environ):
                raise ValueError("libpq environment overrides require host review")
            connect = self._connect or importlib.import_module("psycopg").connect
            connection = connect(
                host=settings.host, hostaddr=settings.address, port=settings.port, dbname=settings.database,
                user=settings.username.get_secret_value(), password=settings.password.get_secret_value(),
                sslmode="verify-full" if settings.tls else "disable",
                sslrootcert=settings.ca_file or "", connect_timeout=2, autocommit=False,
                options="-c statement_timeout=1500 -c lock_timeout=500 -c idle_in_transaction_session_timeout=5000",
            )
            if connection.autocommit is not False:
                raise ValueError("transactional connection required")
            return connection
        except Exception:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass
            raise StorageUnavailable() from None


def build_redis_client(settings: RedisSettings):
    """Construct an async client without connecting; host must close via aclose.

    A command gets one attempt, 1.5s socket/connect timeouts and at most 16
    connections. No periodic health checks, URL overrides or implicit ping.
    """
    if not isinstance(settings, RedisSettings):
        raise ValueError("explicit Redis settings required")
    settings.__post_init__()
    try:
        driver = importlib.import_module("redis.asyncio")
        retry = importlib.import_module("redis.asyncio.retry").Retry
        no_backoff = importlib.import_module("redis.backoff").NoBackoff
        options = dict(
            host=settings.host, port=settings.port, db=settings.database,
            username=settings.username.get_secret_value(), password=settings.password.get_secret_value(),
            socket_timeout=1.5, socket_connect_timeout=1.5,
            max_connections=16, decode_responses=False, health_check_interval=0,
            retry=retry(no_backoff(), 0), retry_on_error=[], ssl=settings.tls,
        )
        if settings.tls:
            options.update(ssl_ca_certs=settings.ca_file, ssl_cert_reqs="required", ssl_check_hostname=True)
        return driver.Redis(**options)
    except Exception:
        raise StorageUnavailable() from None
