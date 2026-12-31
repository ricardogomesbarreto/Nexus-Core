"""Recover between PostgreSQL operations without replaying transactions."""

import psycopg


def reconnect_if_closed(connection, connect):
    # An explicit lifecycle close clears the reference and must stay closed.
    if getattr(connection, "closed", False) is True:
        return connect()
    return connection


def rollback_or_close(connection):
    """Preserve the original error even when the server vanished at commit."""
    try:
        connection.rollback()
    except psycopg.Error:
        connection.close()
