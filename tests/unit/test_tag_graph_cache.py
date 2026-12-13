"""Topic clustering and tag graph caches: lookup, invalidation and size.

Runs the real endpoint against a throwaway SQLite database with the LLM call
mocked, so no network access is needed.
"""
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.iib import tag_graph, topic_cluster
from scripts.iib.db.datamodel import DataBase, GlobalSetting
from scripts.iib.userdata import export_user_data

FOLDERS = ["/images/a"]
CACHE_KEY = "topic-cache-1"


def _close_conn():
    conn = getattr(DataBase.local, "conn", None)
    if conn is not None:
        conn.close()
        del DataBase.local.conn


def setUpModule():
    global _tmp_root, _saved_db_path
    _close_conn()
    _saved_db_path = DataBase.path
    _tmp_root = tempfile.TemporaryDirectory(prefix="iib_tag_graph_cache_")
    DataBase.path = os.path.join(_tmp_root.name, "iib.db")


def tearDownModule():
    _close_conn()
    DataBase.path = _saved_db_path
    _tmp_root.cleanup()


def _clusters(n, tags_per_cluster=3, salt=""):
    return {
        "clusters": [
            {
                "id": f"c{i}",
                "title": f"Cluster {i}{salt}",
                "size": n - i,
                "keywords": [f"tag{i}_{j}" for j in range(tags_per_cluster)],
            }
            for i in range(n)
        ]
    }


class TopicClusterCacheTest(unittest.TestCase):
    def test_cached_lookup_matches_job_and_distinguishes_recursive_mode(self):
        app = FastAPI()
        topic_cluster.mount_topic_cluster_routes(
            app, "/db", lambda: None, lambda: None,
            embedding_model="emb", ai_model="model-1",
            openai_base_url="http://llm.invalid/v1", openai_api_key="key",
        )
        # An empty folder exercises the real job and SQLite cache without network calls.
        with tempfile.TemporaryDirectory() as folder, TestClient(app) as client:
            req = {"folder_paths": [folder], "lang": "en"}
            cached = "/db/cluster_iib_output_cached"
            started = client.post("/db/cluster_iib_output_job_start", json=req)
            self.assertEqual(started.status_code, 200, started.text)
            job = client.get("/db/cluster_iib_output_job_status", params=started.json()).json()
            self.assertEqual(job["status"], "done", job)

            for mode in ({}, {"recursive": True}, {"recursive": None}):
                with self.subTest(mode=mode):
                    result = client.post(cached, json={**req, **mode}).json()
                    self.assertTrue(result["cache_hit"])
                    self.assertEqual(result["result"], job["result"])
            flat = client.post(cached, json={**req, "recursive": False}).json()
            self.assertFalse(flat["cache_hit"])


class TagGraphCacheTest(unittest.TestCase):
    def setUp(self):
        self.conn = DataBase.get_conn()
        with self.conn:
            self.conn.execute("DELETE FROM topic_cluster_cache")
            self.conn.execute("DELETE FROM global_setting WHERE name GLOB 'tag_*'")
        self.llm_calls = []

        app = FastAPI()
        tag_graph.mount_tag_graph_routes(
            app,
            "/db",
            lambda: None,
            embedding_model="emb",
            ai_model="model-1",
            openai_base_url="http://llm.invalid/v1",
            openai_api_key="key",
        )
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        def fake_post(url, *args, **kwargs):
            payload = kwargs.get("json") or json.loads(kwargs.get("data") or "{}")
            self.llm_calls.append(payload)
            return MagicMock(status_code=200, text="")

        def fake_accumulate(resp):
            n = len(self.llm_calls)
            return json.dumps(
                {"layers": [{"level": 1, "groups": [{"id": "g", "label": f"call{n}", "tags": ["tag0_0"]}]}]}
            )

        patches = [
            patch("requests.post", fake_post),
            patch.object(tag_graph, "accumulate_streaming_response", fake_accumulate),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _store_result(self, result):
        with self.conn:
            self.conn.execute(
                """INSERT INTO topic_cluster_cache
                   (cache_key, folders, model, params, embeddings_count,
                    embeddings_max_updated_at, result, updated_at)
                   VALUES (?, ?, 'm', '{}', 1, '', ?, datetime('now'))
                   ON CONFLICT(cache_key) DO UPDATE SET result = excluded.result""",
                (CACHE_KEY, json.dumps(FOLDERS), json.dumps(result)),
            )

    def _store_result_at(self, result, key, updated_at, folders=None):
        # Entry with a chosen key and timestamp, so tests can pin down which
        # of several entries is the latest.
        with self.conn:
            self.conn.execute(
                """INSERT INTO topic_cluster_cache
                   (cache_key, folders, model, params, embeddings_count,
                    embeddings_max_updated_at, result, updated_at)
                   VALUES (?, ?, 'm', '{}', 1, '', ?, ?)""",
                (key, json.dumps(folders or FOLDERS), json.dumps(result), updated_at),
            )

    def _graph(self):
        resp = self.client.post("/db/cluster_tag_graph", json={"folder_paths": FOLDERS, "lang": "en"})
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def _graph_entries(self):
        return self.conn.execute("SELECT COUNT(*) FROM global_setting WHERE name GLOB 'tag_graph_*'").fetchone()[0]

    def test_global_settings_skip_graph_cache_but_direct_reads_still_work(self):
        self._store_result(_clusters(5))
        graph = self._graph()
        key = tag_graph.graph_cache_key(CACHE_KEY, "en")
        GlobalSetting.save_setting(self.conn, "tag_graphics", "true")

        settings = GlobalSetting.get_all_settings(self.conn)
        self.assertNotIn(key, settings)
        self.assertTrue(settings["tag_graphics"])
        self.assertEqual(GlobalSetting.get_setting(self.conn, key)["graph"], graph)

    def test_user_data_export_excludes_graph_cache(self):
        self._store_result(_clusters(5))
        self._graph()
        GlobalSetting.save_setting(self.conn, "tag_graphics", "true")

        self.assertEqual(export_user_data(self.conn)["settings"], {"tag_graphics": True})

    def test_unchanged_inputs_hit_the_cache(self):
        self._store_result(_clusters(5))
        first = self._graph()
        second = self._graph()
        self.assertEqual(first, second)
        self.assertEqual(len(self.llm_calls), 1)

    def test_topk_change_rebuilds_the_graph(self):
        self._store_result(_clusters(5))
        with patch.object(tag_graph, "_TOPK_TAGS_FOR_LLM", 4):
            self._graph()
        with patch.object(tag_graph, "_TOPK_TAGS_FOR_LLM", 5):
            self._graph()
        self.assertEqual(len(self.llm_calls), 2)

    def test_abstraction_cache_version_change_rebuilds_the_graph(self):
        self._store_result(_clusters(5))
        self._graph()
        with patch.object(tag_graph, "TAG_ABSTRACTION_CACHE_VERSION", 999):
            self._graph()
        self.assertEqual(len(self.llm_calls), 2)

    def test_new_results_for_the_same_folders_keep_one_entry(self):
        for i in range(20):
            self._store_result(_clusters(10, salt=f"-{i}"))
            graph = self._graph()
            self.assertTrue(any(f"-{i}" in json.dumps(layer) for layer in graph["layers"]))
        self.assertEqual(self._graph_entries(), 1)

    def test_cache_key_selects_the_displayed_entry(self):
        # Two entries for the same folders, one of them newer.
        self._store_result_at(_clusters(4, salt="-old"), "cache-old", "2026-01-01 00:00:00")
        self._store_result_at(_clusters(4, salt="-new"), "cache-new", "2026-01-02 00:00:00")

        # The key the frontend displays wins over the newer entry, so cards
        # and graph never disagree about which run they show.
        resp = self.client.post(
            "/db/cluster_tag_graph",
            json={"folder_paths": FOLDERS, "lang": "en", "topic_cluster_cache_key": "cache-old"},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["stats"]["topic_cluster_cache_key"], "cache-old")

        # Without the key the latest entry wins, as before.
        resp = self.client.post("/db/cluster_tag_graph", json={"folder_paths": FOLDERS, "lang": "en"})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["stats"]["topic_cluster_cache_key"], "cache-new")

    def test_cache_key_with_other_folders_falls_back_to_the_latest_match(self):
        self._store_result_at(_clusters(3, salt="-match"), CACHE_KEY, "2026-01-01 00:00:00")
        self._store_result_at(
            _clusters(3, salt="-other"), "cache-other", "2026-01-02 00:00:00", folders=["/images/b"]
        )
        # The requested key belongs to other folders: fall back to the latest
        # entry matching the requested folders instead of serving a mismatch.
        resp = self.client.post(
            "/db/cluster_tag_graph",
            json={"folder_paths": FOLDERS, "lang": "en", "topic_cluster_cache_key": "cache-other"},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["stats"]["topic_cluster_cache_key"], CACHE_KEY)


if __name__ == "__main__":
    unittest.main()
