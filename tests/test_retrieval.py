"""Exercise the public read API on a small independent subject, without a model."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from graph import Graph
import protocol
import query
import records as R


class Reads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        change = patch.object(R, "ROOT", str(self.root))
        change.start()
        self.addCleanup(change.stop)

    def put(self, ident, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        file = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        file.parent.mkdir(exist_ok=True)
        file.write_text(f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n{body}\n", encoding="utf-8")
        return file

    def garden(self):
        self.put("Q-0100", "title: Does shade help?\nstatus: answered\nanswered_by: [C-0102, C-0103]",
                 "## Where it stands\nLocal observations only.")
        self.put("C-0102", "title: Shade\nstatus: derived\nassumes: [C-0101]", "## Statement\nLower evaporation.")
        self.put("C-0103", "title: Shade\nstatus: refuted\nassumes: [C-0101]",
                 "## Statement\nMore growth.\n## Alternative explanation\nLess sunlight.")
        return self.put("C-0101", "status: assumed\ntitle: Input", "## Statement\nEqual water ☔.")

    def test_empty_index_and_health(self):
        for command in ("status", "sync"):
            self.assertIn("0 records", query.execute(command, []))
        self.assertIn("scope undecided", query.execute("start", []))
        self.assertEqual(query.execute("find", ["pond"]), "No matches.\n")
        with self.assertRaisesRegex(ValueError, "unknown"):
            query.execute("get", ["Q-0100"])

    def test_response_bound_is_on_utf8_and_includes_newline(self):
        self.garden()
        for flags in ([], ["--json"]):
            args = ["Q-0100", *flags]
            text = query.execute("context", args)
            self.assertEqual(text.count("Equal water"), 1)
            for term in ("refuted", "Less sunlight.", "Local observations only.", "Lower evaporation."):
                self.assertIn(term, text)
            size = len(text.encode())
            self.assertEqual(text, query.execute("context", [*args, "--max-bytes", str(size)]))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                query.execute("context", [*args, "--max-bytes", str(size - 1)])
        data = json.loads(text)
        self.assertTrue(data["complete"])
        self.assertEqual(data["schema"], "researchgraph/1")
        self.assertEqual(data["revision"], Graph().revision)

    def test_receipt_reuses_only_seen_text_and_invalidates_changed_content(self):
        file = self.garden()
        args = ["Q-0100", "--json"]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            query.execute("context", [*args, "--receipt", "--max-bytes", "20"])
        self.assertFalse((self.root / ".researchgraph").exists())
        first = json.loads(query.execute("context", [*args, "--receipt"]))
        follow = [*args, "--since-receipt", first["receipt"]]
        self.assertFalse(json.loads(query.execute("context", follow))["passages"])
        file.write_text(file.read_text(encoding="utf-8").replace("Equal water", "Rain"), encoding="utf-8")
        result = json.loads(query.execute("context", follow))
        self.assertEqual(list(result["passages"]), ["C-0101#statement"])
        self.assertIn("Rain", result["passages"]["C-0101#statement"])
        self.assertIn("C-0102#statement", result["reused"])
        with self.assertRaisesRegex(ValueError, "fresh read"):
            query.execute("context", ["C-0103", *follow[1:]])

    def test_batch_and_order(self):
        self.garden()
        result = query.execute("get", ["C-0102#statement", "C-0101@status"])
        self.assertTrue(result.startswith("C-0102#statement"))
        self.assertTrue(result.endswith("C-0101@status | assumed\n"))
        with self.assertRaisesRegex(ValueError, "unknown section"):
            query.execute("get", ["C-0102#statement", "C-0101#absent"])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            query.execute("get", ["C-0103", "--max-bytes", "8"])

    def test_body_passes_through_one_quotation_without_rewriting(self):
        self.garden()
        args = ["C-0101#statement", "--body"]
        self.assertEqual(query.execute("get", args), "Equal water ☔.\n")
        for other in (["--json"], ["--receipt"], ["C-0102#statement"], ["--max-bytes", "2"]):
            with self.assertRaises(ValueError):
                query.execute("get", other + args)
        with self.assertRaisesRegex(ValueError, "section"):
            query.execute("get", ["C-0101", "--body"])

    def test_search_priority_and_limits(self):
        self.garden()
        result = json.loads(query.execute("find", ["shade", "--limit", "2", "--json"]))
        self.assertEqual(len(result["passages"]), 2)
        self.assertIn("limit", result["omitted"])
        self.assertIn("C-0103", query.execute("find", ["sunlight"]))
        self.assertTrue(query.execute("find", ["C-0102"]).startswith("C-0102"))

    def test_range_overlap_and_time_of_evidence(self):
        for num, event, witness in ((1, "2000..2004", "2006"), (2, "2005..", "undated"), (3, "2005", "2005")):
            self.put("C-%04d" % num, f"event: {event}\nwitness: {witness}\nbasis: document\ntitle: Drainage",
                     "## Statement\nChange.")
        args = ["--from", "2004", "--to", "2005"]
        self.assertEqual(len(query.execute("timeline", args).splitlines()), 3)
        visible = query.execute("timeline", [*args, "--as-of", "2005"])
        self.assertIn("C-0003", visible)
        self.assertIn("1 qualifying", visible)
        self.assertEqual(visible.count("C-"), 1)
        self.assertIn("C-0002", query.execute("timeline", ["--from", "2010"]))
        with self.assertRaisesRegex(ValueError, "precede"):
            query.execute("timeline", ["--from", "1998", "--to", "1997"])

    def test_mcp_is_read_only_and_reflects_edits(self):
        file = self.garden()
        for name, args, cli_args in (("get", {"addresses": ["C-0103@status"]}, ["C-0103@status"]),
                                     ("outline", {"addresses": ["C-0103"], "fields": True},
                                      ["C-0103", "--fields"]),
                                     ("find", {"query": "rain"}, ["rain"]),
                                     ("impact", {"id": "C-0101"}, ["C-0101"]),
                                     ("context", {"id": "Q-0100"}, ["Q-0100"])):
            self.assertEqual(protocol.call(name, args), query.execute(name, cli_args))
        file.write_text(file.read_text(encoding="utf-8").replace("water", "rain"), encoding="utf-8")
        self.assertIn("C-0101", protocol.call("find", {"query": "rain"}))
        for name, args in (("check", {"id": "C-0102"}), ("get", {"addresses": ["--receipt"]}),
                           ("outline", {"addresses": ["C-0103"], "fields": 1}),
                           ("find", {"query": "rain", "receipt": True}), ("impact", {"id": "C", "depth": True}),
                           ("get", {"addresses": ["../keys"]}), ("get", {"addresses": []})):
            with self.assertRaises(ValueError):
                protocol.call(name, args)
        self.assertFalse((self.root / ".researchgraph").exists())


class Stdio(unittest.TestCase):
    def test_handshake_and_errors(self):
        def request(method, ident=None, **params):
            data = dict(jsonrpc="2.0", method=method, params=params)
            if ident is not None:
                data["id"] = ident
            return json.dumps(data)
        messages = [request("initialize", 1, protocolVersion="2025-06-18"),
                    request("notifications/initialized"), request("tools/list", 2),
                    request("tools/call", 3, name="set", arguments={}), "!", request("ping", 4)]
        run = subprocess.run([sys.executable, str(ROOT / "research.py"), "mcp"], check=True,
                             input="\n".join(messages) + "\n", capture_output=True, encoding="utf-8")
        init, listing, bad, parse, ping = map(json.loads, run.stdout.splitlines())
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual({t["name"] for t in listing["result"]["tools"]}, set(protocol.TOOLS))
        self.assertTrue(bad["result"]["isError"])
        self.assertEqual(parse["error"]["code"], -32700)
        self.assertEqual(ping["result"], {})
