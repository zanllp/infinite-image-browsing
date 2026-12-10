"""Graph cache of /cluster_tag_graph: invalidation and size.

Runs the real endpoint against a throwaway SQLite database with the LLM call
mocked, so no network access is needed.
"""
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_tag_graph_cache")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from scripts.iib import tag_graph  # noqa: E402
from scripts.iib.db.datamodel import DataBase  # noqa: E402

FOLDERS = ["/images/a"]
CACHE_KEY = "topic-cache-1"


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


class TagGraphCacheTest(unittest.TestCase):
    def setUp(self):
        self.conn = DataBase.get_conn()
        with self.conn:
            self.conn.execute("DELETE FROM topic_cluster_cache")
            self.conn.execute("DELETE FROM global_setting WHERE name LIKE 'tag_%'")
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

    def _graph(self):
        resp = self.client.post("/db/cluster_tag_graph", json={"folder_paths": FOLDERS, "lang": "en"})
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def _graph_entries(self):
        return self.conn.execute("SELECT COUNT(*) FROM global_setting WHERE name LIKE 'tag_graph_%'").fetchone()[0]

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


if __name__ == "__main__":
    unittest.main()
