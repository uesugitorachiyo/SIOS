"""Synthetic authentication messages only. No database or socket is opened."""

import struct
import unittest
from unittest.mock import Mock

from aios.macos_hindsight.pg_wire_candidate import PgConnection, PgProtocolError


class PgAuthTests(unittest.TestCase):
    def test_md5_refused_without_sending_a_response(self):
        for secure in (False, True):
            with self.subTest(secure=secure):
                connection = Mock(spec=PgConnection)
                connection._read.side_effect = [
                    (b'R', struct.pack('!I', 5) + b'test'),
                    (b'R', struct.pack('!I', 0)),
                ]
                with self.assertRaisesRegex(PgProtocolError, 'md5_password_refused'):
                    PgConnection._authenticate(connection, 'fixture', 'synthetic', secure)
                connection._send.assert_not_called()
                connection._scram.assert_not_called()

    def test_scram_sha256_still_selected(self):
        connection = Mock(spec=PgConnection)
        connection._read.return_value = (b'R', struct.pack('!I', 10) + b'SCRAM-SHA-256\0\0')
        PgConnection._authenticate(connection, 'fixture', 'synthetic', secure=True)
        connection._scram.assert_called_once_with('synthetic')
