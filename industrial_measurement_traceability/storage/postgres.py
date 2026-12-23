"""PostgreSQL DB-API integration boundary; deliberately performs no migration.

A validated schema and repository implementations must be injected by the
integrating application. No psycopg dependency is imported or required here.
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Mapping


class PostgresTargetNotValidated(RuntimeError):
    """Raised before any database connection when the target is unapproved."""


class PostgresDBAPIAdapter:
    REPOSITORIES = frozenset({
        "measurements", "trace_events", "executions", "receipts", "idempotency",
    })

    def __init__(self, connection_factory: Callable[[], Any], *,
                 target_schema: str, target_schema_validated: bool = False,
                 repositories: Mapping[str, Any] | None = None) -> None:
        if not target_schema_validated:
            raise PostgresTargetNotValidated(
                "PostgreSQL target schema is not formally validated; no connection "
                "or write is permitted. Validate the target and explicitly inject "
                "a DB-API connection factory and repository bindings first."
            )
        if not isinstance(target_schema, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target_schema):
            raise ValueError("target_schema must be a single SQL identifier.")
        if not callable(connection_factory):
            raise TypeError("A DB-API connection_factory is required.")
        if repositories is None or set(repositories) != self.REPOSITORIES:
            raise ValueError("All five validated PostgreSQL repository bindings are required.")
        self.target_schema = target_schema
        self._connection_factory = connection_factory
        self.repositories = dict(repositories)

    @contextmanager
    def connection(self) -> Iterator[Any]:
        """Open one injected DB-API connection; no global driver is assumed."""
        connection = self._connection_factory()
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Commit on success and roll back on every exception."""
        with self.connection() as connection:
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def repository(self, name: str) -> Any:
        """Return the explicitly supplied implementation of a repository contract."""
        if name not in self.REPOSITORIES:
            raise KeyError(f"Unknown IMT repository contract: {name}")
        return self.repositories[name]

    def __getattr__(self, operation: str) -> Any:
        """Expose an operation implemented by one of the injected repositories.

        This lets the common IMT service consume the aggregate storage contract
        while keeping all schema-specific SQL in the approved bindings.
        """
        repositories = self.__dict__.get("repositories", {})
        for implementation in repositories.values():
            try:
                return getattr(implementation, operation)
            except AttributeError:
                continue
        raise AttributeError(f"No injected PostgreSQL repository implements {operation!r}.")
