"""Tests for Topic Search parameter defaults and cache lookup.

Covers the environment defaults (IIB_TOPIC_THRESHOLD /
IIB_TOPIC_MIN_CLUSTER_SIZE) with fallback for invalid values, their exposure
through /global_setting, and that a clustering job result is found again by
the cached endpoint for the same parameters.

Run from the repository root::

    python -m unittest discover -s tests/unit -p "test_topic_search_defaults.py"
"""
import asyncio
import os
import shutil
import tempfile
import time
import unittest

# scripts.iib.api reads its configuration while being imported, so these have
# to be in place before the import below. Fixed directory, wiped on import,
# like test_api_file_write (the app under test opens the database from a
# background thread).
_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_topic_search_defaults")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"
os.environ.pop("IIB_SECRET_KEY", None)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.iib import api as iib_api
from scripts.iib import organize_files
from scripts.iib import topic_cluster as tc
from scripts.iib.db.datamodel import DataBase

API = "/infinite_image_browsing"
DB_API = API + "/db"
_ENV_KEYS = ("IIB_TOPIC_THRESHOLD", "IIB_TOPIC_MIN_CLUSTER_SIZE")

# api.py bakes OPENAI_API_KEY into its module namespace while being imported;
# in a discover run another module may have imported it first with the variable
# unset. The route mount reads the globals when infinite_image_browsing_api
# runs, so set them here before creating the app. The job path only checks the
# credentials; the tests use empty folders and never send a request.
_saved_openai_api_key = iib_api.OPENAI_API_KEY
_saved_openai_base_url = iib_api.OPENAI_BASE_URL
iib_api.OPENAI_API_KEY = "test-key-not-used"
iib_api.OPENAI_BASE_URL = "http://127.0.0.1:9/v1"

_app = FastAPI()
iib_api.infinite_image_browsing_api(_app)
_client = TestClient(_app)


def tearDownModule():
    # the sqlite connection holds the database file open, so close it before
    # removing the tree, otherwise the cleanup silently leaves it behind
    conn = getattr(DataBase.local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
        try:
            del DataBase.local.conn
        except AttributeError:
            pass
    iib_api.OPENAI_API_KEY = _saved_openai_api_key
    iib_api.OPENAI_BASE_URL = _saved_openai_base_url
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


class _TopicSearchTestCase(unittest.TestCase):
    def setUp(self):
        # unittest discover imports every module first; another module may have
        # wiped the active database directory after its tests ran, so make sure
        # it exists again before the first connection is opened
        os.makedirs(os.path.dirname(DataBase.get_db_file_path()), exist_ok=True)
        self._saved_env = {k: os.environ.get(k) for k in _ENV_KEYS}

    def tearDown(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def set_env(self, threshold=None, min_cluster_size=None):
        for k in _ENV_KEYS:
            os.environ.pop(k, None)
        if threshold is not None:
            os.environ["IIB_TOPIC_THRESHOLD"] = threshold
        if min_cluster_size is not None:
            os.environ["IIB_TOPIC_MIN_CLUSTER_SIZE"] = min_cluster_size

    def get_global_setting(self):
        resp = _client.get(f"{API}/global_setting")
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()


class EnvDefaultTest(_TopicSearchTestCase):
    """The helpers read the environment on every call and fall back for junk."""

    def test_threshold_and_min_cluster_size_defaults(self):
        cases = [
            # (threshold env, min cluster env, expected threshold, expected min cluster)
            (None, None, 0.90, 2),
            ("0.75", "3", 0.75, 3),
            ("0.99", "1", 0.99, 1),
            ("0.5", "50", 0.5, 50),
            ("0.9", "100", 0.90, 50),  # above the input range -> cap
            ("abc", "xyz", 0.90, 2),
            ("", "", 0.90, 2),
            ("0.2", None, 0.5, 2),   # below the input range -> clamp
            ("1.5", None, 0.99, 2),  # above the input range -> clamp
            ("0.9", "0", 0.90, 2),   # below 1 -> fallback
            ("0.9", "-3", 0.90, 2),
            ("0.9", "2.5", 0.90, 2),  # not an integer -> fallback
            ("nan", None, 0.90, 2),   # parses but is not finite
            ("inf", None, 0.90, 2),
        ]
        for t_env, m_env, t_expected, m_expected in cases:
            with self.subTest(threshold=t_env, min_cluster_size=m_env):
                self.set_env(t_env, m_env)
                self.assertEqual(tc.topic_search_default_threshold(), t_expected)
                self.assertEqual(tc.topic_search_default_min_cluster_size(), m_expected)


class GlobalSettingDefaultsTest(_TopicSearchTestCase):
    """/global_setting exposes the environment defaults as topic_search_defaults."""

    def test_topic_search_defaults_follow_the_environment(self):
        cases = [
            (None, None, 0.90, 2),
            ("0.75", "5", 0.75, 5),
            ("abc", "0", 0.90, 2),
        ]
        for t_env, m_env, t_expected, m_expected in cases:
            with self.subTest(threshold=t_env, min_cluster_size=m_env):
                self.set_env(t_env, m_env)
                conf = self.get_global_setting()
                self.assertIn("topic_search_defaults", conf)
                self.assertEqual(
                    conf["topic_search_defaults"],
                    {"threshold": t_expected, "min_cluster_size": m_expected},
                )

    def test_topic_search_defaults_are_read_per_request(self):
        self.set_env("0.75")
        first = self.get_global_setting()["topic_search_defaults"]
        self.set_env("0.6")
        second = self.get_global_setting()["topic_search_defaults"]
        self.assertEqual(first, {"threshold": 0.75, "min_cluster_size": 2})
        self.assertEqual(second, {"threshold": 0.6, "min_cluster_size": 2})


class CachedLookupTest(_TopicSearchTestCase):
    """The cached endpoint finds the result a job wrote, per parameters."""

    def _wait_for_job(self, job_id, timeout=20):
        deadline = time.time() + timeout
        while time.time() < deadline:
            resp = _client.get(f"{DB_API}/cluster_iib_output_job_status", params={"job_id": job_id})
            self.assertEqual(resp.status_code, 200, resp.text)
            st = resp.json()
            if st.get("status") in ("done", "error"):
                return st
            time.sleep(0.05)
        self.fail(f"job {job_id} did not finish within {timeout}s")

    def test_job_result_is_found_by_cached_endpoint_for_same_params(self):
        folder = tempfile.mkdtemp(dir=_TMP_ROOT)
        try:
            self.set_env("0.75", "4")
            # no threshold/min_cluster_size sent -> the environment defaults are used
            resp = _client.post(f"{DB_API}/cluster_iib_output_job_start", json={"folder_paths": [folder]})
            self.assertEqual(resp.status_code, 200, resp.text)
            st = self._wait_for_job(resp.json()["job_id"])
            self.assertEqual(st.get("status"), "done", st.get("error"))
            self.assertEqual(st["result"]["threshold"], 0.75)
            # the job reports the cache entry it wrote (the tag graph follows it)
            self.assertTrue(st.get("cache_key"), st)

            # the cached endpoint must find what the job just wrote (same params)
            resp = _client.post(f"{DB_API}/cluster_iib_output_cached", json={"folder_paths": [folder]})
            self.assertEqual(resp.status_code, 200, resp.text)
            cached = resp.json()
            self.assertTrue(cached["cache_hit"], cached)
            self.assertEqual(cached["result"]["threshold"], 0.75)
            self.assertEqual(cached["cache_key"], st["cache_key"])

            # a second run with the same parameters hits the cache and reports
            # the same entry
            resp = _client.post(f"{DB_API}/cluster_iib_output_job_start", json={"folder_paths": [folder]})
            self.assertEqual(resp.status_code, 200, resp.text)
            st2 = self._wait_for_job(resp.json()["job_id"])
            self.assertEqual(st2.get("status"), "done", st2.get("error"))
            self.assertTrue(st2.get("cache_hit"), st2)
            self.assertEqual(st2.get("cache_key"), st["cache_key"])

            # same semantics via an explicit value (the frontend always sends
            # values): must find the entry the job wrote with the env default
            resp = _client.post(
                f"{DB_API}/cluster_iib_output_cached",
                json={"folder_paths": [folder], "threshold": 0.75},
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            self.assertTrue(resp.json()["cache_hit"], resp.json())

            # different parameters -> different cache key -> no hit
            resp = _client.post(
                f"{DB_API}/cluster_iib_output_cached",
                json={"folder_paths": [folder], "threshold": 0.9},
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            self.assertFalse(resp.json()["cache_hit"], resp.json())
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class StartClusterJobDefaultsTest(_TopicSearchTestCase):
    """start_cluster_job_for_organize without values uses the environment defaults."""

    def test_job_started_without_values_uses_env_defaults(self):
        folder = tempfile.mkdtemp(dir=_TMP_ROOT)
        app = FastAPI()
        funcs = tc.mount_topic_cluster_routes(
            app,
            DB_API,
            iib_api.verify_secret,
            iib_api.write_permission_required,
            openai_base_url="http://127.0.0.1:9/v1",
            openai_api_key="test-key-not-used",
            embedding_model="text-embedding-3-small",
            ai_model="gpt-4o-mini",
        )
        self.set_env("0.75", "4")

        async def _run():
            job_id = await funcs["start_cluster_job"](folder_paths=[folder])
            deadline = time.time() + 20
            while time.time() < deadline:
                st = await funcs["get_cluster_job_status"](job_id)
                if st.get("status") in ("done", "error"):
                    return st
                await asyncio.sleep(0.05)
            self.fail("job did not finish within 20s")

        try:
            st = asyncio.run(_run())
            self.assertEqual(st.get("status"), "done", st.get("error"))
            self.assertEqual(st["result"]["threshold"], 0.75)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class OrganizeDefaultsTest(_TopicSearchTestCase):
    """AI Organize sends no threshold: the backend environment defaults are used."""

    def test_organize_route_uses_env_defaults(self):
        folder = tempfile.mkdtemp(dir=_TMP_ROOT)
        captured = {}

        async def fake_start(folder_paths, threshold, min_cluster_size, lang, recursive, existing_folder_names=None):
            captured.update(threshold=threshold, min_cluster_size=min_cluster_size)
            return "fake-cluster-job"

        async def fake_status(job_id):
            return {
                "status": "done",
                "result": {
                    "folder": "", "folders": [], "model": "m", "threshold": 0.75,
                    "min_cluster_size": 4, "count": 0, "clusters": [], "noise": [],
                },
            }

        app = FastAPI()
        organize_files.mount_organize_routes(
            app=app,
            db_api_base=DB_API,
            verify_secret=iib_api.verify_secret,
            write_permission_required=iib_api.write_permission_required,
            check_write_trust=lambda p: None,
            start_cluster_job_func=fake_start,
            get_cluster_job_status_func=fake_status,
        )
        client = TestClient(app)
        self.set_env("0.75", "4")
        try:
            resp = client.post(f"{DB_API}/organize_files_start", json={"folder_paths": [folder]})
            self.assertEqual(resp.status_code, 200, resp.text)
            job_id = resp.json()["job_id"]
            deadline = time.time() + 15
            st = {}
            while time.time() < deadline:
                st = client.get(f"{DB_API}/organize_files_status", params={"job_id": job_id}).json()
                if st.get("status") in ("preview_ready", "error"):
                    break
                time.sleep(0.05)
            self.assertEqual(st.get("status"), "preview_ready", st.get("error"))
            self.assertEqual(captured, {"threshold": 0.75, "min_cluster_size": 4})
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()