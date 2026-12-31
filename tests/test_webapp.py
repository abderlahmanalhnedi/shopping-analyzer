"""Tests for the web app: Firefox cookies, jobs and the password login."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lz4.block

from webapp import jobs, login_server, paths
from webapp.firefox import lidl_session


class FirefoxCookies(unittest.TestCase):
    def test_reads_wal_and_session_cookies_of_lidl_only(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = Path(temp)
            con = sqlite3.connect(profile / "cookies.sqlite")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("CREATE TABLE moz_cookies (host, path, name, value, isSecure)")
            con.execute("INSERT INTO moz_cookies VALUES ('.lidl.de','/','a','1',1),('.notlidl.de','/','x','1',1)")
            con.commit()  # still open, so the rows are only in the write-ahead log
            (profile / "sessionstore-backups").mkdir()
            data = {"cookies": [{"host": "www.lidl.de", "path": "/", "name": "b", "value": "2", "secure": True}]}
            (profile / "sessionstore-backups" / "recovery.jsonlz4").write_bytes(
                b"mozLz40\0" + lz4.block.compress(json.dumps(data).encode())
            )
            session = lidl_session(profile)
            con.close()
        self.assertEqual({c.name: c.value for c in session.cookies}, {"a": "1", "b": "2"})


class WithState(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        state = Path(temp.name)
        for name, file in {
            "STATE_DIR": "", "FIREFOX_PROFILE": "profile", "STATUS_FILE": "status.json",
            "LOG_FILE": "job.log", "LOCK_FILE": "job.lock", "PASSWORD_FILE": "password.json",
        }.items():
            patch = mock.patch.object(paths, name, state / file)
            patch.start()
            self.addCleanup(patch.stop)


class Jobs(WithState):
    def test_without_login_asks_for_it(self):
        self.assertFalse(jobs.run("auto"))
        status = jobs.read_status()
        self.assertEqual((status["state"], status["login_needed"]), ("failed", True))

    def test_only_one_job_at_a_time(self):
        with jobs.job_lock() as free:
            self.assertTrue(free)
            self.assertTrue(jobs.is_running())
            self.assertFalse(jobs.run("auto"))
        self.assertFalse(jobs.is_running())


class Login(WithState):
    def test_password_can_only_be_set_once(self):
        self.assertFalse(login_server.check_password(""))
        self.assertFalse(login_server.valid_token("9999999999.x"))
        self.assertTrue(login_server.set_password("richtig-lang"))
        self.assertFalse(login_server.set_password("anderes-passwort"))
        self.assertTrue(login_server.check_password("richtig-lang"))
        self.assertFalse(login_server.check_password("anderes-passwort"))

    def test_token_cannot_be_changed_and_expires(self):
        login_server.set_password("richtig-lang")
        token = login_server.new_token()
        self.assertTrue(login_server.valid_token(token))
        self.assertFalse(login_server.valid_token("9" + token))
        self.assertFalse(login_server.valid_token(""))
        with mock.patch.object(login_server, "SESSION_SECONDS", -1):
            self.assertFalse(login_server.valid_token(login_server.new_token()))


if __name__ == "__main__":
    unittest.main()
