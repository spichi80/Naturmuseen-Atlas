import json
import pathlib
import unittest
from urllib.parse import urlsplit
ROOT=pathlib.Path(__file__).resolve().parents[1]/"data"
def load(name):return json.loads((ROOT/(name+".json")).read_text())
class RegistryTests(unittest.TestCase):
    def test_categories_and_ids(self):
        ms=load("museums"); ids={m["id"] for m in ms}; self.assertEqual(len(ids),len(ms))
        self.assertGreaterEqual(sum(m["country"]=="CH" for m in ms),100)
        self.assertTrue(all(m.get("categories") for m in ms))
        self.assertTrue(all(m.get("canton") for m in ms if m["country"]=="CH"))
        self.assertTrue(all(urlsplit(m["url"]).scheme=="https" for m in ms))
        self.assertTrue(all(e["museum_id"] in ids for e in load("events")))
        self.assertTrue(all(e["end"] is None or e["start"]<=e["end"] for e in load("events")))
        for id in ("bg-zh","bg-sg","landshut","urnaesch","zoo-zh","plaettli","heitern"):
            self.assertIn(id,ids)
    def test_snapshot_consistency(self):
        snapshot=load("snapshot")
        for key in ("museums","events","status","changes","coverage"):
            self.assertEqual(snapshot[key],load(key))
    def test_directory_sources_not_event_sources(self):
        for m in load("museums"):
            if m.get("source_kind")=="directory":
                self.assertTrue(m["registry_sources"])
if __name__=="__main__":unittest.main()
